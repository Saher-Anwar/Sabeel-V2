"""Contract-level smoke test: ``openapi.json`` is the app's spec and Schemathesis loads it."""

import json

import schemathesis
from scripts.export_openapi import OPENAPI_PATH, build_spec, render


def test_committed_openapi_json_equals_the_generated_spec() -> None:
    assert OPENAPI_PATH.read_text() == render(build_spec())


def test_schemathesis_loads_the_spec_on_python_314() -> None:
    schema = schemathesis.openapi.from_dict(json.loads(OPENAPI_PATH.read_text()))
    assert list(schema.get_all_operations()) == []  # no routes until M3
