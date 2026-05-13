from autom8 import Agent, load_agent_config

from agentguard import load_spec, synthesize_guardrails
from agentguard.runtime import TraceMonitor


def _log_tool_call(tool_name, args):
    print(tool_name, args)
    # TODO: log the state this leads to somehow


def main():
    # TODO: generate n traces and store in a CSV file
    requester_config = load_agent_config("examples/agent_config.yaml", agent_id="requester")
    requester_agent = Agent.from_config(requester_config)
    requester_agent.invoke("Submit the expense request.", on_tool_call=_log_tool_call)

    # TODO: feed traces to monitor
    spec = load_spec("examples/guardrail_config.yaml")
    guardrails = synthesize_guardrails(spec)

    # TODO: monitor is post hoc eval.
    monitor = TraceMonitor(spec, guardrails)


if __name__ == "__main__":
    main()
