"""Bounded-context single-agent loop. No application-specific journey."""
import json
from contracts import Finding
from dataclasses import dataclass, field

@dataclass
class State:
    goal: str = ""
    memory: str = ""
    recent: list = field(default_factory=list)
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    def context(self, observation):
        return json.dumps({"goal":self.goal,"memory":self.memory,"recent":self.recent[-4:],"observation":observation},ensure_ascii=False)
    def update(self, decision, result):
        self.goal = decision.get("goal",self.goal)[:500]
        self.memory = decision.get("memory",self.memory)[:2000]
        self.recent = (self.recent + [str(result)[:500]])[-4:]

def validate(d):
    if not isinstance(d,dict) or d.get("action") not in {"navigate","finish","observe","interact"}:
        raise ValueError("Invalid action")
    for key in ("goal","memory","url","report","ref","operation","value"):
        if key in d and not isinstance(d[key],str):
            raise ValueError("Invalid field")
    return d

async def run_loop(decide, observe, act, events, max_calls=40, token_budget=100000):
    state=State()
    for _ in range(max_calls):
        if state.input_tokens+state.output_tokens >= token_budget:
            return {"termination":"token_budget","goal":state.goal,"usage":vars(state)}
        obs=await observe()
        d, usage=await decide(state.context(obs))
        state.calls+=1
        state.input_tokens+=usage[0]
        state.output_tokens+=usage[1]
        d=validate(d)
        events.append(dict(action="decision", goal=d.get("goal",state.goal)[:500],
                           input_tokens=usage[0],output_tokens=usage[1]))
        if d["action"]=="finish":
            state.update(d,"finished")
            return {"termination":"finished","goal":state.goal,"report":d.get("report",""),"findings":[Finding.model_validate(f).model_dump() for f in d.get("findings",[])],"usage":vars(state),"classification":"unconfirmed"}
        result=await act(d)
        state.update(d,result)
    return {"termination":"call_budget","goal":state.goal,"usage":vars(state)}
