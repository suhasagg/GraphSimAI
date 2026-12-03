"""Deterministic counterfactual max-product dependency propagation.
Not calibrated causal inference; assumptions and model limits are returned.
"""
import heapq, math
from .models import Snapshot, Scenario
PROPAGATING={'DEPENDS_ON','USES','SUPPLIED_BY','HOSTED_IN'}

def simulate(snapshot:Snapshot,scenario:Scenario):
    entities={e.id:e for e in snapshot.entities}
    reverse={i:[] for i in entities}
    for r in snapshot.relations:
        if r.kind in PROPAGATING: reverse[r.target].append((r.source,r.propagation,r.evidence))
    for lst in reverse.values(): lst.sort()
    impact={i:0.0 for i in entities}; paths={}; evidence={}; heap=[]
    for c in sorted(scenario.changes,key=lambda x:x.entity_id):
        if c.entity_id not in entities: raise ValueError(f'Unknown entity: {c.entity_id}')
        if entities[c.entity_id].monthly_cost+c.monthly_cost_delta<0: raise ValueError('Monthly cost cannot be negative')
        if c.disruption>0:
            impact[c.entity_id]=c.disruption; paths[c.entity_id]=[c.entity_id]; evidence[c.entity_id]=[]
            heapq.heappush(heap,(-c.disruption,c.entity_id))
    while heap:
        neg,i=heapq.heappop(heap); val=-neg
        if val<impact[i]: continue
        for dep,w,src in reverse[i]:
            candidate=val*w
            if candidate>impact[dep]+1e-12:
                impact[dep]=candidate; paths[dep]=paths[i]+[dep]; evidence[dep]=evidence[i]+[src]
                heapq.heappush(heap,(-candidate,dep))
    items=[]
    for i,v in sorted(impact.items(),key=lambda kv:(-kv[1],kv[0])):
        if v<=0: continue
        e=entities[i]
        items.append(dict(entity_id=i,name=e.name,kind=e.kind,disruption=round(v,8),criticality=e.criticality,estimated_revenue_loss=round(v*e.revenue_per_hour*scenario.hours,2),path=paths[i],evidence=[entities[x].source for x in paths[i]]+evidence[i]))
    return {'impacts':items,'hours':scenario.hours,'model':'max-product-v1','assumptions':['Dependency strength is a user-supplied fraction, not a probability.','Alternative paths use the strongest impact, not additive probabilities.','Revenue loss is linear; revenue streams must be non-overlapping.','Cost deltas are supplied by the analyst, not inferred.','No recovery dynamics or empirical calibration.'], 'total_entities':len(entities)}

def finance(snapshot,scenario,simulation):
    baseline=math.fsum(e.monthly_cost for e in snapshot.entities)
    delta=math.fsum(c.monthly_cost_delta for c in scenario.changes)
    return {'currency':'USD','baseline_monthly_cost':round(baseline,2),'monthly_cost_delta':round(delta,2),'projected_monthly_cost':round(baseline+delta,2),'annual_cost_delta':round(delta*12,2),'estimated_revenue_loss':round(math.fsum(x['estimated_revenue_loss'] for x in simulation['impacts']),2)}

def risk(simulation):
    items=simulation['impacts']; score=max((i['disruption']*i['criticality'] for i in items),default=0)
    return {'score':round(score,4),'level':'critical' if score>=.85 else 'high' if score>=.6 else 'medium' if score>=.3 else 'low','affected_entities':len(items),'critical_entities':[i['entity_id'] for i in items if i['criticality']>=.9 and i['disruption']>=.5]}

def evaluate(snapshot,scenario,simulation,financial):
    by_id={e.id:e for e in snapshot.entities}; valid_edges={(r.target,r.source,r.evidence) for r in snapshot.relations if r.kind in PROPAGATING}
    errors=[]
    for item in simulation['impacts']:
        path=item['path']; ev=item['evidence']; i=item['entity_id']
        if not path or path[-1]!=i or path[0] not in {c.entity_id for c in scenario.changes} or any(x not in by_id for x in path): errors.append('invalid path'); continue
        if len(ev)!=2*len(path)-1 or any((a,b,s) not in valid_edges for a,b,s in zip(path,path[1:],ev[len(path):])): errors.append('invalid evidence')
        if not 0<=item['disruption']<=1: errors.append('disruption outside bounds')
    if abs(sum(i['estimated_revenue_loss'] for i in simulation['impacts'])-financial['estimated_revenue_loss'])>.02: errors.append('financial mismatch')
    expected=simulate(snapshot,scenario)
    if expected!=simulation: errors.append('non-reproducible simulation')
    if finance(snapshot,scenario,expected)!=financial: errors.append('non-reproducible finance')
    return {'passed':not errors,'errors':errors,'checks':['path provenance','impact bounds','financial reconciliation','deterministic replay']}
