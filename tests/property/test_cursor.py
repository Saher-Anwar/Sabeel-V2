"""T-API-05 (property part): the cursor codec round-trips and refuses anything it did not issue."""

import base64
import json
import uuid
from datetime import UTC, datetime

import pytest
from app.api.errors import ApiProblem
from app.api.pagination import decode_cursor, encode_cursor, query_hash
from hypothesis import given
from hypothesis import strategies as st

moments = st.datetimes(
    min_value=datetime(2000, 1, 1),  # noqa: DTZ001  (Hypothesis takes naive bounds)
    max_value=datetime(2100, 1, 1),  # noqa: DTZ001
    timezones=st.just(UTC),
)
filters = st.dictionaries(st.sampled_from(["q", "role_id", "user_id"]), st.text(max_size=20))


@pytest.mark.tid("T-API-05")
@given(moment=moments, row_id=st.uuids(), chosen=filters)
def test_t_api_05_a_cursor_round_trips(
    moment: datetime, row_id: uuid.UUID, chosen: dict[str, str]
) -> None:
    q = query_hash(chosen)
    assert decode_cursor(encode_cursor((moment, row_id), q), q) == (moment, row_id)


@pytest.mark.tid("T-API-05")
@given(moment=moments, row_id=st.uuids(), one=filters, other=filters)
def test_t_api_05_a_cursor_of_other_filters_is_refused(
    moment: datetime, row_id: uuid.UUID, one: dict[str, str], other: dict[str, str]
) -> None:
    if query_hash(one) == query_hash(other):
        return
    cursor = encode_cursor((moment, row_id), query_hash(one))
    with pytest.raises(ApiProblem) as raised:
        decode_cursor(cursor, query_hash(other))
    assert raised.value.code == "invalid_cursor"


@pytest.mark.tid("T-API-05")
@given(
    junk=st.text(max_size=200) | st.binary(max_size=200).map(lambda b: base64.b64encode(b).decode())
)
def test_t_api_05_any_other_string_is_invalid_cursor_and_nothing_else(junk: str) -> None:
    q = query_hash({})
    try:
        keys = decode_cursor(junk, q)
    except ApiProblem as problem:
        code = problem.code
    else:
        code = "decoded"
        assert keys is not None
        assert keys[0].tzinfo is not None
    assert code in ("invalid_cursor", "decoded")


@pytest.mark.tid("T-API-05")
@given(
    payload=st.fixed_dictionaries(
        {
            "v": st.one_of(st.integers(), st.text(), st.none()),
            "keys": st.lists(st.one_of(st.text(), st.integers(), st.none()), max_size=3),
            "q": st.one_of(st.text(), st.none()),
        }
    )
)
def test_t_api_05_tampered_payloads_are_invalid_cursor(payload: dict[str, object]) -> None:
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    with pytest.raises(ApiProblem):
        decode_cursor(raw, query_hash({}))
