"""`{{input}}` and `{{nodes.<id>}}` placeholders. Plain substitution, never evaluated."""

import re
from collections.abc import Mapping
from typing import Any

_ANY = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
_REFERENCE = re.compile(r"\s*(?:input|nodes\.([A-Za-z0-9_-]+))\s*")


def references(value: Any) -> tuple[list[str], list[str]]:
    """`(node ids named, placeholders that are not understood)` anywhere inside a value."""
    named: list[str] = []
    unknown: list[str] = []
    if isinstance(value, str):
        for match in _ANY.finditer(value):
            reference = _REFERENCE.fullmatch(match.group(1))
            if reference is None:
                unknown.append(match.group(0))
            elif reference.group(1):
                named.append(reference.group(1))
    elif isinstance(value, Mapping | list):
        for item in value.values() if isinstance(value, Mapping) else value:
            inner_named, inner_unknown = references(item)
            named += inner_named
            unknown += inner_unknown
    return named, unknown


def render(value: Any, run_input: str, outputs: Mapping[str, str]) -> Any:
    """Fill placeholders in every string of a value. Substituted text is not expanded again."""
    if isinstance(value, str):

        def replace(match: re.Match[str]) -> str:
            reference = _REFERENCE.fullmatch(match.group(1))
            if reference is None:
                return match.group(0)
            node_id = reference.group(1)
            return outputs.get(node_id, "") if node_id else run_input

        return _ANY.sub(replace, value)
    if isinstance(value, Mapping):
        return {key: render(item, run_input, outputs) for key, item in value.items()}
    if isinstance(value, list):
        return [render(item, run_input, outputs) for item in value]
    return value
