# COD Exception Lab

[![Tests](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml)

A service that receives cash-on-delivery (COD) orders and says which ones a person
should look at before the package ships. Python, FastAPI and PostgreSQL.

In COD, the customer pays when the package arrives. A confirmed order with no
stock, a charge that differs from the agreed price, or a customer who wrote "better
send me two" can cost a failed delivery. I ran COD stores in Colombia, Peru and
Mexico, and this project comes from the problems I had to solve by hand.

> **Status: v0.2.0.** The rules, the messages, the API and an optional model work. The
> comparison between rules and AI has [a protocol](evaluation/protocol.md) and no results
> yet. All the data is synthetic.

## Try it

With Docker:

```bash
git clone https://github.com/ssammuzz/cod-exception-lab.git
cd cod-exception-lab
docker compose up --build --wait
```

Send an order, what it says, and a message of the customer:

```bash
export H="Content-Type: application/json" STORE="Authorization: Bearer demo-store-key"
curl localhost:8000/events -H "$H" -H "$STORE" -d @examples/event.json
curl localhost:8000/orders/order-001/details -X PUT -H "$H" -H "$STORE" -d @examples/details.json
curl localhost:8000/messages -H "$H" -H "$STORE" -d @examples/message.json
```

And ask if somebody should look at it:

```bash
curl localhost:8000/orders/order-001/reviews -X POST -H "Authorization: Bearer demo-reviewer-key"
```

```json
{"needs_review": true, "reasons": ["amount_mismatch", "out_of_stock", "quantity_change"], "...": ""}
```

Send the event again: the answer is the same, with status 200 instead of 201, and
nothing is saved twice. `http://localhost:8000/docs` lists everything the API accepts.

## What it checks

| Code | When |
| --- | --- |
| `out_of_stock` | The order is confirmed and there is no stock |
| `amount_mismatch` | The charge differs from the agreed price |
| `currency_mismatch` | The charge uses another currency |
| `zero_agreed_amount` | The agreed price is 0, so it is probably missing |
| `change_after_close` | Something happened after the order was delivered or cancelled |

Those five only need the numbers. [Eight more](docs/review-policy.md) need the details or the
messages, such as a customer who cancels, wants another size or has another address. Rules
for Spanish text look for them, and [a model can help](docs/assistant.md) with what they do not
understand. The model can add an alert, but never remove one.

## What was hard

Webhooks arrive twice, late and at the same time. The result has to be the same:

- **Twice**: the database rejects the second copy, even if both arrive together.
- **Late**: the time of the event decides, not its arrival. The tests send 125
  sequences of three updates in all their orders and expect the same result.
- **At the same time**: updates of one order wait for each other.
- **The model fails**: it is asked outside of any transaction, so it cannot lose or block
  an event, and the rules decide alone.

[docs/storage.md](docs/storage.md) explains these decisions,
[docs/rules.md](docs/rules.md) lists the rules with their test cases, and
[docs/security.md](docs/security.md) says who can do what.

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

To run the API without Docker, set `DATABASE_URL` and `API_KEYS` and start
`uvicorn cod_exception_lab.api:app`.

| Path | Contents |
| --- | --- |
| `src/cod_exception_lab/events.py`, `orders.py` | What an order has |
| `src/cod_exception_lab/classifier.py`, `text_rules.py` | The rules |
| `src/cod_exception_lab/assistant.py`, `review.py` | The model, and how it works with the rules |
| `src/cod_exception_lab/storage.py`, `records.py`, `migrations/` | The database |
| `src/cod_exception_lab/api.py`, `access.py` | The HTTP API and its permissions |
| `evaluation/` | The synthetic orders and the comparison |

## Limits

- It is meant to run on one computer, not on the internet. [Security](docs/security.md)
  says what is missing.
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
