# Review rules

A rule flags an event for a person to check. It never changes an order.

| Code | Flag the event when | Why it matters |
| --- | --- | --- |
| `out_of_stock` | the order is `confirmed` and `stock` is 0 | The customer said yes, but there is nothing to ship. |
| `amount_mismatch` | both currencies are equal and `charged_amount` differs from `agreed_amount` | The courier would collect a different amount from the one the customer accepted. |
| `currency_mismatch` | `charged_currency` differs from `agreed_currency` | The amounts cannot be compared without a conversion nobody approved. |

An event can break more than one rule. `amount_mismatch` is not evaluated when
the currencies differ.

## Repeated events

Stores and couriers can deliver the same webhook more than once.

- Same `(source, event_id)` and same content: a repeat. Keep the first one.
- Same `(source, event_id)` and different content: a conflict. Raise an error
  instead of guessing which version is right.

## Planned test cases

| ID | Case | Expected result | Status |
| --- | --- | --- | --- |
| F01 | Confirmed, in stock, amounts match | No review | Test written |
| F02 | Same event twice | One event kept | Test written |
| F03 | Same key, different amount | Conflict | Test written |
| F05 | Confirmed with no stock | `out_of_stock` | Test written |
| F06 | Agreed 50,000, charged 55,000 | `amount_mismatch` | Test written |
| F11 | Unexpected currency | `currency_mismatch` | Test written |

Missing fields, late updates, invalid status changes, free-text notes and model
failures (F04, F07 to F10 and F12) come with the API and the later milestones.
