"""Immutable transaction-time graph snapshots, durable runs and atomic approval/outbox.
SQLite for local mode; PostgreSQL selected by DATABASE_URL for shared deployments.
"""
import json, os, sqlite3, hashlib, uuid
from contextlib import contextmanager
from datetime import timezone
from .models import now, Snapshot

class NotFound(Exception): pass
class Conflict(Exception): pass
class Forbidden(Exception): pass

def canonical(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def digest(v): return hashlib.sha256(canonical(v).encode()).hexdigest()

SCHEMA = [
 'CREATE TABLE IF NOT EXISTS snapshots (tenant TEXT NOT NULL, revision TEXT NOT NULL, created TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(tenant,revision))',
 'CREATE INDEX IF NOT EXISTS snapshots_time ON snapshots(tenant,created)',
 'CREATE TABLE IF NOT EXISTS runs (tenant TEXT NOT NULL, id TEXT NOT NULL, actor TEXT NOT NULL, revision TEXT NOT NULL, status TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(tenant,id))',
 'CREATE TABLE IF NOT EXISTS requests (tenant TEXT NOT NULL, actor TEXT NOT NULL, key TEXT NOT NULL, hash TEXT NOT NULL, run_id TEXT NOT NULL, PRIMARY KEY(tenant,actor,key))',
 'CREATE TABLE IF NOT EXISTS audit (tenant TEXT NOT NULL, id TEXT NOT NULL, run_id TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, created TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(tenant,id))',
 'CREATE TABLE IF NOT EXISTS outbox (tenant TEXT NOT NULL, run_id TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(tenant,run_id))',
]
class Store:
    def __init__(self, url=None):
        self.url = url or os.getenv('DATABASE_URL','sqlite:///./graphsim.db')
        self.pg = self.url.startswith(('postgresql://','postgres://'))
        if not self.pg and not self.url.startswith('sqlite:///'): raise ValueError('unsupported DATABASE_URL')
        with self.tx() as c:
            for s in SCHEMA: self.sql(c,s)
    @contextmanager
    def tx(self, write=True):
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            c = psycopg.connect(self.url,row_factory=dict_row,connect_timeout=5)
        else:
            c = sqlite3.connect(self.url.removeprefix('sqlite:///'),timeout=10)
            c.row_factory = sqlite3.Row
            c.execute('PRAGMA journal_mode=WAL')
            if write: c.execute('BEGIN IMMEDIATE')
        try:
            yield c
            c.commit()
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    def sql(self,c,q,args=()): return c.execute(q.replace('?', '%s') if self.pg else q,args)
    def lock_tenant(self,c,t):
        if self.pg: self.sql(c,"SELECT pg_advisory_xact_lock(hashtextextended(?,0))",(t,))
    def add_snapshot(self,tenant,snapshot:Snapshot,actor):
        body = snapshot.model_dump(mode='json'); rev = str(uuid.uuid4())
        with self.tx() as c:
            self.lock_tenant(c,tenant); created=now()
            self.sql(c,'INSERT INTO snapshots VALUES (?,?,?,?)',(tenant,rev,created,canonical(body)))
            self.audit(c,tenant,rev,actor,'snapshot_created',{'hash':digest(body)})
        return {'revision':rev,'created':created,'hash':digest(body)}
    def snapshot(self,tenant,as_of=None,revision=None):
        with self.tx(False) as c:
            q='SELECT * FROM snapshots WHERE tenant=?'; args=[tenant]
            if revision: q+=' AND revision=?'; args.append(revision)
            if as_of: q+=' AND created<=?'; args.append(as_of.astimezone(timezone.utc).isoformat())
            row=self.sql(c,q+' ORDER BY created DESC, revision DESC LIMIT 1',args).fetchone()
        if not row: raise NotFound('No graph snapshot for requested time')
        return row['revision'],Snapshot.model_validate_json(row['body'])
    def audit(self,c,t,r,a,action,body):
        self.sql(c,'INSERT INTO audit VALUES (?,?,?,?,?,?,?)',(t,str(uuid.uuid4()),r,a,action,now(),canonical(body)))
    def existing(self,t,a,key,h):
        with self.tx(False) as c:
            row=self.sql(c,'SELECT * FROM requests WHERE tenant=? AND actor=? AND key=?',(t,a,key)).fetchone()
        if not row: return None
        if row['hash']!=h: raise Conflict('Idempotency key reused with different scenario')
        return self.get(t,row['run_id'])
    def save_run(self,t,a,key,h,rev,body):
        rid=str(uuid.uuid4()); status='pending_review' if body['evaluation']['passed'] and body['policy']['allowed'] else 'blocked'
        with self.tx() as c:
            # Unique reservation serializes concurrent duplicate submissions in either database.
            n=self.sql(c,'INSERT INTO requests VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING',(t,a,key,h,rid)).rowcount
            if n:
                self.sql(c,'INSERT INTO runs VALUES (?,?,?,?,?,?,?)',(t,rid,a,rev,status,canonical(body),now()))
                self.audit(c,t,rid,a,'simulated',{'status':status,'result_hash':digest(body)})
            else:
                row=self.sql(c,'SELECT * FROM requests WHERE tenant=? AND actor=? AND key=?',(t,a,key)).fetchone()
                if row['hash']!=h: raise Conflict('Idempotency key reused with different scenario')
                rid=row['run_id']
        return self.get(t,rid)
    def get(self,t,r):
        with self.tx(False) as c:
            row=self.sql(c,'SELECT * FROM runs WHERE tenant=? AND id=?',(t,r)).fetchone()
            if not row: raise NotFound('Run not found')
            return {**dict(row),'body':json.loads(row['body'])}
    def list(self,t):
        with self.tx(False) as c:
            return [dict(x) for x in self.sql(c,'SELECT id,actor,revision,status,created FROM runs WHERE tenant=? ORDER BY created DESC LIMIT 100',(t,)).fetchall()]
    def review(self,t,r,a,approve,reason):
        with self.tx() as c:
            self.lock_tenant(c,t)
            row=self.sql(c,'SELECT * FROM runs WHERE tenant=? AND id=?'+(' FOR UPDATE' if self.pg else ''),(t,r)).fetchone()
            if not row: raise NotFound('Run not found')
            if row['actor']==a: raise Forbidden('Independent reviewer required')
            if row['status']!='pending_review': raise Conflict('Run not pending review')
            # Stale simulations cannot be approved against a newer graph.
            latest=self.sql(c,'SELECT revision FROM snapshots WHERE tenant=? ORDER BY created DESC,revision DESC LIMIT 1',(t,)).fetchone()
            if approve and latest['revision']!=row['revision']: raise Conflict('Graph changed; rerun scenario')
            status='approved' if approve else 'rejected'
            self.sql(c,'UPDATE runs SET status=? WHERE tenant=? AND id=?',(status,t,r))
            self.audit(c,t,r,a,status,{'reason':reason})
        return self.get(t,r)
    def dispatch(self,t,r,a):
        with self.tx() as c:
            self.lock_tenant(c,t)
            row=self.sql(c,'SELECT * FROM runs WHERE tenant=? AND id=?'+(' FOR UPDATE' if self.pg else ''),(t,r)).fetchone()
            if not row: raise NotFound('Run not found')
            if row['status']=='queued': return {'run_id':r,'status':'queued','external_execution':False}
            if row['status']!='approved': raise Conflict('Approved run required')
            latest=self.sql(c,'SELECT revision FROM snapshots WHERE tenant=? ORDER BY created DESC,revision DESC LIMIT 1',(t,)).fetchone()
            if latest['revision']!=row['revision']: raise Conflict('Graph changed; rerun scenario')
            payload={'run_id':r,'revision':row['revision'],'scenario':json.loads(row['body'])['scenario'],'mode':'manual_execution_required'}
            self.sql(c,'INSERT INTO outbox VALUES (?,?,?,?)',(t,r,canonical(payload),now()))
            self.sql(c,'UPDATE runs SET status=? WHERE tenant=? AND id=?',('queued',t,r))
            self.audit(c,t,r,a,'queued',payload)
        return {'run_id':r,'status':'queued','external_execution':False}
    def audit_log(self,t,r):
        self.get(t,r)
        with self.tx(False) as c:
            return [{**dict(x),'body':json.loads(x['body'])} for x in self.sql(c,'SELECT * FROM audit WHERE tenant=? AND run_id=? ORDER BY created,id',(t,r)).fetchall()]
