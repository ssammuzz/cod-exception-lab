# Pilot

Only with development orders, to fix mistakes and choose the prompt before the evaluation.

## What was found

1. **Rules written by the author of the orders look perfect.** The first improved rules were
   right in the 60 orders of the same author. In the 56 of another author they found 16 of the
   30 exceptions and gave 4 false alerts. That is why the evaluation only uses orders that
   somebody else wrote. The rules were then improved with all 116.
2. **The improved rules are right in all the development orders.** That number means nothing,
   because they were written to do it.
3. **The small model is bad with numbers.** Most of its mistakes were amounts that do not match,
   which the original rules always find. With the messages it did much better.
4. **One reason was not clear in the first prompt.** The larger model said that a customer who had
   not decided needed no review, because the status was "confirmed". The second prompt explains
   the reason `unclear` with the same words as the policy.

## The prompt

| Prompt | Orders | Mistakes of Qwen3.5-4B | Mistakes of Swift-Qwen4-35B | Tokens in |
| --- | --- | --- | --- | --- |
| [1](prompts/1-policy.txt): the policy | The first 60 | 8 | 2 | about 900 |
| [2](prompts/2-policy-clearer.txt): with `unclear` explained | 116 | 17 | 1 | about 960 |
| [3](prompts/3-policy-and-examples.txt): and six examples | 116 | 15 | 1 | about 1,310 |

The second one was kept. Two fewer mistakes are too few to mean anything. The third one also
made one more mistake in the orders with messages, which are the only ones that the hybrid asks
about, and it reads a third more.

The answers are in [answers/](answers). They have one run for each prompt.
