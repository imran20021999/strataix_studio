"""User-defined HTTP tools: a request template filled from the model's arguments.

A tool has an HTTP method, a URL template, optional fixed headers and an optional JSON body
template. Path placeholders such as `{order_id}` are URL-encoded. A body value that is exactly
`{name}` is replaced by that input, keeping its type. Any other input that is not used in the path
or body becomes a query parameter. Calls go through `fetch` in `http_request`, so the server
allowlist, https-only rule, no-redirect rule and size cap all still apply.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from .context import idempotency_key
from .http_request import fetch
from .registry import ToolDef, ToolOutput
from .url_guard import literal_host_problem

PARAM_TYPES = ("string", "integer", "number", "boolean")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
BODY_METHODS = ("POST", "PUT", "PATCH")
MAX_PARAMETERS = 10
MAX_HEADERS = 20
MAX_BODY_CHARS = 8 * 1024
FORBIDDEN_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "transfer-encoding",
        "connection",
        "keep-alive",
        "proxy-connection",
        "te",
        "trailer",
        "upgrade",
    }
)
PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]{0,39})\}")
PARAM_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,39}$")
HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")


@dataclass(frozen=True)
class ToolParamSpec:
    name: str
    type: str
    description: str
    required: bool


@dataclass(frozen=True)
class CustomHttpSpec:
    """A saved custom tool, detached from the database for use during a run."""

    id: str
    name: str
    description: str
    url_template: str
    parameters: tuple[ToolParamSpec, ...]
    method: str = "GET"
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    body: dict[str, Any] = field(default_factory=dict)

    @property
    def ref(self) -> str:
        """The value an agent stores in its tools list."""
        return f"custom:{self.id}"


@dataclass(frozen=True)
class PreparedRequest:
    """A fully filled request, ready to send."""

    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None


def template_problem(url_template: str, parameter_names: Sequence[str]) -> str | None:
    """Return why a URL template is unacceptable, or None when it is well formed."""
    if not url_template.startswith("https://"):
        return "The URL must start with https://."
    if any(char.isspace() for char in url_template):
        return "The URL must not contain spaces."
    authority = url_template[len("https://") :].split("/", 1)[0].split("?", 1)[0]
    if not authority or any(char in authority for char in "{}@"):
        return "Use a fixed host name, for example https://api.example.com/orders/{order_id}."
    host_problem = literal_host_problem(urlsplit("https://" + authority).hostname or "")
    if host_problem is not None:
        return host_problem
    leftover = PLACEHOLDER_RE.sub("", url_template)
    if "{" in leftover or "}" in leftover:
        return "Placeholders must look like {input_name}."
    unknown = sorted(set(PLACEHOLDER_RE.findall(url_template)) - set(parameter_names))
    if unknown:
        return "Each placeholder needs an input with the same name: " + ", ".join(unknown) + "."
    return None


def parameter_names_ok(names: Sequence[str]) -> str | None:
    """Return why a set of input names is unacceptable, or None."""
    if len(names) > MAX_PARAMETERS:
        return f"A tool can have at most {MAX_PARAMETERS} inputs."
    if len(set(names)) != len(names):
        return "Each input needs a unique name."
    if any(not PARAM_NAME_RE.match(name) for name in names):
        return "Input names use letters, digits and underscores, and start with a letter."
    return None


def definition_problems(spec: CustomHttpSpec) -> dict[str, str]:
    """Field-keyed reasons a saved definition is unacceptable. Empty when it is well formed."""
    names = [param.name for param in spec.parameters]
    problems: dict[str, str] = {}
    name_problem = parameter_names_ok(names)
    if name_problem is not None:
        problems["parameters"] = name_problem
    url_problem = template_problem(spec.url_template, names)
    if url_problem is not None:
        problems["url_template"] = url_problem
    problems.update(_request_problems(spec, names))
    return problems


def required_names(spec: CustomHttpSpec) -> set[str]:
    """Inputs the model must supply: marked required, used in the path, or used in the body."""
    path_names = set(PLACEHOLDER_RE.findall(spec.url_template))
    return (
        {param.name for param in spec.parameters if param.required} | path_names | _body_names(spec)
    )


def build_request(spec: CustomHttpSpec, arguments: Mapping[str, Any]) -> PreparedRequest:
    """Fill the templates. Raises ValueError when a required input is missing."""
    missing = sorted(name for name in required_names(spec) if arguments.get(name) is None)
    if missing:
        raise ValueError("Missing required input: " + ", ".join(missing))
    headers = dict(spec.headers)
    body: bytes | None = None
    if spec.body:
        filled = _fill(spec.body, arguments)
        body = json.dumps(filled, separators=(",", ":")).encode("utf-8")
        if not any(name.lower() == "content-type" for name in headers):
            headers["Content-Type"] = "application/json"
    return PreparedRequest(
        method=spec.method,
        url=_fill_url(spec, arguments),
        headers=headers,
        body=body,
    )


def custom_http_tool(spec: CustomHttpSpec, allowed_hosts: frozenset[str]) -> ToolDef:
    """Expose one saved HTTP tool to the model."""

    def run(arguments: dict[str, Any]) -> ToolOutput:
        try:
            request = build_request(spec, arguments)
        except ValueError as exc:
            return ToolOutput(str(exc), is_error=True, summary="Missing input")
        headers = dict(request.headers)
        key = idempotency_key.get()
        own_key = any(name.lower() == "idempotency-key" for name in headers)
        if key is not None and spec.method != "GET" and not own_key:
            headers["Idempotency-Key"] = key
        return fetch(
            request.url,
            allowed_hosts,
            method=request.method,
            headers=headers,
            body=request.body,
        )

    return ToolDef(
        name=spec.name,
        description=_description(spec),
        input_schema=_input_schema(spec),
        run=run,
        read_only=spec.method == "GET",
    )


def _request_problems(spec: CustomHttpSpec, names: Sequence[str]) -> dict[str, str]:
    problems: dict[str, str] = {}
    if spec.method not in METHODS:
        problems["method"] = "Choose GET, POST, PUT, PATCH or DELETE."
    if len(spec.headers) > MAX_HEADERS:
        problems["headers"] = f"Use at most {MAX_HEADERS} headers."
    else:
        header_problem = _header_problem(spec.headers)
        if header_problem is not None:
            problems["headers"] = header_problem
    if spec.body:
        body_problem = _body_problem(spec, names)
        if body_problem is not None:
            problems["body"] = body_problem
    return problems


def _header_problem(headers: Mapping[str, str]) -> str | None:
    for name, value in headers.items():
        if not HEADER_NAME_RE.match(name) or name.lower() in FORBIDDEN_HEADERS:
            return f"The header {name} cannot be set."
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            return f"The value of {name} contains a control character."
    return None


def _body_problem(spec: CustomHttpSpec, names: Sequence[str]) -> str | None:
    if spec.method not in BODY_METHODS:
        return "Only POST, PUT and PATCH requests can send a body."
    unknown = sorted(set(_body_placeholders(spec.body)) - set(names))
    if unknown:
        listed = ", ".join(unknown)
        return f"Each body placeholder needs an input with the same name: {listed}."
    if len(json.dumps(spec.body, separators=(",", ":"))) > MAX_BODY_CHARS:
        return "The body is too large."
    return None


def _body_names(spec: CustomHttpSpec) -> set[str]:
    return set(_body_placeholders(spec.body))


def _body_placeholders(value: Any) -> list[str]:
    """Input names used as whole-string placeholders anywhere in a body template."""
    if isinstance(value, str):
        match = PLACEHOLDER_RE.fullmatch(value)
        return [match.group(1)] if match else []
    if isinstance(value, dict):
        return [name for item in value.values() for name in _body_placeholders(item)]
    if isinstance(value, list):
        return [name for item in value for name in _body_placeholders(item)]
    return []


def _fill(value: Any, arguments: Mapping[str, Any]) -> Any:
    """Replace whole-string placeholders with the model's typed input values."""
    if isinstance(value, str):
        match = PLACEHOLDER_RE.fullmatch(value)
        return arguments[match.group(1)] if match else value
    if isinstance(value, dict):
        return {key: _fill(item, arguments) for key, item in value.items()}
    if isinstance(value, list):
        return [_fill(item, arguments) for item in value]
    return value


def _fill_url(spec: CustomHttpSpec, arguments: Mapping[str, Any]) -> str:
    url = PLACEHOLDER_RE.sub(
        lambda match: quote(_text(arguments[match.group(1)]), safe=""), spec.url_template
    )
    skip = set(PLACEHOLDER_RE.findall(spec.url_template)) | _body_names(spec)
    query = {
        param.name: _text(arguments[param.name])
        for param in spec.parameters
        if param.name not in skip and arguments.get(param.name) is not None
    }
    if query:
        url += ("&" if "?" in url else "?") + urlencode(query)
    return url


def _description(spec: CustomHttpSpec) -> str:
    return f"{spec.description} Calls an HTTPS API with a {spec.method} request."


def _input_schema(spec: CustomHttpSpec) -> dict[str, Any]:
    required = required_names(spec)
    return {
        "type": "object",
        "properties": {
            param.name: {"type": param.type, "description": param.description}
            for param in spec.parameters
        },
        "required": [param.name for param in spec.parameters if param.name in required],
        "additionalProperties": False,
    }


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
