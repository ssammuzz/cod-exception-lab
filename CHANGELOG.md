# Changes

## 0.2.0

- Orders have details and messages, and rules for Spanish text look for eight more reasons.
- A language model can help with what the rules do not understand. It is optional, it can only
  add an alert, and it is asked outside of any transaction.
- `POST /orders/{order_id}/reviews` recommends, and `/decisions` writes down what a person decided.
- **The API needs a key.** Each one has a role: store, reviewer or auditor.
- An audit log that the database does not let anyone change.
- `migrations/` updates a database of 0.1.0 when the API starts.
- A policy that says what needs a review, 116 development orders and the protocol of the
  comparison between rules and AI.

## 0.1.0

- Five rules, storage in PostgreSQL that is safe when events arrive twice, late or at the same
  time, and an HTTP API.
