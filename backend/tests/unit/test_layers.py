"""Layering rules of the backend, checked on the source text so they hold in CI as well.

routes -> db_services (the only layer with queries) and services (pure); agents reach the
database only through their context's port.
"""

import re

import pytest

from src.config import BACKEND_DIR

RULES = [
    (
        "only db_services queries a session",
        ("src/routes", "src/services", "src/auth", "src/agents"),
        r"\b(db|session)\.(query|add|commit|execute|scalars?|delete|flush|refresh|get|begin)\(",
    ),
    ("no HTTP errors below the routes", ("src/database", "src/services"), r"HTTPException"),
    (
        "services and agents do not import the database",
        ("src/services", "src/agents"),
        r"^\s*(from|import) src\.database\.(db\b|db_services)",
    ),
    ("services and database do not import agents", ("src/services", "src/database"), r"^\s*(from|import) src\.agents"),
    ("the schema comes from migrations only", ("src", "main.py"), r"create_all"),
]


@pytest.mark.parametrize(("rule", "folders", "pattern"), RULES, ids=[r[0] for r in RULES])
def test_layer_rule(rule, folders, pattern):
    regex = re.compile(pattern)
    files = [
        path
        for folder in folders
        for path in ([BACKEND_DIR / folder] if folder.endswith(".py") else sorted((BACKEND_DIR / folder).rglob("*.py")))
    ]
    assert files, rule
    found = [
        f"{path.relative_to(BACKEND_DIR)}:{number}: {line.strip()}"
        for path in files
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if regex.search(line)
    ]
    assert found == [], rule
