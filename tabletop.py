"""Offline synthetic incident-response tabletop with deterministic event replay."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys

TARGETS = {"critical": 15, "high": 30, "medium": 60, "low": 120}
ROLES = {"analyst", "lead", "commander", "observer"}
RISK = {"critical", "high"}


@dataclass(frozen=True)
class State:
    opened: int
    severity: str
    status: str = "new"
    triaged: int | None = None
    escalated: int | None = None
    approved: int | None = None
    contained: int | None = None
    closed: int | None = None


def transition(state, event):
    from dataclasses import replace
    role, action, minute = (event[k] for k in ("role","action","minute"))
    if role not in ROLES:
        raise ValueError("unknown exercise role")
    if action == "open" and state is None and role in {"analyst","lead"}:
        return State(minute, event["severity"])
    if state is None:
        raise ValueError("case has not opened")
    if action == "triage" and state.status == "new" and role in {"analyst","lead"}:
        return replace(state,status="triaged",triaged=minute)
    if action == "escalate" and state.status == "triaged" and role in {"analyst","lead"}:
        return replace(state,status="escalated",escalated=minute)
    if action == "approve" and state.status == "escalated" and role == "commander":
        return replace(state,status="approved",approved=minute)
    if action == "contain" and role in {"lead","commander"}:
        if state.severity in RISK and state.status != "approved":
            raise ValueError("high-risk containment needs commander approval following escalation")
        if state.status in {"triaged","escalated","approved"}:
            return replace(state,status="contained",contained=minute)
    if action == "close" and state.status == "contained" and role in {"lead","commander"}:
        return replace(state,status="closed",closed=minute)
    raise ValueError("role or case state does not permit this action")


def parse(path):
    events, ids, latest = [], set(), -1
    for expected,line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
        row = json.loads(line)
        keys = {"seq","id","case","role","action","minute"}
        if row.get("action") == "open":
            keys.add("severity")
        if set(row) != keys or type(row["seq"]) is not int or row["seq"] != expected:
            raise ValueError(f"line {expected}: invalid fields or sequence")
        if any(not isinstance(row[k],str) or not row[k].strip() for k in ("id","case","role","action")):
            raise ValueError(f"line {expected}: fields must be nonempty strings")
        if row["id"] in ids:
            raise ValueError(f"line {expected}: duplicate event ID")
        if type(row["minute"]) is not int or row["minute"] < 0 or row["minute"] < latest:
            raise ValueError(f"line {expected}: timestamps must be nondecreasing minutes")
        if row["action"] == "open" and row["severity"] not in TARGETS:
            raise ValueError(f"line {expected}: unsupported severity")
        latest = row["minute"]
        ids.add(row["id"])
        events.append(row)
    return tuple(events)


def replay(events, as_of):
    states, accepted, rejected = {}, [], []
    for event in events:
        if event["minute"] > as_of:
            break
        case = event["case"]
        try:
            states[case] = transition(states.get(case), event)
            accepted.append(event["id"])
        except ValueError as exc:
            rejected.append({"event":event["id"],"case":case,"reason":str(exc)})
    summary = []
    for case,state in sorted(states.items()):
        age = (as_of if state.triaged is None else state.triaged)-state.opened
        due = TARGETS[state.severity]
        sla = ("breached_pending" if age > due else "pending") if state.triaged is None else ("late" if age > due else "met")
        summary.append({"case":case,"severity":state.severity,"state":state.status,
                        "sla":sla,"triage_age_minutes":age,"triage_budget_minutes":due,
                        "escalation_needed":state.severity in RISK and state.escalated is None})
    return {"as_of":as_of,"queue":summary, "accepted":accepted,"rejected":rejected,
            "risk_gate":not rejected and all(x["sla"] not in {"late","breached_pending"}
                                             and not x["escalation_needed"] for x in summary)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("events",type=Path)
    p.add_argument("--at",type=int,required=True)
    p.add_argument("--gate",action="store_true",help="exit 1 on policy rejection, missed SLA or pending high-severity escalation")
    a=p.parse_args()
    if a.at < 0:
        p.error("--at must be nonnegative")
    try:
        report=replay(parse(a.events),a.at)
        print(json.dumps(report,indent=2,sort_keys=True))
        return 1 if a.gate and not report["risk_gate"] else 0
    except (OSError,AttributeError,TypeError,KeyError,ValueError) as exc:
        print(f"Exercise error: {exc}",file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
