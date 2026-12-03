"""Print a sample result without any service or API key."""
import json
from graphsim.demo import snapshot
from graphsim.models import Scenario
from graphsim.workflow import Workflow
if __name__=='__main__':
    q=Scenario.model_validate({'question':'What if Kafka degrades by 50% for two hours?','changes':[{'entity_id':'kafka','operation':'degrade','disruption':.5}],'hours':2})
    print(json.dumps(Workflow('local').run(snapshot(),q),indent=2))
