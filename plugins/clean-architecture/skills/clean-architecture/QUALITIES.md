# Qualities

Answer the parts the change touches. Each answer is a design decision or a stated limit, never "it should be fine".

## Load and scale

- How much now, and in a year: calls, rows, bytes, concurrent users. Say the number, or say it is a guess. Design for about ten times it, no further.
- What breaks first at that load, and what you would change then.
- Two copies running at once: what state is in memory, what runs twice, what needs a lock or a unique constraint.
- Anything that grows without end (table, queue, file, cache, log) has a limit or a retention.

## Efficiency

- Count the round trips on the main path: no query or call inside a loop over data; batch, join or paginate.
- Queries that filter or sort a growing table have their index.
- Slow work leaves the request path (a queue, a job).
- A cache only with a measured need, and with its invalidation written down.
- Every paid call (model, API): how many per operation, and what caps it.

## Failure

- Every network call has a timeout. Say what the caller does when it expires.
- A retry only on an idempotent operation, with backoff and a last stop (dead letter, error surfaced).
- A message can arrive twice or out of order: say why that is harmless.
- A half-done operation: how it is resumed or undone.
- A dependency down: what still works.
- What log line or metric tells someone it is broken.

## Data and contracts

- One source of truth for each fact; constraints enforced by the database.
- A changed contract (API, event, schema, configuration): list its readers. Order the rollout so old and new overlap when they deploy separately, and remove the old one in the same piece of work.
- A migration: how it runs on the existing data, and how to go back.

## Security

- Who may call it, checked where. Input validated where it enters.
- Secrets from the environment, never in code, logs or messages. Least privilege for each new credential.
- Personal data: what is kept, for how long, and who can read it.
