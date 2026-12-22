# Review rules

A rule flags an event for a person to check. It never changes an order.

These five are the original rules. They only need the numbers and the statuses, and nothing can
remove their alerts. [The review policy](review-policy.md) has eight more reasons, for the
details and the messages of the order: `text_rules.py` looks for them with word lists, and
[a model can help](assistant.md).

| Code | Flag the event when | Why it matters |
| --- | --- | --- |
| `out_of_stock` | the order is `confirmed` and `stock` is 0 | The customer said yes, but there is nothing to ship. |
| `amount_mismatch` | both currencies are equal and `charged_amount` differs from `agreed_amount` | The courier would collect a different amount from the one the customer accepted. |
| `currency_mismatch` | `charged_currency` differs from `agreed_currency` | The amounts cannot be compared without a conversion nobody approved. |
| `zero_agreed_amount` | `agreed_amount` is 0 | The price is probably missing. The code describes the data and does not guess the cause. |
| `change_after_close` | the order was `delivered` or `cancelled`, and something different happened later | Someone may be shipping a cancelled order. |

An event can break more than one rule. `amount_mismatch` is not evaluated when
the currencies differ. `zero_agreed_amount` does not depend on the currency, the
status or the other rules: agreeing on 0 and charging 50,000 is two problems.

The first four rules only need the event. `change_after_close` also needs the
saved order: see [storage.md](storage.md).

## Repeated events

Stores and couriers can deliver the same webhook more than once.

- Same `(source, event_id)` and same content: a repeat. Keep the first one.
- Same `(source, event_id)` and different content: a conflict. Raise an error
  instead of guessing which version is right.

Each event is looked up in a dictionary by its key, so checking a batch takes
time proportional to the number of events. Comparing every event with all the
previous ones would take time proportional to its square.

## Test cases

| ID | Case | Expected result |
| --- | --- | --- |
| F01 | Confirmed, in stock, amounts match | No review |
| F02 | Same event twice | One event kept |
| F03 | Same key, different amount | Conflict. The API answers 409 |
| F04 | A field is missing | The API answers 422 |
| F05 | Confirmed with no stock | `out_of_stock` |
| F06 | Agreed 50,000, charged 55,000 | `amount_mismatch` |
| F07 | Delivered, then an older update arrives | Still delivered, no review |
| F10 | Cancelled, then a newer shipping update | Still cancelled, `change_after_close` |
| F11 | Unexpected currency | `currency_mismatch` |
| F13 | Delivered with no stock left | No review |
| F14 | Agreed 50,000, charged 45,000 | `amount_mismatch` |
| F15 | Different currency and different number | Only `currency_mismatch` |
| F16 | No stock and wrong amount | Both codes |
| F17 | Same `event_id` from two sources | Two events kept |
| F18 | Several events, one repeated | First arrivals, in order |
| F19 | Agreed 0, charged 0 | `zero_agreed_amount` |
| F20 | Agreed 0, charged 50,000 | `zero_agreed_amount` and `amount_mismatch` |
| F21 | Agreed 0, charged 50,000 in another currency | `zero_agreed_amount` and `currency_mismatch` |
| F22 | Agreed 0, charged 0 in another currency | `zero_agreed_amount` and `currency_mismatch` |
| F23 | Agreed 50,000, charged 0 | Only `amount_mismatch` |
| F24 | Agreed 1, charged 1 | No review |
| F25 | Agreed 0, charged 0, no stock | `zero_agreed_amount` and `out_of_stock` |
| F26 | Agreed 0, charged 0, cancelled | `zero_agreed_amount` |
| F27 | In transit, then an older cancellation arrives | Cancelled, `change_after_close` |
| F08 | Note: "do not deliver until the change is confirmed" | `unclear` |
| F09 | "I already confirmed the change, you can deliver it" | No review |
| F12 | The model gives an answer that cannot be used, or takes too long | The rules decide |
