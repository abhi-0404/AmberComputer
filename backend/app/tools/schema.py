"""Describe tools to a language model as JSON schemas.

The schema is generated from each tool function's real signature, so the list the
model sees can never drift from the code. Only simple types are used, because
Gemini accepts only a subset of JSON Schema (e.g. every object must name its
properties).
"""
import inspect
import types
import typing

from app.tools.runner import ToolSpec

_SIMPLE = {str: "string", int: "integer", float: "number", bool: "boolean"}
HIDDEN_PARAMS = {"db", "project_id"}  # supplied by Amber, never by the model

# Parameters whose shape the signature alone cannot express.
SPECIAL: dict[tuple[str, str], dict] = {
    ("query_records", "filters"): {
        "type": "array", "description": "Conditions that must all be true",
        "items": {"type": "object", "properties": {
            "field": {"type": "string"},
            "op": {"type": "string", "description": "eq, ne, lt, lte, gt, gte, contains, is_empty or not_empty"},
            "value": {"type": "string", "description": "Compared with the field (dates as YYYY-MM-DD)"}},
            "required": ["field", "op"]}},
}


def _unwrap_optional(t: object) -> tuple[object, bool]:
    args = typing.get_args(t)
    if (typing.get_origin(t) in (typing.Union, types.UnionType)) and type(None) in args:
        rest = [a for a in args if a is not type(None)]
        return (rest[0] if len(rest) == 1 else str), True
    return t, False


def _type_schema(t: object) -> dict:
    if t in _SIMPLE:
        return {"type": _SIMPLE[t]}
    if typing.get_origin(t) is list:
        (inner,) = typing.get_args(t) or (str,)
        return {"type": "array", "items": _SIMPLE.get(inner) and {"type": _SIMPLE[inner]} or {"type": "string"}}
    return {"type": "string"}


def tool_schema(spec: ToolSpec) -> dict:
    hints = typing.get_type_hints(spec.fn)
    props, required = {}, []
    for name, p in inspect.signature(spec.fn).parameters.items():
        if name in HIDDEN_PARAMS:
            continue
        t, optional = _unwrap_optional(hints.get(name, str))
        props[name] = SPECIAL.get((spec.name, name)) or _type_schema(t)
        if p.default is inspect.Parameter.empty and not optional:
            required.append(name)
    description = spec.description
    if spec.is_external:
        description += (" OUTSIDE ACTION: Amber never runs this directly - calling it asks a person to approve it, "
                        "and the job pauses until they decide.")
    schema: dict = {"type": "object", "properties": props}
    if required:
        schema["required"] = required
    return {"name": spec.name, "description": description, "parameters": schema}
