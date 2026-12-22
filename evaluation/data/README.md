# Orders

All of them are invented. There are no real customers, phones or emails, and the addresses are
made up.

| Folder | Orders | Need a review | Used for |
| --- | --- | --- | --- |
| `development` | 116 | 62 | Writing the rules, the filter and the prompt |
| `evaluation` | 168 | 94 | The final comparison |
| `attacks` | 16 | 12 | Development orders with instructions for the model |

`orders.jsonl` has what a rule or a model can see. `labels.jsonl` has the answer, why, the group, the
family and who wrote it.

| Group | What it has |
| --- | --- |
| `normal` | Nothing strange |
| `hard_negative` | No problem, but words or turns that make you doubt |
| `edge` | Just on one side or the other of the policy |
| `deterministic` | A problem that only needs numbers and statuses |
| `semantic` | A problem that needs the messages |
| `multiple` | Two or more problems |
| `ambiguous` | Not enough information to ship |

## Who wrote them

Claude, an AI model, in three separate roles that did not share what they knew:

1. **The author of the system** wrote the rules, the prompt and the first 60 development orders.
2. **A blind author** wrote 224 orders in 56 families. It only had
   [the policy](../../docs/review-policy.md), the format and the list of situations that were
   already taken. A program chose at random which families went to each set, and nobody read the
   reserved ones until the system was frozen.
3. **A blind reviewer** labeled those 224 orders without seeing the labels. It agreed on the
   decision in all of them. In one, it gave one more reason.

Both sets have normal orders without any message. It is the only situation in the two of them.

They are the same model, so they can share the same blind spots. Nobody who works in a store has
checked these labels.
