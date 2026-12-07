"""Read open JSON records, retaining the input locations of modeled quantities."""
from bisect import bisect_right
import json
from pathlib import Path
import re


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def field_paths(value, prefix):
    if isinstance(value, dict):
        for key, child in value.items():
            path = (*prefix, key)
            yield path
            yield from field_paths(child, path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from field_paths(child, (*prefix, index))


def read_record(path, name, locations):
    text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    locations[(name,)] = f"{path}:1"
    newlines = [m.start() for m in re.finditer("\n", text)]
    # Match every string token. Only object keys have a following colon.
    strings = re.finditer(r'"(?:[^"\\]|\\.)*"\s*(:)?', text)
    keys = (m for m in strings if m[1])
    for field, match in zip(field_paths(data, (name,)), keys):
        locations[field] = f"{path}:{1 + bisect_right(newlines, match.start())}"
    return data


def location(locations, *path):
    for length in range(len(path), 0, -1):
        if path[:length] in locations:
            return locations[path[:length]]
    return "/".join(path)  # Mapping supplied directly by a Python caller.
