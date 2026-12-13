"""T-API-02 (file half): ``openapi.json`` is the app's spec; oasdiff runs in ``make api-diff``."""

import json

import pytest
import schemathesis
from scripts.export_openapi import OPENAPI_PATH, build_spec, render


@pytest.mark.tid("T-API-02")
def test_t_api_02_committed_openapi_json_equals_the_generated_spec() -> None:
    assert OPENAPI_PATH.read_text() == render(build_spec())


def test_schemathesis_loads_the_spec_on_python_314() -> None:
    schema = schemathesis.openapi.from_dict(json.loads(OPENAPI_PATH.read_text()))
    assert len(list(schema.get_all_operations())) == 14
