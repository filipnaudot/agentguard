from dataclasses import asdict
from pprint import pprint

from agentguard import load_spec, synthesize_guardrails
from agentguard.runtime import RuntimeMonitor

spec = load_spec("examples/expense_approval.yaml")
guardrails = synthesize_guardrails(spec)

# pprint(asdict(guardrails), sort_dicts=False)


monitor = RuntimeMonitor(spec, guardrails)
result = monitor.process({"action": "submit_request",
                          "agent": "requester",
                          "facts": {"request_complete": True}})
pprint(asdict(result), sort_dicts=False)



result = monitor.process({"action": "approve_finance",
                          "agent": "finance",
                          "facts": {}})
pprint(asdict(result), sort_dicts=False)
