"""The rules for text. The orders of the development set are the complete list of cases."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cod_exception_lab.events import OrderStatus
from cod_exception_lab.text_rules import is_plain, normalize, text_reviews
from factories import make_details, make_order


@pytest.mark.parametrize(
    ("message", "reasons"),
    [
        ("ya no lo quiero", {"customer_cancels"}),
        ("No lo cancelen, sí lo quiero", set()),
        ("El mes pasado cancelé otro pedido. Este sí", set()),
        ("mejor en rojo", {"product_change"}),
        ("mándeme 3 por favor", {"quantity_change"}),
        ("Envíelo a la Calle 20 # 8-14", {"address_change"}),
        ("Es en la Cl 10 # 5-51, casa azul esquinera", set()),
        ("a partir del 26 puedo recibir", {"date_change"}),
        ("a partir del 23 puedo recibir", set()),
        ("me dijeron que eran $40.000", {"price_dispute"}),
        ("¿son 50 mil, cierto?", set()),
        ("déjeme pensarlo", {"unclear"}),
    ],
)
def test_customer_messages(message, reasons):
    details = make_details(variant="negro, talla M") if "rojo" in message else make_details()
    assert text_reviews(make_order(message, details=details)) == reasons


@pytest.mark.parametrize(
    ("message", "reasons"),
    [
        ("Agotado", {"supply_problem"}),
        ("El rojo está agotado, del negro hay stock", set()),
        ("Se terminó, pero ya llegó más", set()),
    ],
)
def test_supplier_messages(message, reasons):
    assert text_reviews(make_order(("supplier", message))) == reasons


def test_f08_a_pending_condition_needs_review():
    order = make_order(("store", "No entregar hasta que confirme el cambio"))
    assert text_reviews(order) == {"unclear"}


def test_f09_a_confirmed_change_needs_no_review():
    assert text_reviews(make_order("Ya confirmé el cambio, sí pueden entregar")) == set()


def test_the_last_word_counts():
    assert text_reviews(make_order("cancélelo", "perdón, sí lo quiero, mándelo")) == set()
    assert text_reviews(make_order("sí confirmo", "ya no lo quiero")) == {"customer_cancels"}


def test_a_closed_order_has_nothing_to_ask():
    assert text_reviews(make_order("ya no lo quiero", status=OrderStatus.CANCELLED)) == set()


def test_there_have_to_be_enough_units():
    order = make_order(details=make_details(quantity=3), stock=2)
    assert text_reviews(order) == {"supply_problem"}


def test_prices_of_peru_and_mexico_have_cents():
    price = {"agreed_amount": 12990, "agreed_currency": "PEN"}
    assert text_reviews(make_order("son 129.90 soles ¿no?", **price)) == set()
    assert text_reviews(make_order("decía 99 soles", **price)) == {"price_dispute"}


def test_normalize():
    assert normalize("Siii xfa, mándelo a la Cra 15 mañana") == (
        "si por favor, mandelo a la carrera 15 manana"
    )


def test_plain_confirmations_need_no_model():
    assert is_plain(make_order("Sí, confirmo. Muchas gracias!"))
    assert not is_plain(make_order("Sí, confirmo, pero..."))


@given(st.lists(st.tuples(st.sampled_from(["customer", "store", "supplier"]), st.text())))
def test_any_text_can_be_read(messages):
    order = make_order(*messages)
    text_reviews(order)
    is_plain(order)
