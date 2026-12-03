"""Native LangGraph supervisor, specialist subgraphs, fan-out/join, bounded retry.
Local engine is explicitly selected for offline tests, not an imitation of LangGraph.
"""
from typing import TypedDict, Any
from .models import Snapshot, Scenario
from .retrieval import retrieve
from .simulation import simulate,finance,risk,evaluate
from .policy import check
import os

class State(TypedDict,total=False):
    snapshot: dict
    scenario: dict
    retrieval: dict
    simulation: dict
    financial: dict
    risk: dict
    evaluation: dict
    policy: dict
    recommendation: str
    advisory: dict
    attempts: int
    plan: list[str]

def parse(s): return Snapshot.model_validate(s['snapshot']),Scenario.model_validate(s['scenario'])
def supervisor(s): return {'plan':['retrieve evidence','simulate dependencies','evaluate financial and operational impact','validate and apply policy'], 'attempts':s.get('attempts',0)+1}
def graph_agent(s):
    snap,sc=parse(s); return {'retrieval':retrieve(snap,sc.question,[c.entity_id for c in sc.changes])}
def simulation_agent(s):
    snap,sc=parse(s); return {'simulation':simulate(snap,sc)}
def financial_agent(s):
    snap,sc=parse(s); return {'financial':finance(snap,sc,s['simulation'])}
def risk_agent(s): return {'risk':risk(s['simulation'])}
def evaluator(s):
    snap,sc=parse(s); return {'evaluation':evaluate(snap,sc,s['simulation'],s['financial'])}
def route(s): return 'retry' if not s['evaluation']['passed'] and s['attempts']<2 else 'finish'
def policy_agent(s): return {'policy':check(s)}
def synthesizer(s):
    f=s['financial']; r=s['risk']; p=s['policy'];
    msg=f"{r['affected_entities']} affected entities; {r['level']} risk; estimated revenue loss ${f['estimated_revenue_loss']:,.2f}; monthly cost change ${f['monthly_cost_delta']:,.2f}. "
    msg+=('Independent review required before queuing a manual change plan.' if p['allowed'] else 'Blocked: '+'; '.join(p['reasons']))
    from .llm import advisory
    return {'recommendation':msg,'advisory':advisory(s)}

def build_graph():
    from langgraph.graph import StateGraph, START, END
    # Each specialist is a real compiled subgraph with a narrow output contract.
    def specialist(name,fn):
        # Parent and child share keys. Restrict child output to its own channel
        # to avoid concurrent writes to snapshot/scenario during fan-out.
        from typing import TypedDict
        out=TypedDict(name+'Output',{name:dict})
        g=StateGraph(State,output_schema=out)
        g.add_node('work',fn); g.add_edge(START,'work'); g.add_edge('work',END)
        return g.compile()
    g=StateGraph(State)
    g.add_node('supervisor',supervisor)
    for key,fn in [('retrieval',graph_agent),('simulation',simulation_agent),('financial',financial_agent),('risk',risk_agent),('evaluation',evaluator),('policy',policy_agent)]:
        g.add_node(key+'_agent',specialist(key,fn))
    g.add_node('synthesizer',synthesizer)
    g.add_edge(START,'supervisor'); g.add_edge('supervisor','retrieval_agent'); g.add_edge('retrieval_agent','simulation_agent')
    g.add_edge('simulation_agent','financial_agent'); g.add_edge('simulation_agent','risk_agent')
    g.add_edge(['financial_agent','risk_agent'],'evaluation_agent')
    g.add_conditional_edges('evaluation_agent',route,{'retry':'supervisor','finish':'policy_agent'})
    g.add_edge('policy_agent','synthesizer'); g.add_edge('synthesizer',END)
    return g.compile()

class Workflow:
    def __init__(self,mode=None):
        self.mode=mode or os.getenv('WORKFLOW_ENGINE','langgraph')
        if self.mode not in ('langgraph','local'): raise ValueError('Invalid workflow engine')
        self.graph=build_graph() if self.mode=='langgraph' else None
    def run(self,snapshot,scenario):
        s={'snapshot':snapshot.model_dump(mode='json'),'scenario':scenario.model_dump(mode='json')}
        if self.graph is not None: s=self.graph.invoke(s,config={'recursion_limit':30})
        else:
            while True:
                for fn in (supervisor,graph_agent,simulation_agent,financial_agent,risk_agent,evaluator): s.update(fn(s))
                if route(s)=='finish': break
            for fn in (policy_agent,synthesizer): s.update(fn(s))
        s.pop('snapshot'); s['engine']=self.mode
        return s
