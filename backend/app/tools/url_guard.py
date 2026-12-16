"""Address checks for every outbound request a tool or a flow makes.

The host allowlist says which names may be called. This module decides which *addresses* may be
reached: never loopback, private, link-local (the cloud metadata address), reserved or multicast
ones. The check runs inside the HTTP transport, on the addresses the name resolves to, and the
connection then goes to the address that was checked. A name that changes its answer between a
check and a connection (DNS rebinding) therefore gains nothing. Redirects are never followed by
the clients that use these transports, so a redirect cannot lead anywhere else.
"""

import ipaddress
import socket
from collections.abc import Awaitable, Callable

import anyio
import httpx

BLOCKED_MESSAGE = "That address is not allowed."

# NAT64: the last 32 bits are an IPv4 address.
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_TEREDO = ipaddress.ip_network("2001::/32")

Resolver = Callable[[str, int], list[str]]
AsyncResolver = Callable[[str, int], Awaitable[list[str]]]


class BlockedAddress(httpx.TransportError):
    """The host resolves to an address that outbound requests may not reach."""


def blocked_address(text: str) -> bool:
    """True when this IP address may not be contacted. Text that is no address is blocked."""
    try:
        address = ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return True
    if isinstance(address, ipaddress.IPv6Address):
        embedded = _embedded_ipv4(address)
        if embedded is not None:
            return blocked_address(str(embedded))
        if address in _TEREDO:
            return True
    return not address.is_global or address.is_multicast


def _embedded_ipv4(address: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """The IPv4 address hidden in a mapped, 6to4 or NAT64 IPv6 address, if there is one."""
    if address.ipv4_mapped is not None:
        return address.ipv4_mapped
    if address.sixtofour is not None:
        return address.sixtofour
    if address in _NAT64:
        return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
    return None


def literal_host_problem(host: str) -> str | None:
    """Why a host name typed into a form can never be called, or None.

    Catches `localhost` and private or loopback IP literals when something is saved, so the user
    hears about it then. The call-time check in the transport is the one that is relied on.
    """
    name = host.strip("[]").lower().rstrip(".")
    if name == "localhost" or name.endswith(".localhost"):
        return "Use a public host name, not localhost."
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return None
    if blocked_address(name):
        return "Use a public host name, not a private or reserved IP address."
    return None


def resolve(host: str, port: int) -> list[str]:
    """All addresses a name resolves to."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})


async def resolve_async(host: str, port: int) -> list[str]:
    infos = await anyio.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})


def pick_address(addresses: list[str]) -> str:
    """The address to connect to. Refuses when any answer is blocked, so a mixed answer fails."""
    if not addresses or any(blocked_address(address) for address in addresses):
        raise BlockedAddress(BLOCKED_MESSAGE)
    return addresses[0]


def _port(request: httpx.Request) -> int:
    return request.url.port or (443 if request.url.scheme == "https" else 80)


def _pin(request: httpx.Request, address: str) -> None:
    """Send the request to `address` while the Host header and the TLS name stay the original."""
    host = request.url.host
    request.url = request.url.copy_with(host=address)
    if not _is_ip(host):
        request.extensions = {**request.extensions, "sni_hostname": host}


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _unresolved() -> httpx.ConnectError:
    return httpx.ConnectError("The host name could not be resolved.")


class GuardedTransport(httpx.BaseTransport):
    """Synchronous transport that checks and pins the address of every request."""

    def __init__(
        self, inner: httpx.BaseTransport | None = None, resolver: Resolver = resolve
    ) -> None:
        self._inner = inner or httpx.HTTPTransport()
        self._resolver = resolver

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        try:
            addresses = self._resolver(request.url.host, _port(request))
        except OSError:
            raise _unresolved() from None
        _pin(request, pick_address(addresses))
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class AsyncGuardedTransport(httpx.AsyncBaseTransport):
    """Asynchronous twin of `GuardedTransport`, for the MCP client."""

    def __init__(
        self, inner: httpx.AsyncBaseTransport | None = None, resolver: AsyncResolver = resolve_async
    ) -> None:
        self._inner = inner or httpx.AsyncHTTPTransport()
        self._resolver = resolver

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        try:
            addresses = await self._resolver(request.url.host, _port(request))
        except OSError:
            raise _unresolved() from None
        _pin(request, pick_address(addresses))
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()
