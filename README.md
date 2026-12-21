# COD Exception Lab

[![Tests](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml)

A backend project about cash-on-delivery (COD) orders: which order updates need
a person to look at them before the package ships?

In COD, the customer pays when the package arrives. A confirmed order with no
stock, or a charge that differs from the agreed price, costs a failed delivery.
I ran COD stores in Peru, Colombia and Mexico, and this project comes from the
problems I had to solve by hand.

> **Status: just started.** The event model and its tests work. The classifier
> is not implemented yet, and its tests are marked as pending. There is no API,
> database or AI component yet.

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

Tests that wait for the classifier appear as `xfailed`.

## What is here

| Path | Contents |
| --- | --- |
| `src/cod_exception_lab/events.py` | The order event and its validation |
| `src/cod_exception_lab/classifier.py` | Classifier interface, not implemented yet |
| `docs/rules.md` | The three review rules and the planned test cases |
| `tests/` | Tests, with synthetic data only |

## Plan

- [x] Event model, first three rules, continuous integration
- [ ] Rules-only classifier and deduplication
- [ ] PostgreSQL storage that is safe when an event arrives twice
- [ ] HTTP API with FastAPI
- [ ] Evaluation set and rules-only baseline
- [ ] Read-only agent, compared against the baseline

## Limits

- All orders are synthetic, so results will not estimate how often these
  problems happen in a real store.
- The project only recommends a review. It does not ship, charge or message
  anyone.

## AI assistance

The initial structure, event model and first tests were written with Claude.
Later AI-assisted changes will say so in the commit or pull request.
