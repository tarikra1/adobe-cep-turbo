"""v0.2.0 Extensions: ES3 ExtendScript static syntax pre-validator before live After Effects CEP dispatch."""

from __future__ import annotations
import re

ES6_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("es6_const", re.compile(r"\bconst\s+[A-Za-z_$]"), "After Effects ES3 does not support `const`; use `var`."),
    ("es6_let", re.compile(r"\blet\s+[A-Za-z_$]"), "After Effects ES3 does not support `let`; use `var`."),
    ("es6_arrow", re.compile(r"=>"), "After Effects ES3 does not support arrow functions (`=>`); use `function() {}`."),
    ("es6_template_literal", re.compile(r"`[^`]*\$\{[^`]+\}[^`]*`"), "After Effects ES3 does not support backtick template literals."),
]


def lint_extendscript_es3(jsx_source: str) -> list[dict[str, object]] :
    violations: list[dict[str, object]] = []
    for line_no, line in enumerate(jsx_source.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("//"):
            continue
        for rule_id, pattern, message in ES6_PATTERNS:
            if pattern.search(line):
                violations.append({"line": line_no, "rule": rule_id, "message": message})
    return violations
