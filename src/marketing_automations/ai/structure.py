"""For models that do not enforce an answer structure: ask for it in the prompt and check the answer (ADR 0011 #6)."""

import json

NOT_JSON = "The answer was not a valid JSON object. Answer with one JSON object and nothing else."
_TYPES = {"string": (str, "text"), "integer": (int, "a whole number"), "number": ((int, float), "a number"),
          "boolean": (bool, "true or false"), "array": (list, "a list"), "object": (dict, "an object")}


def with_structure(system: str, schema: dict) -> str:
    return (f"{system}\n\nAnswer with one JSON object and nothing else: no explanation and no code fence. It must match "
            f"this JSON schema exactly:\n{json.dumps(schema)}")


def parse_answer(text: str) -> dict | None:
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].removeprefix("json")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def structure_problems(data, schema: dict, path: str = "") -> list[str]:
    """Checks the parts of JSON schema that our own schemas use."""
    where = path or "The answer"
    kind, label = _TYPES[schema["type"]]
    if not isinstance(data, kind) or (isinstance(data, bool) and schema["type"] != "boolean"):
        return [f"{where} must be {label} ({schema['type']})."]
    if "enum" in schema and data not in schema["enum"]:
        return [f"{where} must be one of: {', '.join(map(str, schema['enum'][:50]))}."]
    problems = []
    if isinstance(data, dict):
        props = schema.get("properties", {})
        problems += [f"{where} is missing '{k}'." for k in schema.get("required", []) if k not in data]
        if schema.get("additionalProperties") is False:
            problems += [f"{where} has an unknown entry '{k}'." for k in data if k not in props]
        for k, sub in props.items():
            if k in data:
                problems += structure_problems(data[k], sub, f"{path}.{k}" if path else k)
    elif isinstance(data, list) and "items" in schema:
        for i, item in enumerate(data):
            problems += structure_problems(item, schema["items"], f"{path}[{i}]")
    return problems
