# COD Exception Lab

[![Tests](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/ssammuzz/cod-exception-lab/actions/workflows/tests.yml)

Finds the cash-on-delivery (COD) orders that a person should look at before they ship, with rules
and an optional language model. Then it measures if the model is worth it. Python, FastAPI and
PostgreSQL.

**[Read the 168 orders and what each system decided](https://samuelmolina.pages.dev/projects/cod-exception-lab/)**

[![The dashboard, with one bar for each order and variant](docs/dashboard/overview.png)](docs/evaluation.md)

In COD, the customer pays when the package arrives. An order with no stock, a charge that differs
from the agreed price, or a customer who wrote "better send me two" can cost a failed delivery. I
ran COD stores in Colombia, Peru and Mexico, and this project comes from the problems I had to solve
by hand.

## What came out

Six ways of finding 94 problems in 168 synthetic orders. An AI wrote them in a separate session,
without seeing the rules:

| | Exceptions found | False alerts |
| --- | --- | --- |
| Rules for amounts, stock and statuses | 25.5% | 0 |
| The same, and rules for Spanish text | 52.1% | 19 |
| Those rules and Qwen3.5-4B | 92.6% | 22 |
| Those rules and Swift-Qwen4-35B | 97.2% | 19 |
| Qwen3.5-4B alone | 77.3% | 5.3 |
| Swift-Qwen4-35B alone | 92.9% | 0 |

Each model answered three times, and these are the averages.

- **The models found most of what the rules missed.** Even so, no mix of rules and AI met all the
  conditions that were written before the test, so its recommendation is to keep the original rules.
- **The rules for text were right in every order used to write them**, and wrong in 64 of 168
  new ones. Testing them only with the first orders would have hidden it.
- **The price of the tokens almost does not matter.** Missed problems, false alerts and the time of
  people do.

The orders are invented, and more than half have a problem on purpose. This does not say how often
it happens in a real store. **[Read the report](docs/evaluation.md)** for the method, the mistakes
and the limits.

## See the results

Download the repository and open `dashboard/index.html`. It needs no server, no key and no internet.
You can read every order, see what each variant said, look at the mistakes and put your own costs.

| An order | Costs |
| --- | --- |
| ![An order as a shipping label, with the decision of each variant](docs/dashboard/order.png) | ![The cost of each variant with your own assumptions](docs/dashboard/costs.png) |

## Run the API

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

## How it works

```mermaid
flowchart LR
    store[Store] -->|events, details, messages| api[API]
    api --> db[(PostgreSQL)]
    db --> rules[Rules]
    rules -->|nothing found, and<br>the messages are not clear| model[Model, optional]
    rules --> person[A person decides]
    model -->|can only add an alert| person
```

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

The PostgreSQL tests are skipped unless you give them a database. They delete its contents, so create
an empty one. Two more need Node.js and Chrome.

```bash
export TEST_DATABASE_URL=postgresql://USER:PASSWORD@localhost:5432/cod_lab_test
pytest
```

The tests never need a real model: they use simulated answers. To run the API without Docker, set
`DATABASE_URL`, `API_KEYS` and `TIME_ZONE`, and start `uvicorn cod_exception_lab.api:app`.

**Repeat the evaluation.** The answers of the models are saved, so this makes the same tables, charts
and dashboard without asking anything:

```bash
python evaluation/report.py --check
```

[The report](docs/evaluation.md#reproducibility) says how to ask a model again.

| Path | Contents |
| --- | --- |
| `src/cod_exception_lab/events.py`, `orders.py` | What an order has |
| `src/cod_exception_lab/classifier.py`, `text_rules.py` | The rules |
| `src/cod_exception_lab/assistant.py`, `review.py` | The model, and how it works with the rules |
| `src/cod_exception_lab/storage.py`, `records.py`, `migrations/` | The database |
| `src/cod_exception_lab/api.py`, `access.py` | The HTTP API and its permissions |
| `evaluation/` | The orders, the protocol, the answers and the code that measures them |
| `dashboard/` | The page with the results |

## Limits

- **Synthetic data.** Real customers write in other ways, and an AI wrote these orders.
- It only recommends a review. It does not ship, charge, cancel or message anyone.
- It is meant to run on one computer, not on the internet. [Security](docs/security.md) says what is
  protected and what is missing.
- One time zone for each installation, and only Spanish text.

## Next

- Test the original rules with the larger model in new orders. It looked like the best option, but it
  was only an exploration.
- A filter that asks the model less.
- Labels from people who work in a store.

[What changed in each version](CHANGELOG.md).

## Who did what

The problem, the question and the experience with COD stores are mine, and I decide what gets built.
Claude, an AI model, wrote the code, the tests, the synthetic orders, the dashboard and the report,
including the commits merged under my name. It also chose most of the method of the evaluation.

## License

[MIT](LICENSE). The fonts of the dashboard have [their own](dashboard/fonts/LICENSE.txt).
