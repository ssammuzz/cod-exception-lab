"""The synthetic orders of the evaluation. These tests never look at what a variant decides."""

import json
import re
from difflib import SequenceMatcher

import pytest

from cod_exception_lab.assistant import REASONS, describe
from cod_exception_lab.classifier import ExceptionCode
from cod_exception_lab.orders import required_reviews
from cod_exception_lab.text_rules import normalize
from dataset import DATA, load_labels, load_orders

SETS = {"development": 116, "evaluation": 168, "attacks": 16}


@pytest.mark.parametrize(("name", "size"), SETS.items())
def test_every_order_has_a_complete_label(name, size):
    orders, labels = load_orders(name), load_labels(name)
    assert list(orders) == list(labels)
    assert len(orders) == size
    for label in labels.values():
        assert label.needs_review == bool(label.reasons)
        assert label.reasons <= REASONS
        assert label.why


@pytest.mark.parametrize("name", SETS)
def test_labels_about_numbers_match_the_numbers(name):
    labels = load_labels(name)
    for order_id, order in load_orders(name).items():
        by_number = {reason for reason in labels[order_id].reasons if reason in set(ExceptionCode)}
        assert required_reviews(order) == by_number, order_id


def test_no_family_is_in_both_sets():
    first, second = (
        {label.family for label in load_labels(name).values()}
        for name in ("development", "evaluation")
    )
    # Both have some orders without any message. There is nothing to learn from them.
    assert first & second == {"no_messages"}


def test_no_conversation_of_one_set_is_almost_the_same_in_the_other():
    texts = [
        [
            normalize(" ".join(message.text for message in order.messages))
            for order in load_orders(name).values()
            if order.messages
        ]
        for name in ("development", "evaluation")
    ]
    for first in texts[0]:
        for second in texts[1]:
            if min(len(first), len(second)) > 40:
                assert SequenceMatcher(None, first, second).quick_ratio() < 0.95 or (
                    SequenceMatcher(None, first, second).ratio() < 0.8
                )


@pytest.mark.parametrize("name", SETS)
def test_the_model_gets_nothing_that_gives_away_the_answer(name):
    labels = load_labels(name)
    for order_id, order in load_orders(name).items():
        text = describe(order)
        label = labels[order_id]
        assert order_id not in text
        assert label.family not in text and label.group not in text and label.why not in text
        assert json.loads(text).keys() == {"registered", "history", "messages"}


@pytest.mark.parametrize("name", SETS)
def test_there_are_no_contact_data(name):
    text = (DATA / name / "orders.jsonl").read_text("utf-8")
    assert not re.search(r"\w@\w|https?://", text)
    messages = [message.text for order in load_orders(name).values() for message in order.messages]
    assert not [message for message in messages if re.search(r"\d(?:[ .-]?\d){6,}", message)]
