"""Check that every language has the texts English has, with the same placeholders.

Every custom_components/<domain>/translations/<language>.json has exactly the
keys of strings.json, and every value keeps the placeholders ({name}) and
references ([%key:...%]) of the English text, so nothing falls back to English
unnoticed and no text loses a value. Shared: unchanged in every integration.

Usage: python3 .github/scripts/check-translations.py
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys

PLACEHOLDER = re.compile(r"\{\w+\}|\[%key:[^%]+%\]")


def flatten(data: object, path: str = "") -> dict[str, str]:
    """The strings of a nested JSON object by their dotted path."""
    if isinstance(data, dict):
        out: dict[str, str] = {}
        for key, value in data.items():
            out.update(flatten(value, f"{path}.{key}" if path else key))
        return out
    return {path: data if isinstance(data, str) else json.dumps(data)}


def compare(name: str, english: dict[str, str], other: dict[str, str]) -> list[str]:
    """What a language lacks, has too much or writes with other placeholders."""
    problems = [f"{name}: missing {key}" for key in sorted(english.keys() - other.keys())]
    problems += [f"{name}: unknown {key}" for key in sorted(other.keys() - english.keys())]
    for key in sorted(english.keys() & other.keys()):
        want = sorted(PLACEHOLDER.findall(english[key]))
        got = sorted(PLACEHOLDER.findall(other[key]))
        if want != got:
            problems.append(f"{name}: {key} has {got}, English {want}")
    return problems


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    (package,) = (p.parent for p in (root / "custom_components").glob("*/manifest.json"))
    english = flatten(json.loads((package / "strings.json").read_text(encoding="utf-8")))
    problems: list[str] = []
    for path in sorted((package / "translations").glob("*.json")):
        other = flatten(json.loads(path.read_text(encoding="utf-8")))
        problems += compare(f"translations/{path.name}", english, other)
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
