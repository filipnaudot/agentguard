from dataclasses import asdict
from pprint import pprint

from agentguard import load_spec, synthesize_guardrails
from agentguard.monitors import is_action_admissible

spec = load_spec("examples/expense_approval.yaml")
guardrails = synthesize_guardrails(spec)

pprint(asdict(guardrails), sort_dicts=False)


### Example state and data
current_state = "awaiting_finance"
current_facts = {
    "request_complete": True,
    "manager_approved": False,
    "finance_approved": False,
    "reimbursed": False,
}
action = "approve_finance"
agent = "finance"
###

allowed = is_action_admissible(agent, action, spec, guardrails, current_state, current_facts)
print("allowed:", allowed)
