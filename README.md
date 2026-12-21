# COD Exception Lab

[![Tests](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml)

A backend project about cash-on-delivery (COD) orders: which order updates need
a person to look at them before the package ships?

In COD, the customer pays when the package arrives. A confirmed order with no
stock, or a charge that differs from the agreed price, costs a failed delivery.
I ran COD stores in Colombia, and this project comes from the problems I had to
solve by hand.

> **Status: second milestone.** The rules work, and events are saved in
> PostgreSQL. There is no API or AI component yet.

## Question

Does a read-only AI agent catch enough missed exceptions to justify its extra
alerts, latency and cost, compared with simple rules? If better rules do the
same job for less, that is a valid answer.

## Run the tests

Requires Python 3.12 or newer.

```bash
git clone https://github.com/ssammuzz/cod-exception-lab.git
cd cod-exception-lab
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

The PostgreSQL tests are skipped unless you give them an empty database. They
delete its contents:

```bash
export TEST_DATABASE_URL=postgresql://USER:PASSWORD@localhost:5432/cod_lab_test
pytest
```

## Example

```python
from datetime import UTC, datetime

from cod_exception_lab.classifier import classify_event
from cod_exception_lab.events import OrderEvent, OrderStatus

event = OrderEvent(
    source="demo-store",
    event_id="evt-001",
    order_id="order-001",
    status=OrderStatus.CONFIRMED,
    occurred_at=datetime(2026, 12, 21, 12, 0, tzinfo=UTC),
    agreed_amount=50_000,
    agreed_currency="COP",
    charged_amount=55_000,
    charged_currency="COP",
    stock=0,
)

print(sorted(classify_event(event)))
# [<ExceptionCode.AMOUNT_MISMATCH: 'amount_mismatch'>, <ExceptionCode.OUT_OF_STOCK: 'out_of_stock'>]
```

## What is here

| Path | Contents |
| --- | --- |
| `src/cod_exception_lab/events.py` | The order event and its validation |
| `src/cod_exception_lab/classifier.py` | The rules that only need the event |
| `src/cod_exception_lab/storage.py` | Saving events and order statuses in PostgreSQL |
| `docs/rules.md` | What each rule means, and the test cases |
| `docs/storage.md` | How repeated, late and simultaneous events are saved |
| `tests/` | Tests, with synthetic data only |

## Plan

- [x] Event model, rules, continuous integration
- [x] Rules-only classifier and deduplication
- [x] PostgreSQL storage that is safe when an event arrives twice
- [ ] HTTP API with FastAPI
- [ ] Evaluation set and rules-only baseline
- [ ] Read-only agent, compared against the baseline

## Limits

- All orders are synthetic, so results will not estimate how often these
  problems happen in a real store.
- The project only recommends a review. It does not ship, charge or message
  anyone.

## AI assistance

Claude wrote the code and tests so far, including the commits merged under my
name. The pull requests say which changes it wrote. The problem comes from my
experience running COD stores.
