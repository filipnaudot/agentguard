from pprint import pprint

from agentguard import load_spec, synthesize_guardrails
from agentguard.runtime import TraceMonitor

spec = load_spec("examples/expense_approval.yaml")
guardrails = synthesize_guardrails(spec)

pprint(guardrails.to_dict(), sort_dicts=False)


monitor = TraceMonitor(spec, guardrails)
result = monitor.process({"action": "submit_request",
                          "agent": "requester",
                          "facts": {"request_complete": True}})
pprint(result, sort_dicts=False)



result = monitor.process({"action": "approve_finance",
                          "agent": "finance",
                          "facts": {}})
pprint(result, sort_dicts=False)
