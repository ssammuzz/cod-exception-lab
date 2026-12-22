# Security

## Who can do what

Each key has one role, and no role includes another one.

| Role | It can | It cannot |
| --- | --- | --- |
| `store` | Send events, details and messages | Read anything |
| `reviewer` | Read an order, ask for a review and decide | Send or change orders |
| `auditor` | Read who did what | See any order |

`API_KEYS` has the SHA-256 of each key, not the key. The keys are long and random, so they do not
need a slow hash. To make one:

```bash
python -m cod_exception_lab.access warehouse reviewer
```

A test fails if somebody adds a path without saying which role can use it.

## What is protected

| Risk | What is done |
| --- | --- |
| A key leaks from the settings | Only its hash is there |
| Somebody changes what happened | The database refuses to change events, messages, decisions and the audit log |
| Private text ends up in the logs | Logs and audit have the path and the order, never messages, addresses or keys |
| A customer writes instructions for the model | It can only add a review. [More about the model](assistant.md) |
| The key of the model goes to another server | It is not sent if the server redirects |
| An error shows a password or an address | Errors say what failed without the details |
| Values that break the code | Every field has a type, a length and a range |

## What is missing

This is a project for learning, not a product:

- There is no limit of requests for each user. A proxy in front should have one, and a limit for
  the size of the body.
- The connection is not encrypted. It only listens on `localhost`.
- Keys do not expire. To remove one, change `API_KEYS` and restart.
- Someone with the password of the database can remove the triggers.
