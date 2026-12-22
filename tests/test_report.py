"""The numbers and tables of the report."""

from report import fill

from dataset import Label
from summary import _use, kind_of
from tables import TABLES, spread
from variants import Answer, Variant


def make_label(needs_review: bool, *reasons: str, group: str = "normal") -> Label:
    return Label(needs_review, frozenset(reasons), "", group, "a_family", "CO", "blind")


def answer(needs_review: bool | None, *errors: str) -> Answer:
    return Answer(needs_review, [], "", 1.0, 100, 10, list(errors))


def test_every_failure_is_counted_once():
    contradiction = "the decision does not match the reasons"
    asked = {
        "e1": answer(True),
        "e2": answer(True, contradiction),
        "e3": answer(False, "the model took too long"),
        "e4": answer(None, "the server answered 500", "the answer is not JSON"),
    }
    decided = {order_id: bool(found.needs_review) for order_id, found in asked.items()}
    variant = Variant("AI", "model", "m", repeats=[decided], asked=[asked])
    use = _use(variant, {order_id: make_label(True) for order_id in asked})
    assert (use["timeouts"], use["server_errors"], use["bad_answers"]) == (1, 1, 2)
    assert (use["retries"], use["failed"]) == (2, 1)


def test_the_kind_of_an_order_comes_from_its_label():
    assert kind_of(make_label(True, "out_of_stock", "supply_problem")) == "data"
    assert kind_of(make_label(True, "supply_problem")) == "message"
    assert kind_of(make_label(False, group="hard_negative")) == "confusing"
    assert kind_of(make_label(False)) == "normal"


def test_repeats_show_their_extremes_only_if_they_differ():
    assert spread([2, 2, 2], str) == "2"
    assert spread([1, 2, 3], "{:.0f}".format) == "2 (1 to 3)"
    assert spread([None, None], str) == "n/a"


def test_tables_go_between_their_comments(monkeypatch):
    monkeypatch.setitem(TABLES, "quality", lambda summary: "new")
    before = "Text\n<!-- table: quality -->\nold\n<!-- end -->\nMore"
    after = "Text\n<!-- table: quality -->\nnew\n<!-- end -->\nMore"
    assert fill(before, {}) == after
