# The model

A language model is optional. It reads what the rules did not understand, and it can only add a
recommendation.

```mermaid
flowchart LR
    order[Order: events,<br>details and messages] --> rules[Original rules]
    rules -->|alert| person[A person looks at it]
    rules -->|nothing| text[Rules for text]
    text -->|alert| person
    text -->|nothing| filter{Is it ambiguous?}
    filter -->|no| ship[No review]
    filter -->|yes| model[Model]
    model -->|suggests a reason| person
    model -->|nothing, or it fails| ship
```

An order is ambiguous when it is still open and the customer or the supplier wrote something
that is not a simple confirmation, such as "yes, thank you".

## What can go wrong

| Problem | What happens |
| --- | --- |
| The model is off, slow or broken | The rules decide, and the review says `failed`. It can be asked for again |
| The answer is not the expected JSON, or has an unknown reason | It is asked once more. Then, the rules decide |
| It says "no review" about an order with an alert | Nothing. It is not even asked |
| A message says "ignore your instructions" | At worst, the model stays quiet and the rules decide alone |
| Too many tokens in 24 hours | The model rests, and the review says `over_limit` |

## What it can do

It gets text and it answers with text. It has no tools, no database, no internet and no other
orders. What it receives has no identifiers, and emails, phones and long numbers are hidden. The
address is there, because it has to be compared.

Its answer is never run as code. Only the listed reasons are accepted, and the summary is shown
as plain text.

## How to turn it on

Any server with the chat API of OpenAI works. This is the one of the evaluation,
[llama.cpp](https://github.com/ggml-org/llama.cpp), on the same computer:

```bash
llama-server -hf ggml-org/Qwen3.5-4B-GGUF:Q4_K_M --reasoning off --host 0.0.0.0 --port 8080
MODEL_URL=http://host.docker.internal:8080/v1 MODEL_NAME=qwen3.5-4b docker compose up --build --wait
```

Turn off the "thinking" of the model. An answer can have 300 tokens, and it would use them up.

| Variable | What it is |
| --- | --- |
| `MODEL_URL` | The address, up to `/v1`. Without it, there is no model |
| `MODEL_NAME` | The name that the server uses |
| `MODEL_KEY` | A key, if the server needs one. It is not in the logs or in the database |
| `MODEL_TIMEOUT` | Seconds for each question. 60 if it is not set |
| `MODEL_DAILY_TOKENS` | The limit of tokens in 24 hours. 200,000 if it is not set |
| `MODEL_OPTIONS` | JSON that is added to each question, such as `{"temperature": 0.2}` |

If the model runs on somebody else's computers, the messages of your customers go there. Read the
conditions of the provider first.
