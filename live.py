"""Consume bounded synthetic tabletop actions over local stdin; never execute actions."""
import argparse
import json
import re
import sys

from tabletop import ROLES, RISK, TARGETS, transition

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
ACTIONS = {"open","triage","escalate","approve","contain","close"}
MAX_LINE = 4096


def emit(kind, **v):
    print(json.dumps({"type":kind,**v},sort_keys=True),flush=True)


def unique_object(pairs):
    value={}
    for key,item in pairs:
        if key in value:
            raise ValueError("duplicate JSON property")
        value[key]=item
    return value


class LiveQueue:
    def __init__(self,max_events,max_cases):
        self.max_events=max_events
        self.max_cases=max_cases
        self.seq=0
        self.minute=0
        self.states={}
        self.events=set()

    def status(self):
        outcome={}
        for case,state in sorted(self.states.items()):
            age=(self.minute if state.triaged is None else state.triaged)-state.opened
            budget=TARGETS[state.severity]
            outcome[case]={"state":state.status,"severity":state.severity,
                           "triage_age":age,"triage_budget":budget,
                           "sla":("late" if age>budget else "met") if state.triaged is not None
                           else ("pending_overdue" if age>budget else "pending"),
                           "needs_escalation":state.severity in RISK and state.escalated is None}
        return outcome

    def accept(self,event):
        if not isinstance(event,dict):
            raise ValueError("expected a JSON object")
        action=event.get("action")
        if not isinstance(action,str) or action not in ACTIONS | {"tick"}:
            raise ValueError("unknown action")
        keys={"seq","id","role","action","minute"}
        if action!="tick":
            keys.add("case")
        if action=="open":
            keys.add("severity")
        if keys!=set(event):
            raise ValueError("unexpected or missing fields")
        if not isinstance(event["id"],str) or not IDENT.fullmatch(event["id"]):
            raise ValueError("invalid event ID")
        if "case" in event and (not isinstance(event["case"],str) or not IDENT.fullmatch(event["case"])):
            raise ValueError("invalid case ID")
        if not isinstance(event["role"],str) or event["role"] not in ROLES:
            raise ValueError("unknown role")
        if action=="open" and (not isinstance(event["severity"],str) or event["severity"] not in TARGETS):
            raise ValueError("unknown severity")
        if type(event["seq"]) is not int or event["seq"]!=self.seq+1 or event["id"] in self.events:
            raise ValueError("nonconsecutive sequence or duplicate event ID")
        if type(event["minute"]) is not int or not self.minute<=event["minute"]<=1_000_000_000:
            raise ValueError("nonmonotonic or out-of-range exercise minute")
        if len(self.events)>=self.max_events:
            raise ValueError("session event limit reached")
        case=event.get("case")
        error=None
        if action=="tick":
            if event["role"]!="observer":
                error="only the observer can advance the clock without a case action"
        elif case not in self.states and action=="open" and len(self.states)>=self.max_cases:
            error="session case limit reached"
        else:
            try:
                self.states[case]=transition(self.states.get(case),event)
            except ValueError as exc:
                error=str(exc)
        self.events.add(event["id"])
        self.seq=event["seq"]
        self.minute=event["minute"]
        return {"seq":self.seq,"at":self.minute,"case":case,
                "decision":"denied" if error else "accepted","reason":error,"queue":self.status()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--max-events",type=int,default=10000)
    p.add_argument("--max-cases",type=int,default=500)
    a=p.parse_args()
    if not 1<=a.max_events<=100000 or not 1<=a.max_cases<=1000:
        p.error("event/case limit out of range")
    live=LiveQueue(a.max_events,a.max_cases)
    denied=invalid=0
    emit("ready",expected_seq=1,mode="operator_owned_synthetic_exercise")
    source=sys.stdin.buffer
    line_no=0
    while True:
        data=source.readline(MAX_LINE+1)
        if not data:
            break
        line_no+=1
        if len(data)>MAX_LINE:
            while data and not data.endswith(b"\n"):
                data=source.readline(MAX_LINE+1)
            invalid+=1
            emit("invalid",line=line_no,expected_seq=live.seq+1,reason="line exceeds size limit")
            continue
        if not data.endswith(b"\n"):
            invalid+=1
            emit("invalid",line=line_no,expected_seq=live.seq+1,reason="incomplete final record at EOF")
            break
        try:
            event=json.loads(data,object_pairs_hook=unique_object)
            status=live.accept(event)
        except (TypeError,ValueError,RecursionError) as exc:
            invalid+=1
            # JSON decoder details contain source fragments for some failures; report only our allowlisted checks.
            reason="malformed JSON event" if isinstance(exc,(json.JSONDecodeError,UnicodeError,TypeError,RecursionError)) else str(exc)
            if reason.startswith("Exceeds the limit") or len(reason)>100:
                reason="malformed JSON event"
            emit("invalid",line=line_no,expected_seq=live.seq+1,reason=reason)
            continue
        denied+=status["decision"]=="denied"
        emit("update",**status)
    emit("closed",accepted_count=live.seq-denied,denied_count=denied,invalid_count=invalid,final_queue=live.status())
    return 2 if invalid else 1 if denied else 0


if __name__=="__main__":
    raise SystemExit(main())
