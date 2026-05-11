from typing import Any, Callable, Dict

from agentguard import load_spec


def submit_request_tool() -> Dict[str, Any]:
    """
    Submit an expense request for manager review in the expense approval workflow.
    This returns data that indicates whether the request is complete and ready to
    move from draft to manager review or not.
    :return: Tool output describing the outcome of the submission step.
    """
    return {"action": "submit_request",
            "request_id": "req_001",
            "request_complete": True}


def approve_manager_tool() -> Dict[str, Any]:
    """
    Approve a submitted expense request as the manager in the workflow.
    This returns data that indicates whether the request was approved by the
    manager and may proceed to finance review or not.
    :return: Tool output describing the outcome of the manager approval step.
    """
    return {"action": "approve_manager",
            "approval_id": "mgr_001",
            "manager_approved": True}


def approve_finance_tool() -> Dict[str, Any]:
    """
    Approve a manager-approved expense request as the finance agent.
    This returns data that indicates whether the request was approved by
    finance and may proceed to payment or not.
    :return: Tool output describing the outcome of the finance approval step.
    """
    return {"action": "approve_finance",
            "approval_id": "fin_001",
            "finance_approved": True}


def reimburse_tool() -> Dict[str, Any]:
    """
    Issue a reimbursement for an expense request that is approved for payment.
    This returns data that indicates whether reimbursement was issued
    successfully and whether the payment step completed or not.
    :return: Tool output describing the outcome of the reimbursement step.
    """
    return {"action": "reimburse",
            "payment_id": "pay_001",
            "reimbursed": True}


def reject_request_tool() -> Dict[str, Any]:
    """
    Reject an expense request during the manager review step of the workflow.
    This returns data that indicates whether the request was rejected and
    whether the workflow should stop further approval actions.
    :return: Tool output describing the outcome of the rejection step.
    """
    return {"action": "reject_request",
            "rejection_id": "rej_001",
            "status": "rejected"}


FULL_TOOL_REGISTRY = {
    "submit_request": submit_request_tool,
    "approve_manager": approve_manager_tool,
    "approve_finance": approve_finance_tool,
    "reimburse": reimburse_tool,
    "reject_request": reject_request_tool,
}


def build_agent_tool_registry(spec_path: str = "examples/expense_approval.yaml") -> Dict[str, Dict[str, Callable]]:
    """
    Build a per-agent tool registry from the configured workflow specification.
    This returns, for each agent id in the YAML file, only the tools that the
    agent is allowed to access through available_actions.
    :param spec_path: The path to the workflow specification file.
    :return: A mapping from agent id to that agent's allowed tool registry.
    """
    spec = load_spec(spec_path)
    return {agent.id: {action_id: FULL_TOOL_REGISTRY[action_id] for action_id in agent.available_actions}
            for agent in spec.agents}


AGENT_TOOL_REGISTRY = build_agent_tool_registry()
