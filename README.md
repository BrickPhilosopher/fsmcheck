# fsmcheck

Model a workflow (sends, retries, queue claims, locks, approval gates) as a small state machine, and fsmcheck explores every state it can reach.
For each broken rule it prints the shortest sequence of events that breaks it, plus a Mermaid diagram. Python standard library only.

Inspired by the formal-verification skill in [cursor/plugins](https://github.com/cursor/plugins) and by TLA+/TLC.

## 30-second quickstart

```bash
git clone https://github.com/BrickPhilosopher/fsmcheck.git && cd fsmcheck
python3 -m fsmcheck check examples/email_retry.py     # no install needed
pip install .                                         # optional: gives you the `fsmcheck` command
fsmcheck check examples/email_retry.py --mermaid charts.md
```

A model is a plain Python file. This is the whole email-retry model (trimmed to the essentials; the full file is `examples/email_retry.py`):

```python
from fsmcheck import Action, Model, Rule, update

def send(s):                                   # yield one (label, next_state) per possible outcome
    if s["phase"] == "idle":
        yield "delivered, reply lost", update(s, phase="timed_out", delivered=s["delivered"] + 1)
        yield "delivered, reply received", update(s, phase="done", delivered=s["delivered"] + 1)

def retry(s):
    if s["phase"] == "timed_out":
        yield "delivered, reply received", update(s, phase="done", delivered=s["delivered"] + 1)

MODELS = {"broken": Model(
    title="email sender with retry",
    init={"phase": "idle", "delivered": 0},
    actions=[Action("send", send), Action("retry", retry)],
    rules=[Rule("at_most_once", "the recipient gets the email at most once", lambda s: s["delivered"] <= 1)],
)}
```

## Real output

`fsmcheck check examples/email_retry.py` checks both variants in the file. This is the broken one:

```text
== broken: email sender with retry (no key) ==
explored 20 states, 22 transitions
  FAIL  at_most_once_delivery      the recipient receives the email at most once
        shortest counterexample (2 steps):
          start  attempts=0 delivered=0 key_seen=False phase=idle
          1. send - delivered, reply lost (timeout)
               attempts: 0 -> 1, delivered: 0 -> 1, phase: idle -> timed_out
          2. retry - delivered, reply received
               attempts: 1 -> 2, delivered: 1 -> 2, phase: timed_out -> done
  PASS  ack_means_delivered        the sender only reports success if the email was delivered
  PASS  no_deadlock                every state with no way forward is an intended end state
result: FAIL (1 of 3 checks)
```

The retry after a lost reply delivers a second copy. The fixed variant gives every attempt the same idempotency key, and the provider drops repeats of a key it has seen:

```text
== fixed: email sender with retry (idempotency key) ==
explored 12 states, 17 transitions
  PASS  at_most_once_delivery      the recipient receives the email at most once
  PASS  ack_means_delivered        the sender only reports success if the email was delivered
  PASS  no_deadlock                every state with no way forward is an intended end state
result: PASS
```

The chart for the broken variant (`--mermaid` writes it to a file, and it is also printed unless you pass `--no-chart`). Red states are where a rule first breaks, blue outlines mark the shortest counterexample:

```mermaid
stateDiagram-v2
    direction LR
    state "idle, try 0, delivered 0" as s0
    state "done, try 1, delivered 1" as s1
    state "timed_out, try 1, delivered 1" as s2
    state "timed_out, try 1, delivered 0" as s3
    state "done, try 2, delivered 2" as s4
    state "timed_out, try 2, delivered 2" as s5
    state "timed_out, try 2, delivered 1" as s6
    state "done, try 2, delivered 1" as s7
    state "timed_out, try 2, delivered 0" as s8
    state "done, try 3, delivered 3" as s9
    state "timed_out, try 3, delivered 3" as s10
    state "timed_out, try 3, delivered 2" as s11
    state "done, try 3, delivered 2" as s12
    state "timed_out, try 3, delivered 1" as s13
    state "done, try 3, delivered 1" as s14
    state "timed_out, try 3, delivered 0" as s15
    state "gave_up, try 3, delivered 3" as s16
    state "gave_up, try 3, delivered 2" as s17
    state "gave_up, try 3, delivered 1" as s18
    state "gave_up, try 3, delivered 0" as s19
    [*] --> s0
    s0 --> s1: send - delivered, reply received
    s0 --> s2: send - delivered, reply lost timeout
    s0 --> s3: send - rejected before delivery timeout
    s2 --> s4: retry - delivered, reply received
    s2 --> s5: retry - delivered, reply lost timeout
    s2 --> s6: retry - rejected before delivery timeout
    s3 --> s6: retry - delivered, reply lost timeout
    s3 --> s7: retry - delivered, reply received
    s3 --> s8: retry - rejected before delivery timeout
    s5 --> s9: retry - delivered, reply received
    s5 --> s10: retry - delivered, reply lost timeout
    s5 --> s11: retry - rejected before delivery timeout
    s6 --> s11: retry - delivered, reply lost timeout
    s6 --> s12: retry - delivered, reply received
    s6 --> s13: retry - rejected before delivery timeout
    s8 --> s13: retry - delivered, reply lost timeout
    s8 --> s14: retry - delivered, reply received
    s8 --> s15: retry - rejected before delivery timeout
    s10 --> s16: give_up - attempts exhausted
    s11 --> s17: give_up - attempts exhausted
    s13 --> s18: give_up - attempts exhausted
    s15 --> s19: give_up - attempts exhausted
    classDef bad fill:#ffe5e5,stroke:#d32f2f,stroke-width:3px,color:#7f1d1d
    classDef trail stroke:#1976d2,stroke-width:3px
    class s4,s5,s11,s12 bad
    class s0,s2 trail
```

Exit codes: `0` every check passed, `1` a check failed, `2` usage or model error, or exploration stopped at `--max-states` (an incomplete search never reports a clean pass).

## Examples

Each file holds a `broken` and a `fixed` variant of the same model.

| File | The bug | The fix | Shortest bad path |
|---|---|---|---|
| `examples/email_retry.py` | a retry after a lost reply sends the email twice | the same idempotency key on every attempt | 2 steps |
| `examples/job_queue.py` | a claim times out and the job is never put back, so it is lost | the timeout requeues, and dead-letters after too many tries | 2 steps |
| `examples/approval_gate.py` | an edit after approval leaves the old approvals standing, so unreviewed text is sent | an edit clears both approvals | 4 steps |

## How it works

1. **States** are plain dicts of hashable values (`{"phase": "idle", "delivered": 0}`).
2. **Actions** are functions from a state to the possible next states. Returning several outcomes models nondeterminism: a call that succeeds, fails, or succeeds and loses the reply. Returning none means the action is not enabled.
3. fsmcheck runs a **breadth-first search** from the initial state(s), visiting every distinct state once. Because it is breadth-first, the first state found to break a rule is reached by a shortest path of actions, and each state remembers how it was first reached, so the path can be read back as the counterexample.
4. **Rules are predicates**: `Rule(name, text, holds)` must be true in every reachable state. A **goal** says that from every state where it applies, some path still reaches a target, which catches states from which success has become impossible. If you give a `final` predicate, any state with no way forward that is not final is reported as a deadlock.
5. The report lists PASS or FAIL per check, and the Mermaid chart is drawn from the same explored graph.

Scope: the search is exhaustive over the model you wrote, so keep counters bounded (a retry limit of 3, not 3 million). If the search reaches `--max-states` it says so and does not claim a pass.

## When to use it

Use it when a flow has retries, timeouts, locks, acknowledgements or hand-offs between processes and you want to know whether a bad ordering exists, before or after you write the code. Model the one rule you care about ("never twice", "never lost", "never without approval"), write the real failure modes as extra outcomes, and read the shortest counterexample.

It is not a replacement for TLA+/TLC or other full model checkers: there is no temporal logic beyond the reachability goals above, no symmetry reduction and no parallel search. A model is only as faithful as you make it, so a pass means "no bad path in this model".

## Tests

```bash
pip install pytest && python3 -m pytest
```

The tests assert that every broken model fails with its expected shortest trace length and every fixed model passes.
