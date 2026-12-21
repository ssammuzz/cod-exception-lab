# COD Exception Lab

[![Tests](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml)

A service that receives cash-on-delivery (COD) order updates and says which ones
a person should look at before the package ships. Python, FastAPI and
PostgreSQL.

In COD, the customer pays when the package arrives. A confirmed order with no
stock, or a charge that differs from the agreed price, costs a failed delivery.
I ran COD stores in Colombia, and this project comes from the problems I had to
solve by hand.

> **Status: v0.1.0.** The rules, the storage and the API work. There is no AI
> component yet. All the data is synthetic.

## Try it

With Docker:

```bash
git clone https://github.com/ssammuzz/cod-exception-lab.git
cd cod-exception-lab
docker compose up --build --wait
curl http://localhost:8000/events -H "Content-Type: application/json" -d @examples/event.json
```

```json
{"order_id":"order-001","review":["amount_mismatch","out_of_stock"]}
```

Send it again: the answer is the same, with status 200 instead of 201, and
nothing is saved twice. `http://localhost:8000/orders/order-001` shows the order
and `http://localhost:8000/docs` lists everything the API accepts. On Windows,
use `curl.exe`.

## What it checks

| Code | When |
| --- | --- |
| `out_of_stock` | The order is confirmed and there is no stock |
| `amount_mismatch` | The charge differs from the agreed price |
| `currency_mismatch` | The charge uses another currency |
| `zero_agreed_amount` | The agreed price is 0, so it is probably missing |
| `change_after_close` | Something happened after the order was delivered or cancelled |

## What was hard

Webhooks arrive twice, late and at the same time. The result has to be the same:

- **Twice**: the database rejects the second copy, even if both arrive together.
- **Late**: the time of the event decides, not its arrival. The tests send 125
  sequences of three updates in all their orders and expect the same result.
- **At the same time**: updates of one order wait for each other.

[docs/storage.md](docs/storage.md) explains these decisions, and
[docs/rules.md](docs/rules.md) lists the rules with their test cases.

## Work on it

Requires Python 3.12 or newer.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

The PostgreSQL tests are skipped unless you give them a database. They delete
its contents, so create an empty one:

```bash
export TEST_DATABASE_URL=postgresql://USER:PASSWORD@localhost:5432/cod_lab_test
pytest
```

To run the API without Docker, set `DATABASE_URL` and start
`uvicorn cod_exception_lab.api:app`.

| Path | Contents |
| --- | --- |
| `src/cod_exception_lab/events.py` | The order event and its validation |
| `src/cod_exception_lab/classifier.py` | The rules that only need the event |
| `src/cod_exception_lab/storage.py`, `schema.sql` | Saving events and order statuses |
| `src/cod_exception_lab/api.py` | The HTTP API |
| `tests/` | Tests, with synthetic data only |

## Plan

- [x] Rules and deduplication
- [x] PostgreSQL storage that is safe when an event arrives twice
- [x] HTTP API with FastAPI
- [ ] Evaluation set and rules-only baseline
- [ ] Read-only agent, compared against the baseline

The question behind the last two steps: does a read-only AI agent catch enough
missed exceptions to justify its extra alerts, latency and cost, compared with
simple rules? If better rules do the same job for less, that is a valid answer.

## Limits

- The API has no login. It is meant to run on one computer, not on the internet.
- The data is synthetic, so the results do not estimate how often these problems
  happen in a real store.
- The project only recommends a review. It does not ship, charge or message
  anyone.

## AI assistance

Claude wrote the code, the tests and the documentation, including the commits
merged under my name. The problem comes from my experience running COD stores,
and I decide what gets built.

## License

[MIT](LICENSE)
