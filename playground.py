from pprint import pprint

from agent import Agent
from agentguard import load_spec, synthesize_guardrails
from agentguard.runtime import TraceMonitor


def check_tool_call(tool_name, args, monitor):
    process_result = monitor.process({"action": tool_name,
                                      "agent": agent_id,
                                      "facts": observed_facts_by_action.get(tool_name, {})})
    print(f"guardrail check for {agent_id}.{tool_name}: allowed={process_result.allowed}, reason={process_result.reason}")
    return process_result



if __name__ == "__main__":
    spec = load_spec("examples/expense_approval.yaml")
    guardrails = synthesize_guardrails(spec)
    # pprint(guardrails.to_dict(), sort_dicts=False)
    monitor = TraceMonitor(spec, guardrails)

    agent_id = "requester"
    observed_facts_by_action = {"submit_request": {"request_complete": True}}
    check_tool_call("submit_request", {}, monitor)

    agent_id = "finance"
    observed_facts_by_action = {}
    check_tool_call("approve_finance", {}, monitor)

    # requester_agent = Agent(agent_id="requester")
    # requester_agent.invoke("Submit the expense request.", on_tool_call=check_tool_call)
