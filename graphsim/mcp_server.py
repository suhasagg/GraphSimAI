"""Read-only MCP tools via stdio; service credentials come from trusted host env."""
import os,httpx
from mcp.server.fastmcp import FastMCP
mcp=FastMCP('GraphSim AI')
def get(path):
    with httpx.Client(timeout=15,follow_redirects=False) as c:
        response=c.get(os.environ.get('GRAPHSIM_API_URL','http://127.0.0.1:8000')+path,headers={'X-API-Key':os.environ['GRAPHSIM_MCP_KEY']}); response.raise_for_status(); return response.json()
@mcp.tool()
def graph_inventory()->dict:
    """Read authorized tenant's latest graph snapshot."""
    return get('/v1/graphs/latest')
@mcp.tool()
def scenario_runs()->list:
    """List recent simulations, not external executions."""
    return get('/v1/runs')
@mcp.tool()
def scenario_result(run_id:str)->dict:
    """Retrieve evidence and computed impact of a prior simulation."""
    import uuid
    return get('/v1/runs/'+str(uuid.UUID(run_id)))
if __name__=='__main__': mcp.run(transport='stdio')
