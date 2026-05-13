from typing import Any, Dict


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
