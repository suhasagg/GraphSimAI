"""Tenant-local hybrid lexical/hash-vector retrieval and dependency expansion.
Hash embeddings are deterministic lexical features, not semantic embeddings.
"""
import hashlib, math, re
from collections import Counter, deque
from .models import Snapshot

def tokens(text): return re.findall(r'[a-z0-9]+',text.lower())
def embedding(text, dims=256):
    vec=[0.0]*dims
    for token,n in Counter(tokens(text)).items():
        h=int.from_bytes(hashlib.blake2b(token.encode(),digest_size=8).digest(),'big')
        vec[h%dims]+=(1 if h&(1<<63) else -1)*(1+math.log(n))
    norm=math.sqrt(sum(x*x for x in vec)) or 1
    return [x/norm for x in vec]
def retrieve(snapshot:Snapshot,question,targets,hops=3,top_k=5):
    ids={e.id:e for e in snapshot.entities}; q=embedding(question); qt=set(tokens(question))
    if set(targets)-ids.keys(): raise ValueError("Unknown scenario target")
    ranked=[]
    for e in snapshot.entities:
        text=f'{e.id} {e.name} {e.kind} {e.description}'
        overlap=len(qt & set(tokens(text)))/max(1,len(qt))
        cosine=sum(a*b for a,b in zip(q,embedding(text)))
        ranked.append((.6*overlap+.4*cosine,e.id))
    ranked.sort(key=lambda x:(-x[0],x[1]))
    seeds=sorted(set(targets)|{i for s,i in ranked[:top_k] if s>0})
    adj={i:[] for i in ids}
    for r in snapshot.relations:
        adj[r.source].append(r.target); adj[r.target].append(r.source)
    distance={i:0 for i in seeds}; todo=deque(seeds)
    while todo:
        i=todo.popleft()
        if distance[i]>=hops: continue
        for n in sorted(adj[i]):
            if n not in distance: distance[n]=distance[i]+1; todo.append(n)
    edges=[r.model_dump() for r in snapshot.relations if r.source in distance and r.target in distance]
    return {'seeds':seeds,'entities':[{'id':i,'name':ids[i].name,'kind':ids[i].kind,'source':ids[i].source,'distance':distance[i]} for i in sorted(distance,key=lambda i:(distance[i],i))], 'relations':edges,'method':'lexical_hash_vector+bounded_graph_traversal'}
