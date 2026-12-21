from datetime import datetime

import pytest

from factories import make_event


def test_key_combines_source_and_event_id():
    assert make_event(source="store-a", event_id="7").key == ("store-a", "7")


@pytest.mark.parametrize("field", ["source", "event_id", "order_id"])
def test_identifiers_must_not_be_empty(field):
    with pytest.raises(ValueError, match=field):
        make_event(**{field: " "})


@pytest.mark.parametrize("field", ["agreed_amount", "charged_amount", "stock"])
@pytest.mark.parametrize("value", [-1, 1.5, True])
def test_quantities_must_be_non_negative_integers(field, value):
    with pytest.raises(ValueError, match=field):
        make_event(**{field: value})


def test_timestamp_must_include_a_time_zone():
    with pytest.raises(ValueError, match="time zone"):
        make_event(occurred_at=datetime(2026, 12, 21, 12, 0))
