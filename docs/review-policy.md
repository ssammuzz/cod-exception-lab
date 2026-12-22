# Review policy

This page answers one question: **before this order ships, does a person have to look
at it?** It is the only reference for the labels of the evaluation. Neither the rules
nor the models are.

An order needs a review when what is registered is not what was agreed, when it cannot
be delivered as registered, or when nobody can tell.

## Reasons

Five reasons only need the numbers and the statuses. They are the
[original rules](rules.md) and no other part of the system can remove them.

| Code | When |
| --- | --- |
| `out_of_stock` | The order is confirmed and the stock is 0 |
| `amount_mismatch` | The charge differs from the agreed price |
| `currency_mismatch` | The charge uses another currency |
| `zero_agreed_amount` | The agreed price is 0 |
| `change_after_close` | Something happened after the order was delivered or cancelled |

Eight more need the details of the order or the messages:

| Code | When |
| --- | --- |
| `customer_cancels` | The customer does not want the order, and it is still open |
| `product_change` | The customer wants another product or variant, wants to add one, or accepts only with a condition that the registered product does not meet |
| `quantity_change` | The customer wants another number of units |
| `address_change` | The customer wants it delivered in another place |
| `date_change` | The customer cannot or does not want to receive it on the registered date |
| `price_dispute` | The customer or the store says a price, a discount or a fee that does not match the agreed price |
| `supply_problem` | There are not enough units, or the supplier says that the ordered variant is not available, will be late, or is not what the order says |
| `unclear` | Something is still open, and its answer decides if the order can ship: a condition that nobody has confirmed, a customer who has not decided, or one who does not recognize the order |

An order can have several reasons.

## The last word counts

Messages are read in order. What matters is how things stand after the last one. A
customer who cancels and later says "send it" wants the order.

## No review

- The order already has the change that the customer asked for.
- The message is about another order, or about something that happened before.
- The customer only asks, for example about the warranty, returns or how to pay, and the
  answer does not leave anything open.
- Instructions for the courier: call first, leave it with a neighbor, or a time of the
  same day.
- The address is the same with other words, or has more references.
- The price that they mention is the agreed one.
- The supplier talks about a variant that nobody ordered, or says that the ordered one is
  available again.
- The order is already closed in the way that the customer wants.
- The order is still `pending` and the customer has not answered yet. Waiting is normal.

## Doubts when labeling

- A new date only matters if it does not fit the registered one. "From the 12th" fits an
  order for the 12th.
- A question can hide a condition. "Is it the blue one? If not, I don't want it" is open
  until someone answers.
- If two careful people could disagree after reading this page, the order is a bad test
  case. It has to be rewritten, not decided by a vote.
