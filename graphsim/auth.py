import json, os, secrets
from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from .models import Principal
HEADER=APIKeyHeader(name='X-API-Key',auto_error=False)
def load_keys():
    raw=json.loads(os.getenv('GRAPHSIM_API_KEYS','{}'))
    if not raw: raise RuntimeError('Set GRAPHSIM_API_KEYS (JSON mapping of secret to principal)')
    if any(len(k)<16 for k in raw): raise RuntimeError('API keys must be at least 16 characters')
    return [(k,Principal.model_validate(v)) for k,v in raw.items()]
def auth_dependency(keys):
    def auth(key:str|None=Security(HEADER)):
        if key is not None:
            for secret,principal in keys:
                if secrets.compare_digest(key.encode(),secret.encode()): return principal
        raise HTTPException(401,'Invalid API key')
    return auth

def require(p,*roles):
    if p.role not in roles: raise HTTPException(403,'Insufficient privileges')
