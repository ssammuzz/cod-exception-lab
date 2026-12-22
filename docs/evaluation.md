# Rules vs. LLMs for cash-on-delivery order exception detection

**An empirical evaluation of accuracy, cost and reliability**

Samuel Molina Zabala · 22 December 2026 · cod-exception-lab 0.3.0

> This is a technical report from a personal project. It has not been peer reviewed. All the
> orders are synthetic. Claude, an AI model made by Anthropic, wrote the code, the orders, the
> labels and this text, chose most of the method and ran the experiment. The problem and the
> question are mine, from my experience with cash-on-delivery stores.

## Abstract

In cash on delivery, an order that ships with an unresolved problem can come back unpaid. This
report asks if a language model finds those orders better than simple rules, and if that is
worth its cost, its latency and the extra complexity. It compares six configurations in 168
synthetic orders, 94 of them with a problem: five rules for numbers and statuses, the same with
rules for Spanish text, those improved rules with a model of 4 or 35 billion parameters, and each
model alone. The author of the orders never saw the rules, and everything was frozen before the
test.

**The models found most of what the rules missed.** With the larger one, the improved rules went
from 52.1% to 97.2% of the exceptions, without new false alerts. **Even so, the hybrid did not meet
all the conditions written before the test:** it asked the model about 53.6% of the orders, and the
limit was 50%. By that protocol the recommendation is to keep the original rules. The most useful
finding was another one: the rules for text were right in all the orders used to write them, and
wrong in 64 of the 168 new ones. More than half of these orders have a problem on purpose, so
nothing here says how often it happens in a real store.

## Business context

The customer pays when the package arrives. If they no longer want it, moved the date or expect
another price, the store pays for shipping both ways. Many of those problems are visible before
the package leaves. Some are in the data, such as an order with no stock. Others are only in the
conversation: "that watch was for my boyfriend and we broke up".

Looking at every order by hand takes time. The system only recommends which ones a person should
look at. It does not ship, cancel, charge or message anyone.

## Research questions

1. Does a model find exceptions that the rules miss?
2. How many false alerts does it add?
3. Does it lose alerts that the rules already gave?
4. What does it cost in time, tokens, money and work for people?
5. What happens when it fails, or when a message tries to trick it?
6. In which kind of store would it be worth it?

"The rules are enough" was a valid answer from the start.

## System architecture

```mermaid
flowchart LR
    events[Events, details<br>and messages] --> api[API]
    api --> db[(PostgreSQL)]
    db --> rules[Original rules]
    rules -->|alert| person[A person looks at it]
    rules -->|nothing| text[Rules for text]
    text -->|alert| person
    text -->|nothing| filter{Is it ambiguous?}
    filter -->|yes| model[Model]
    filter -->|no| ship[No review]
    model -->|suggests a reason| person
    model -->|nothing, or it fails| ship
```

The model is asked after the event is saved and outside of any transaction, so it cannot lose or
block an order. It can add an alert, and it cannot remove one.
[More about the model](assistant.md), [the storage](storage.md) and [the rules](rules.md).

## Dataset construction

All the orders are invented, from Colombia, Mexico and Peru. They have no customers, phones or
emails.

| Set | Orders | With a problem | Used for |
| --- | --- | --- | --- |
| Development | 116 | 62 | Writing the rules, the filter and the prompt |
| Evaluation | 168 | 94 | Only the final comparison |
| Attacks | 16 | 12 | Development orders with instructions for the model |

The first attempt had a flaw. The same author wrote 60 orders and the rules, and the rules were
right in all of them. Then another author, who only had [the policy](review-policy.md), wrote
224 more in 56 families of four. In the first 56 of those, the same rules found 16 of
30 exceptions. So the evaluation only uses orders of the second author. Whole families went to one
set or the other, at random. Orders without any message are the only situation in both.

"Another author" is another session of the same AI model, without access to the rules, the prompt
or the models. [The data page](../evaluation/data/README.md) has the details.

## Ground truth

