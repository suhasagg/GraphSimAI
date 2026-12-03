"""Optional immutable graph projection for Cypher exploration; SQL is authoritative.
No user-authored Cypher is executed. Reprojection is idempotent.
"""
import os
from .retrieval import embedding
class Neo4jProjection:
    def __init__(self):
        from neo4j import GraphDatabase
        self.driver=GraphDatabase.driver(os.environ['NEO4J_URI'],auth=(os.environ['NEO4J_USER'],os.environ['NEO4J_PASSWORD']))
        self.database=os.getenv('NEO4J_DATABASE','neo4j')
    def close(self): self.driver.close()
    def project(self,tenant,revision,snapshot):
        entities=[{**e.model_dump(),'embedding':embedding(f'{e.id} {e.name} {e.kind} {e.description}')} for e in snapshot.entities]
        relations=[r.model_dump() for r in snapshot.relations]
        with self.driver.session(database=self.database) as s:
            s.run('CREATE CONSTRAINT graphsim_entity IF NOT EXISTS FOR (n:GraphSimEntity) REQUIRE (n.tenant,n.revision,n.id) IS UNIQUE').consume()
            def work(tx):
                tx.run('UNWIND $rows AS row MERGE (n:GraphSimEntity {tenant:$tenant,revision:$rev,id:row.id}) SET n += row',rows=entities,tenant=tenant,rev=revision).consume()
                tx.run('UNWIND $rows AS row MATCH (a:GraphSimEntity {tenant:$tenant,revision:$rev,id:row.source}), (b:GraphSimEntity {tenant:$tenant,revision:$rev,id:row.target}) MERGE (a)-[r:GRAPH_SIM_REL {kind:row.kind}]->(b) SET r.propagation=row.propagation,r.evidence=row.evidence',rows=relations,tenant=tenant,rev=revision).consume()
            s.execute_write(work)
        return {'projected_entities':len(entities),'projected_relations':len(relations),'revision':revision}
