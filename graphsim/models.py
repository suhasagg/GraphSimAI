from datetime import datetime, timezone
from typing import Literal, Annotated
from pydantic import BaseModel, Field, ConfigDict, model_validator

ID = Annotated[str, Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$')]
Ratio = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Money = Annotated[float, Field(ge=0, le=1e12, allow_inf_nan=False)]
class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
class Entity(Strict):
    id: ID
    name: str = Field(min_length=1, max_length=200)
    kind: Literal['service','database','queue','workflow','team','supplier','region','product']
    description: str = Field(default='', max_length=2000)
    monthly_cost: Money = 0
    revenue_per_hour: Money = 0
    criticality: Ratio = 0.5
    source: str = Field(min_length=1, max_length=500)
class Relation(Strict):
    source: ID
    target: ID
    kind: Literal['DEPENDS_ON','SUPPLIED_BY','HOSTED_IN','OWNED_BY','USES']
    propagation: Ratio = 0.8
    evidence: str = Field(min_length=1,max_length=500)
class Snapshot(Strict):
    entities: list[Entity] = Field(min_length=1,max_length=2000)
    relations: list[Relation] = Field(max_length=10000)
    @model_validator(mode='after')
    def integrity(self):
        ids = {e.id for e in self.entities}
        if len(ids) != len(self.entities): raise ValueError('duplicate entity id')
        seen = set()
        for r in self.relations:
            key = (r.source,r.target,r.kind)
            if r.source not in ids or r.target not in ids or r.source == r.target: raise ValueError('invalid relation endpoints')
            if key in seen: raise ValueError('duplicate relation')
            seen.add(key)
        return self
class Change(Strict):
    entity_id: ID
    operation: Literal['outage','degrade','migrate','cost_change']
    disruption: Ratio = 0
    monthly_cost_delta: float = Field(default=0,ge=-1e12,le=1e12)
    @model_validator(mode='after')
    def consistent(self):
        if self.operation == 'outage' and self.disruption != 1: raise ValueError('outage requires disruption=1')
        if self.operation == 'cost_change' and self.disruption != 0: raise ValueError('cost_change cannot disrupt')
        if self.operation == 'degrade' and not 0 < self.disruption < 1: raise ValueError('degrade requires 0 < disruption < 1')
        if self.operation in ('outage','degrade') and self.monthly_cost_delta != 0: raise ValueError('outage/degrade cannot change monthly cost')
        return self
class Scenario(Strict):
    question: str = Field(min_length=3,max_length=2000)
    changes: list[Change] = Field(min_length=1,max_length=30)
    hours: float = Field(default=2,gt=0,le=720)
    as_of: datetime | None = None
    @model_validator(mode='after')
    def validate_scenario(self):
        if len({x.entity_id for x in self.changes}) != len(self.changes): raise ValueError('one change per entity')
        if self.as_of is not None and self.as_of.utcoffset() is None: raise ValueError('as_of must include timezone')
        return self
class Decision(Strict):
    approve: bool
    reason: str = Field(min_length=3,max_length=1000)
class Principal(Strict):
    tenant: ID
    actor: ID
    role: Literal['analyst','reviewer','admin']

def now(): return datetime.now(timezone.utc).isoformat()
