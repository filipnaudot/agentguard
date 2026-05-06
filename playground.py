from dataclasses import asdict
from pprint import pprint

from agentguard import load_spec, synthesize_guardrails
from agentguard.monitors import is_action_admissible

spec = load_spec("examples/expense_approval.yaml")
guardrails = synthesize_guardrails(spec)

pprint(asdict(guardrails), sort_dicts=False)

current_state = "awaiting_finance"
current_facts = {
    "request_complete": True,
    "manager_approved": False,
    "finance_approved": False,
    "reimbursed": False,
}
proposed_action = "approve_finance"
proposed_controller = "finance"
action_guardrail = guardrails.actions[proposed_action]


allowed = is_action_admissible(action_guardrail, proposed_controller, current_state, current_facts)
print("allowed:", allowed)
