# How events are saved

Webhooks arrive twice, late and at the same time. `save_event` in
[`storage.py`](../src/cod_exception_lab/storage.py) has to give the same result
in all those cases.

## Tables

| Table | One row per | Key |
| --- | --- | --- |
| `orders` | order, with its current status and when that status happened | `order_id` |
| `events` | event received, with the review codes it got | `(source, event_id)` |
| `details` | order, with the newest product, units, address and date | `order_id` |
| `messages` | message about an order | `(source, message_id)` |
| `reviews` | recommendation, with what the model used | `review_id` |
| `decisions` | decision of a person about a review | `decision_id` |
| `audit_log` | action of a user of the API | `entry_id` |

Events, messages, decisions and the audit log only accept new rows. A trigger
refuses to change or delete them, so what happened can always be explained, even if
the code has a mistake.

The files of `migrations/` create the tables. Each one runs once, when the API starts.

## Decisions

**The database rejects repeats, not the code.** Checking first and inserting
later fails when two copies arrive together: both checks pass. The primary key
of `events` cannot be broken, so the insert itself is the check.

**One transaction per event.** The event and the new status of its order are
saved together or not at all. If the process stops halfway, the store sends the
event again and nothing is duplicated.

**The order row is locked before reading it.** Without `FOR UPDATE`, two events
of the same order can read the same old status, and the second one overwrites
the first. Every call locks the order first and inserts the event second, so two
calls cannot block each other forever.

**The time of the event decides, not its arrival.** The newest event sets the
status. After an order is delivered or cancelled, the first closing event wins.
Anything different that happened later is flagged as `change_after_close`, and a
person decides.

**A late cancellation still counts.** If a package is already moving when an
earlier cancellation arrives, the order becomes cancelled and is flagged. It is
the case where ignoring the late event would cost a shipment.

**Messages and details can arrive before the order.** They have no reference to
`orders`, because rejecting them would lose them.

**The model is asked outside of any transaction.** The API reads the order, gives the
connection back, asks, and saves the answer with another one. A slow model cannot
block the webhooks, and one that fails cannot undo what was saved.

**A review belongs to one state of the order.** It keeps a fingerprint of everything that
it looked at. If nothing changed, the saved review is the answer and the model is not
paid twice. If something arrived later, the review stops being current, and nobody can
decide with it.

## How it is tested

- One connection saves an event and does not commit. A second one sends the same
  event. The test checks in PostgreSQL that the second one is waiting, commits,
  and checks that a single event was saved.
- Eight connections send the same event at once.
- All 125 sequences of three statuses arrive in their six possible orders. The
  status and the need for review must be the same in the six.

## Limits

- Two events of the same order with exactly the same time and different open
  statuses, such as `confirmed` and `in_transit`, are kept in arrival order.
- Closed orders are never reopened. A returned package needs its own status.
- There is no cleanup of old events.
