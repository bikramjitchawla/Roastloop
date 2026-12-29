"""The answer formats, and a checker for the small part of JSON Schema they use."""
import json
from pathlib import Path

FOLDER = Path(__file__).parent / "schemas"
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int}


def load(name: str) -> dict:
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


def problems(value, schema: dict, at: str = "answer") -> list[str]:
    kind = schema.get("type")
    if kind and (not isinstance(value, TYPES[kind]) or (kind == "integer" and isinstance(value, bool))):
        return [f"{at} should be of type {kind}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{at} should be one of {', '.join(schema['enum'])}"]
    out = []
    if kind == "object":
        props = schema.get("properties", {})
        out += [f"{at}.{k} is missing" for k in schema.get("required", []) if k not in value]
        out += [f"{at}.{k} is not expected" for k in value if k not in props]
        for k in props.keys() & value.keys():
            out += problems(value[k], props[k], f"{at}.{k}")
    elif kind == "array":
        for i, item in enumerate(value):
            out += problems(item, schema["items"], f"{at}[{i}]")
    return out