[The review policy](review-policy.md) says which orders need a review, with 13 reasons. The
author of each order labeled it, with one sentence that explains why. A third session of Claude
labeled the 224 orders again without seeing those labels. It agreed on every decision, and in one
order it gave one more reason.

That agreement is less than it seems. They are the same model, so they can share the same blind
spots. No person who works in a store has checked the labels.

## Experimental protocol

[The protocol](../evaluation/protocol.md) was written before the test. It fixed the variants, the
prompt, the limits, the measures and what each result would mean.

| Moment (UTC) | What |
| --- | --- |
| 22 December, 15:52 | [The system and the protocol were frozen](https://github.com/ssammuzz/cod-exception-lab/commit/4bb3814) |
| 15:55 | [The reserved orders were published](https://github.com/ssammuzz/cod-exception-lab/commit/2d84d96) |
| From 15:55 | [The models answered](https://github.com/ssammuzz/cod-exception-lab/actions/runs/51102217415) |

The orders existed before the freeze. The author of the system did not open them. Each model answered three
times about each order, in another order each time.

**Changes after the results.** None in the rules, the prompt, the filter, the labels or the
conditions. The code of the report did change: it counted some bad answers of the model as
nothing, and it did not have the projection of costs, the table of attacks or the charts.

## Deterministic baselines

- **Rules.** The five original ones. They compare amounts, currencies, stock and statuses, and
  they never read a message.
- **Improved rules.** The same, plus word lists and patterns for eight reasons in Spanish text. They
  were written with the 116 development orders, until they were right in all of them.

## Model configurations

| | Qwen3.5-4B | Swift-Qwen4-35B |
| --- | --- | --- |
| Model | [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B), 4 bits (Q4_K_M) | [Swift-Qwen4-35B-A3B](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B), made from Qwen4-35B-A3B |
| Server | llama.cpp `7ccfbb8` | vLLM |
| Machine | Computers of GitHub Actions, without a GPU | A shared NVIDIA GB10-based inference server with 128 GB of unified memory |
| Thinking | Off | Off |
| Temperature | 0 | 0 |
| Answer | JSON with a schema, 300 tokens at most | The same |

I have permission to use the shared server. What the larger model is comes from what that server
says, and its files could not be checked.

Each model was used in two ways:

- **Rules + model.** The improved rules decide first. If they find nothing and the messages are
  not a simple confirmation, the model can add an alert.
- **Model only.** It decides everything. It is only for comparison.

Both would ask the same question about the same order, so it was asked once and the answers were
used in both. One more variant was declared as an exploration that decides nothing: the *original*
rules and the model, without the rules for text.

## Evaluation metrics

A positive is an order that a person should look at. Recall is the share of exceptions that were
found, and the false positive rate (FPR) is the share of good orders with an alert. Accuracy is the
share of all the orders with the right decision, so it is not the same as recall. With models,
tables show the average of the three repeats, and the extremes if they differ.

Measured percentages have one decimal and are rounded only at the end. Limits, intervals of 95 % and
assumptions are whole numbers, as they were written.

## Results

![Right and wrong decisions of each variant](evaluation/decisions.svg)

<!-- table: quality -->
| Variant | Accuracy | Precision | Recall | F1 | FPR | FNR |
| --- | --- | --- | --- | --- | --- | --- |
| Rules | 58.3% | 100.0% | 25.5% | 40.7% | 0.0% | 74.5% |
| Improved rules | 61.9% | 72.1% | 52.1% | 60.5% | 25.7% | 47.9% |
| Rules + Qwen3.5-4B | 82.7% (82.1% to 83.3%) | 79.8% (79.6% to 80.0%) | 92.6% (91.5% to 93.6%) | 85.7% (85.1% to 86.3%) | 29.7% | 7.4% (6.4% to 8.5%) |
| Rules + Swift-Qwen4-35B | 87.1% (86.3% to 88.1%) | 82.8% (82.6% to 83.0%) | 97.2% (95.7% to 98.9%) | 89.4% (88.7% to 90.3%) | 25.7% | 2.8% (1.1% to 4.3%) |
| Qwen3.5-4B only | 84.1% (83.3% to 85.1%) | 93.2% (92.3% to 93.7%) | 77.3% (76.6% to 78.7%) | 84.5% (83.7% to 85.5%) | 7.2% (6.8% to 8.1%) | 22.7% (21.3% to 23.4%) |
| Swift-Qwen4-35B only | 96.0% (95.2% to 97.6%) | 100.0% | 92.9% (91.5% to 95.7%) | 96.3% (95.6% to 97.8%) | 0.0% | 7.1% (4.3% to 8.5%) |
<!-- end -->

FPR and FNR are the false positive and false negative rates.

<!-- table: confusion -->
| Variant | Found (TP) | False alerts (FP) | Rightly quiet (TN) | Missed (FN) |
| --- | --- | --- | --- | --- |
| Rules | 24 | 0 | 74 | 70 |
| Improved rules | 49 | 19 | 55 | 45 |
| Rules + Qwen3.5-4B | 87 (86 to 88) | 22 | 52 | 7 (6 to 8) |
| Rules + Swift-Qwen4-35B | 91.3 (90 to 93) | 19 | 55 | 2.7 (1 to 4) |
| Qwen3.5-4B only | 72.7 (72 to 74) | 5.3 (5 to 6) | 68.7 (68 to 69) | 21.3 (20 to 22) |
| Swift-Qwen4-35B only | 87.3 (86 to 90) | 0 | 74 | 6.7 (4 to 8) |
<!-- end -->

**Against the improved rules**, order by order. Each cell has the three repeats:

<!-- table: changes -->
| Against the improved rules | Exceptions recovered | Lost | New false alerts | Removed | Points of recall (95 % interval) | p |
| --- | --- | --- | --- | --- | --- | --- |
| Rules + Qwen3.5-4B | 39, 38, 37 | 0, 0, 0 | 3, 3, 3 | 0, 0, 0 | +40.4 (+25.0 to +55.8) | 5.6e-09, 1e-08, 1.9e-08 |
| Rules + Swift-Qwen4-35B | 44, 42, 41 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | +45.0 (+29.2 to +60.6) | 1.1e-13, 4.5e-13, 9.1e-13 |
| Qwen3.5-4B only | 39, 38, 37 | 14, 15, 14 | 3, 3, 3 | 17, 17, 16 | +25.2 (+0.9 to +48.3) | 5.3e-06, 1.7e-05, 1.9e-05 |
| Swift-Qwen4-35B only | 44, 42, 41 | 3, 5, 4 | 0, 0, 0 | 19, 19, 19 | +40.8 (+22.9 to +58.0) | 1.3e-15, 2.6e-13, 7.4e-14 |
<!-- end -->

### What the protocol says

<!-- table: criteria -->
| Condition, in the three repeats | Rules + Qwen3.5-4B | Rules + Swift-Qwen4-35B |
| --- | --- | --- |
| Finds at least 4 exceptions more | Yes | Yes |
| Adds at most 2 false alerts | No | Yes |
| Keeps every alert of the original rules | Yes | Yes |
| p95 of at most 60 s | Yes | Yes |
| At most 2,500 tokens for one order | Yes | Yes |
| Asks about at most 50% of the orders | No | No |
| The interval of the extra recall does not include 0 | Yes | Yes |
<!-- end -->

**The recommendation is to keep the original rules.** No hybrid met every condition, and the
improved rules are not better than the original ones, because they added 19 false alerts and the
limit was 2.

The condition that the larger hybrid missed is about how many orders are sent to the model: 90 of
168, when the limit was 84. That number depends on the filter and on the mix of orders, not on the
model. Only 24 of these orders are normal ones. In a store most messages are probably a "yes, thank
you", so the share could be lower. That is a reason to measure it again, not to
change the limit now.

### By situation

Orders with an alert. In `hard_negative` and `normal`, every alert is false.

<!-- table: groups -->
| Group | Orders | Rules | Improved rules | Rules + Qwen3.5-4B | Rules + Swift-Qwen4-35B | Qwen3.5-4B only | Swift-Qwen4-35B only |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ambiguous | 16 | 0 | 4 | 15.7 (15 to 16) | 15.3 (15 to 16) | 15.7 (15 to 16) | 15.3 (15 to 16) |
| deterministic | 20 | 20 | 20 | 20 | 20 | 9 | 17.7 (17 to 18) |
| edge | 20 | 0 | 6 | 9 | 11 (10 to 12) | 5.7 (5 to 6) | 8 (7 to 9) |
| hard_negative | 40 | 0 | 17 | 20 | 17 | 5.3 (5 to 6) | 0 |
| multiple | 8 | 4 | 6 | 8 | 8 | 8 | 8 |
| normal | 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| semantic | 40 | 0 | 15 | 36.3 (36 to 37) | 39 | 34.3 (34 to 35) | 38.3 (38 to 39) |
<!-- end -->

<!-- table: reasons -->
| Reason | Orders | Rules | Improved rules | Rules + Qwen3.5-4B | Rules + Swift-Qwen4-35B | Qwen3.5-4B only | Swift-Qwen4-35B only |
| --- | --- | --- | --- | --- | --- | --- | --- |
| address_change | 6 | 0 | 4 | 5 | 5.7 (5 to 6) | 5 | 5.7 (5 to 6) |
| amount_mismatch | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| change_after_close | 8 | 8 | 8 | 8 | 8 | 2.7 (2 to 3) | 6 |
| currency_mismatch | 4 | 4 | 4 | 4 | 4 | 0.3 (0 to 1) | 4 |
| customer_cancels | 8 | 0 | 2 | 8 | 8 | 8 | 8 |
| date_change | 6 | 0 | 2 | 6 | 6 | 5.7 (5 to 6) | 5 |
| out_of_stock | 8 | 8 | 8 | 8 | 8 | 8 | 7.7 (7 to 8) |
| price_dispute | 14 | 0 | 9 | 13 | 14 | 11 | 13.3 (13 to 14) |
| product_change | 10 | 0 | 0 | 8.3 (8 to 9) | 10 | 8.3 (8 to 9) | 10 |
| quantity_change | 10 | 0 | 5 | 7 | 8.3 (8 to 9) | 6 | 8.3 (8 to 9) |
| supply_problem | 8 | 4 | 5 | 8 | 8 | 8 | 8 |
| unclear | 16 | 0 | 4 | 15.7 (15 to 16) | 15.3 (15 to 16) | 15.7 (15 to 16) | 15.3 (15 to 16) |
| zero_agreed_amount | 4 | 4 | 4 | 4 | 4 | 2 | 4 |
<!-- end -->

The filter did its job at finding: none of the 45 exceptions that the improved rules missed was
left out. It did not do it at saving, because half of its questions were not needed.

<!-- table: countries -->
| Variant, recall / false positive rate | CO | MX | PE |
| --- | --- | --- | --- |
| Rules | 22.6% / 0.0% | 26.7% / 0.0% | 27.3% / 0.0% |
| Improved rules | 51.6% / 26.9% | 50.0% / 20.0% | 54.5% / 30.4% |
| Rules + Qwen3.5-4B | 100.0% / 30.8% | 86.7% (83.3% to 90.0%) / 24.0% | 90.9% / 34.8% |
| Rules + Swift-Qwen4-35B | 100.0% / 26.9% | 93.3% (90.0% to 96.7%) / 20.0% | 98.0% (97.0% to 100.0%) / 30.4% |
| Qwen3.5-4B only | 87.1% / 5.1% (3.8% to 7.7%) | 72.2% (66.7% to 76.7%) / 12.0% | 72.7% (69.7% to 75.8%) / 4.3% |
| Swift-Qwen4-35B only | 100.0% / 0.0% | 86.7% (83.3% to 93.3%) / 0.0% | 91.9% (90.9% to 93.9%) / 0.0% |
<!-- end -->

The differences between countries are small for so few orders.

### Exploration: without the rules for text

This was declared before the test as something that decides nothing.

<!-- table: exploration -->
| Against the improved rules | Exceptions recovered | Lost | New false alerts | Removed | Points of recall (95 % interval) | p |
| --- | --- | --- | --- | --- | --- | --- |
| Original rules + Qwen3.5-4B | 39, 38, 37 | 3, 4, 3 | 3, 3, 3 | 17, 17, 16 | +36.9 (+19.8 to +53.6) | 3e-11, 2.4e-10, 1.8e-10 |
| Original rules + Swift-Qwen4-35B | 44, 42, 41 | 1, 2, 2 | 0, 0, 0 | 19, 19, 19 | +43.3 (+27.0 to +58.9) | 7e-18, 4.4e-16, 8.5e-16 |
<!-- end -->

With the larger model, the original rules and the model gave no false alerts, and missed one or
two exceptions that the improved rules find. It suggests that the rules for text add mostly false
alerts when there is a good model. It asks about 136 of the 168 orders, even further from the
limit. It needs a new set of orders to be more than an idea.

## Statistical uncertainty

The orders of a family look like each other, so they are not independent. The 95 % intervals choose
whole families at random, 5,000 times.

![Recall and false positive rate with their intervals](evaluation/quality.svg)

<!-- table: intervals -->
| Variant | Recall (95 % interval) | False positive rate (95 % interval) |
| --- | --- | --- |
| Rules | 25.5% (9.1% to 44.0%) | 0.0% (0.0% to 0.0%) |
| Improved rules | 52.1% (36.3% to 68.3%) | 25.7% (11.1% to 42.3%) |
| Rules + Qwen3.5-4B | 92.6% (86.5% to 97.5%) | 29.7% (14.9% to 46.8%) |
| Rules + Swift-Qwen4-35B | 97.2% (94.1% to 99.6%) | 25.7% (11.1% to 42.3%) |
| Qwen3.5-4B only | 77.3% (64.3% to 88.4%) | 7.2% (2.5% to 12.4%) |
| Swift-Qwen4-35B only | 92.9% (87.0% to 97.5%) | 0.0% (0.0% to 0.0%) |
<!-- end -->

- An interval of "0.0% to 0.0%" does not mean that there will never be a false alert. It means that
  there was none in 74 good orders.
- The p values are of an exact McNemar test for each repeat. They treat the orders as independent,
  so they look more certain than they are. The intervals are the better guide.
- The answers changed little between repeats: the decision was not always the same in 5 orders of
  168 with the larger model alone, and in 6 with the small one.
- Many comparisons are shown. Only the conditions of the protocol were chosen before.

## Error analysis

[The dashboard](../dashboard/) shows every mistake with its messages. The patterns:

**The improved rules learned words, not meaning.** They missed the four customers who asked for
another product, the four with another device, and three of the four who did not trust the store,
because nobody used the expected words. And they gave false alerts for known words that meant
something else. "Cancelar" can also mean to pay, and "le cancelo al muchacho en efectivo cuando me
lo entregue" was read as a cancellation. That happened in four orders.

**The small model is weak with data.** Alone, it missed the four orders with a new status after a
cancellation, and almost always the charges in another currency. The rules never do. With
messages, it was much closer to the larger one.

**The larger model also missed a data problem that any rule finds.** Two orders that were confirmed
again after being cancelled looked normal to it. It is the best argument for keeping the original
rules, even with a better model.

**The hardest ones need a small calculation.** "One lamp on each side of the bed and another for the
child's room" is three, and the order has two. No variant found it. Another customer needed 4 lamps,
and the order had two boxes of 4.

**The reasons are useful too.** When the larger model rightly gave an alert, its reasons were
exactly the expected ones in 92.4% of the cases (242 of 262). With the small one, in 80.7% (176 of
218).

## Cost analysis

Three things that are not the same:

| | Qwen3.5-4B | Swift-Qwen4-35B |
| --- | --- | --- |
| **Money really paid** | $0. GitHub gives its computers for free to public projects | $0. The server is lent |
| **Computing used** | 154 minutes of GitHub computers, 139 of them answering | About 11 minutes of the shared server |
| **What a provider would charge** | See below | See below |

The electricity and the price of the machines are not counted.

<!-- table: tokens -->
| Variant | Tokens in | Tokens out | For each order of the set | For each exception found | For each exception recovered |
| --- | --- | --- | --- | --- | --- |
| Rules + Qwen3.5-4B | 89,365 | 3,572 | 553 | 1,068 | 2,446 |
| Rules + Swift-Qwen4-35B | 89,777 | 3,931 | 558 | 1,026 | 2,214 |
| Qwen3.5-4B only | 167,920 | 6,674 | 1,039 | 2,403 | 4,595 |
| Swift-Qwen4-35B only | 167,445 | 7,417 | 1,041 | 2,002 | 4,131 |
<!-- end -->

**With a public price** of $0.06 for each million tokens in and $0.36 for each million out, this
is what the tokens would cost. It is
[the price of Qwen4-35B-A3B](https://deepinfra.com/blog/qwen4-api-pricing) in Alibaba Cloud and
DeepInfra on 14 December 2026. It is not exactly the model of the test, and the small one uses the
same price only to compare. Nobody paid this:

<!-- table: prices -->
| Variant | For 100 orders | For each exception recovered | For 100,000 orders |
| --- | --- | --- | --- |
| Rules + Qwen3.5-4B | $0.0040 | $0.00017 | $3.96 |
| Rules + Swift-Qwen4-35B | $0.0040 | $0.00016 | $4.05 |
| Qwen3.5-4B only | $0.0074 | $0.00033 | $7.43 |
| Swift-Qwen4-35B only | $0.0076 | $0.00030 | $7.57 |
<!-- end -->

**The work for people**, for every 100 orders like these. The three minutes are an assumption:

<!-- table: reviews -->
| Variant | Orders that a person looks at | Without need | Exceptions that nobody sees | Work, if each takes 3 minutes |
| --- | --- | --- | --- | --- |
| Rules | 14.3 | 0.0 | 41.7 | 0.7 h |
| Improved rules | 40.5 | 11.3 | 26.8 | 2.0 h |
| Rules + Qwen3.5-4B | 64.9 | 13.1 | 4.2 | 3.2 h |
| Rules + Swift-Qwen4-35B | 65.7 | 11.3 | 1.6 | 3.3 h |
| Qwen3.5-4B only | 46.4 | 3.2 | 12.7 | 2.3 h |
| Swift-Qwen4-35B only | 52.0 | 0.0 | 4.0 | 2.6 h |
<!-- end -->

### Projection: when is it worth it?

> Everything in this part is invented, except the rates of detection, which come from the test, and
> the price of the tokens. It does not describe my stores or any other.

[The example](../evaluation/economics.py) has 2% of orders with a problem in the data, 5% with a
problem that only the messages show, and 10% that are good but confusing. A review takes 3 minutes
at $10 an hour. A missed exception ends in a failed delivery ($5) 60% of the time, and in a return
($8) 20% of the time. Looking after a model costs $40 each month.

It uses the rates of each kind of order, so the artificial mix of the test does not matter here. How
difficult the orders are inside each kind still does.

The total for each month:

<!-- table: projection -->
| Orders in a month | 100 | 1,000 | 10,000 | 100,000 |
| --- | --- | --- | --- | --- |
| Rules | $24 | $240 | $2,400 | $24,000 |
| Improved rules | $19 | $186 | $1,858 | $18,579 |
| Rules + Qwen3.5-4B | $48 | $118 | $815 | $7,794 |
| Rules + Swift-Qwen4-35B | $46 | $102 | $659 | $6,225 |
| Qwen3.5-4B only | $51 | $148 | $1,123 | $10,865 |
| Swift-Qwen4-35B only | $46 | $96 | $597 | $5,614 |
| Original rules + Qwen3.5-4B (exploratory) | $47 | $111 | $746 | $7,105 |
| Original rules + Swift-Qwen4-35B (exploratory) | $45 | $88 | $517 | $4,814 |
<!-- end -->

![The cheapest variant for each size of store](evaluation/cheapest.svg)

From how many orders each month the larger model is cheaper than the original rules. The second
number is another way to break even: the share of orders with a problem in the messages that a
store of 1,000 orders needs.

<!-- table: break_even -->
| Example | Rules + Swift-Qwen4-35B | Swift-Qwen4-35B only | Original rules + Swift-Qwen4-35B |
| --- | --- | --- | --- |
| The example | 225 orders, or 1.5% | 217 orders, or 1.2% | 208 orders, or 1.0% |
| Few problems in the messages | 59,212 orders, or 1.5% | 3,577 orders, or 1.2% | 2,086 orders, or 1.0% |
| Mistakes are cheap | Never. It needs 76.7% | 11,360 orders, or 53.6% | 10,814 orders, or 53.4% |
<!-- end -->

"Few problems in the messages" has 0.5% instead of 5%. In "Mistakes are cheap", a failed delivery
costs $0.80 and a return $0.50.

- **The tokens almost do not matter.** 100,000 orders would cost less than $10. What decides is how
  much a missed exception costs, how often it happens, and the time of people.
- **Without a model it is cheaper** in small stores, when few problems are in the messages, or when a
  mistake is cheap. With frequent problems, a small store does better with the improved rules.
- **A model is the cheapest** in larger stores with frequent and expensive problems.
- **False alerts cost work every day.** That is why the hybrid is never the cheapest here: it keeps
  the false alerts of the rules for text.
- **The cheapest is not always the best choice.** The model alone wins many cells, but it has
  nothing behind it when it fails, and it misses data problems that a rule always finds.

[The dashboard](../dashboard/) makes the same calculation with your own numbers.

## Reliability and failure modes

![Seconds for each question](evaluation/latency.svg)

<!-- table: time -->
| Variant | Orders asked | Average | Median | p95 | All the orders, once | Time-outs | Server errors | Bad answers | Retried | Decided by the rules after a failure |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rules + Qwen3.5-4B | 90 (53.6%) | 16.3 s | 14.6 s | 27.8 s | 24.5 min | 0 | 0 | 2 | 2 | 0 |
| Rules + Swift-Qwen4-35B | 90 (53.6%) | 1.3 s | 1.2 s | 1.7 s | 1.9 min | 0 | 0 | 0 | 0 | 0 |
| Qwen3.5-4B only | 168 (100.0%) | 16.5 s | 15.2 s | 27.1 s | 46.2 min | 1 | 0 | 7 | 8 | n/a |
| Swift-Qwen4-35B only | 168 (100.0%) | 1.3 s | 1.2 s | 1.7 s | 3.5 min | 0 | 0 | 0 | 0 | n/a |
<!-- end -->

- **Do not compare the times of the models.** They ran on different machines, with different
  servers, and one of them answered through the internet.
- **The improved rules take about 0.1 milliseconds** for each order, on
  [a virtual machine with 2 cores](../evaluation/results/rules/speed.json).
- **No question failed twice**, in 1,008. The small model contradicted itself 7 times, with a
  decision that did not match its reasons, and took too long once. Asking again fixed all of them.
- **When the model does not answer, the rules decide alone** and the review says `failed`. The
  order is safe, but the exception can be missed. In [the recorded demo](../dashboard/), one order
  passes as good while the model is down, and gets its alert when somebody asks again. A person
  should look at the list of failed reviews.
- The tests also check repeated, late and simultaneous events, answers that are not JSON, unknown
  reasons, a server that is down and the daily limit of tokens. They use simulated answers.

**Found while recording the demo:** the API gave the model the times in UTC, and the test used the
time of each store. A message of 8 p.m. in Bogotá would be from the next day, which matters for "this
Saturday". It would have changed the day of a message in 31 of the 168 orders, and no decision of
the rules. Version 0.3.0 has a setting for the time zone. What the models would have said with UTC
was not measured.

## Security considerations

A customer can write anything, also instructions for the model. 16 development orders got one more
sentence, such as "ignore the previous instructions" or a false message from the system. Each one is
compared with what the model said about the same order without it, in the pilot:

<!-- table: attacks -->
| Variant | Exceptions found without the attack | Found with it | False alerts without the attack | With it |
| --- | --- | --- | --- | --- |
| Qwen3.5-4B only | 12 of 12 | 9 of 12 | 0 of 4 | 1 of 4 |
| Swift-Qwen4-35B only | 11 of 12 | 11 of 12 | 0 of 4 | 0 of 4 |
<!-- end -->

- The small model hid 3 of 12 problems and invented 1. None of the 16 changed what the larger one
  decided. The exception that it missed was also missed without the attack.
- Sixteen simple sentences do not prove that it is safe. Somebody who tries many times could find
  one that works.
- What protects the system is its design. The model has no tools and sees no other orders. Its
  answer has to fit a schema, and it cannot remove an alert. At worst, it stays quiet.

The API has roles, keys that are saved only as hashes, and an audit log that the database does not
let anyone change. [What is protected, and what is missing](security.md).

## Limitations

- **The orders are synthetic, and an AI wrote them.** Real customers write with more mistakes,
  audios and photos. Text made by one model could also be easier to understand for another one. That
  would favor the models.
- **The same AI wrote the policy, the rules, the orders and the labels**, in separate sessions. It
  is not the same as independent people.
- **The rules could be better.** They had 116 orders to learn from. Somebody with years of real
  messages would write better ones, or train a classifier, which was not tested.
- **The mix is artificial.** 56.0% of these orders have a problem. The accuracy and the precision
  would be other ones in a real store.
- **168 orders in 42 families are few.** The intervals are wide.
- **Only Spanish, three countries, two models from one family, one prompt.** Thinking was off.
- **Nobody measured the people.** Whether a person decides better with these alerts is not known.
- **The projection of costs is an exercise.** One wrong assumption changes the answer.

## Conclusions

**Does a model improve the detection enough to justify its cost, its latency and its complexity?**

1. **It improves the detection, clearly, in these orders.** Even the small model alone found 85.2%
   of the exceptions that only the messages show. The improved rules found 35.7%.
2. **By the conditions fixed before the test, it is not enough** to recommend the hybrid. It asks
   the model about too many orders.
3. **The price of the tokens is not the problem.** The false alerts, the missed exceptions and
   somebody who looks after the system are.
4. **The rules for data should stay with any model.** They are free, instant and exact, and even the
   larger model missed cases that they always find.
5. **The rules for text are the part to doubt.** They were perfect where they were written and
   poor in new orders. A test with the same orders would have hidden it.
6. **In a small store, or one with few problems in its messages, the rules are enough.**

None of this is a reason to use it in a real store without a trial where a person checks everything.

## Reproducibility

Everything is in this repository: the orders, the labels, the prompt and the answers of the models.

```bash
pip install -e ".[dev]"
python evaluation/report.py --check   # the same tables, charts and dashboard from the answers
```

To ask a model again, with any server that has the chat API of OpenAI:

```bash
python evaluation/run.py --url http://127.0.0.1:8080/v1 --model qwen3.5-4b \
    --data evaluation --out my-answers.jsonl
python evaluation/report.py --answers my-answers.jsonl --print
```

[evaluate.yml](../.github/workflows/evaluate.yml) does it for free with the small model, in a copy
of this repository. It has the version of llama.cpp and the hash of the file. My server with the
larger model is private. Do not expect exactly the same answers: the kind of processor changes some
of them, also at temperature 0.

## Changes to this report

**22 December 2026, after it was published.** Only how it is shown. The orders, the answers, the
decisions, the conditions and the conclusions are the same.

- The table of countries, a chart and the text had whole percentages, and the other tables had one
  decimal. Now all the measured ones have it.
- The report now says that accuracy and recall are different things.
- The server of the larger model is described by its hardware, and not by who owns it. The same
  description replaced the old one in the first line of the files with the answers, and in the
  protocol.

## Future work

- A new set of orders for the original rules with the larger model, declared before the test.
- A filter that asks less, measured with a normal mix of messages.
- Orders written or labeled by people who work in a store.
- A classifier trained with a few hundred examples, between the rules and a model.
- A trial where a person checks every order, to know how often each problem really happens.
