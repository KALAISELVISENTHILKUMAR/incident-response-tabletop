# Incident Response Tabletop

Offline deterministic rehearsal of synthetic incident queue decisions, separation
of roles, escalation, SLA exposure, and state transitions. Python 3.11+ only.

```sh
python tabletop.py healthy.jsonl --at 7
python tabletop.py healthy.jsonl --at 25 --gate
python tabletop.py blocked.jsonl --at 40 --gate
python -m unittest -v
```

At minute 7 the first case is escalated, and at minute 25 it is closed. In the
blocked fixture, the attempt to contain a high case before approval is rejected
without changing state; the second critical case misses its triage SLA. The
blocked gate exits 1. Malformed or nonmonotonic journals exit 2.

## Model

The input is an immutable fixture; replay never writes to it. Strictly increasing
event sequence defines chronology when timestamps are equal. Each event either
returns a frozen successor state or is recorded as rejected. Analysts triage
and escalate, commanders approve, leads and commanders contain and close.
Critical/high containment requires escalation followed by commander approval.
Open cases have an elapsed SLA age, and triaged cases freeze that age; exact
deadlines count as on time. The risk gate flags unresolved high/critical
escalation, late triage, or rejected events. It does not require an otherwise
healthy case to be closed.

Roles are fixture labels, not authentication. “Contain” changes only a local
exercise status: it does not execute commands, target systems or interact with
other data. There is no network, threat-generation simulator, or live response.
AI-assisted portfolio starter with synthetic examples and local tests.

## Operator-owned live monitor

Start the local foreground process, paste one JSON event per line, and watch
for a JSON status update after each complete line. EOF (Ctrl+D on typical
POSIX terminals) ends the run. For a reproducible shell demo:

```sh
python -u live.py < healthy.jsonl
python -u live.py < blocked.jsonl
```

Example interactive inputs (the existing batch format works unchanged; the
live variant also accepts an observer clock tick):

```json
{"seq":1,"id":"local-1","case":"DEMO","role":"analyst","action":"open","minute":0,"severity":"high"}
{"seq":2,"id":"local-2","role":"observer","action":"tick","minute":31}
{"seq":3,"id":"local-3","case":"DEMO","role":"analyst","action":"triage","minute":32}
```

Each update shows case status, escalation need and SLA age. Event fields are
allowlisted; use opaque fictional case IDs, not names or free text. The
monitor emits no raw record. State and duplicate event IDs are kept only in
memory; line size, case count, and accepted sequence history are bounded. Structurally
invalid events are not sequenced; send a corrected line with the reported
sequence. Policy-denied events are sequenced so the exercise timeline is
auditable, but do not change any case state. This includes unauthorized
approvals. End status is 0 if clean, 1 if an action was denied, or 2 if
any malformed input was seen. On process exit, replay an operator-owned
input stream if you need to rebuild state; there is no persistence or IPC
beyond stdin/stdout.

“Live” here means reacting to real arrival of local exercise records, not live
incident response. Roles are unauthenticated synthetic labels. Commands never
send messages, contain systems, or interact with any external service.
