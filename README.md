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
