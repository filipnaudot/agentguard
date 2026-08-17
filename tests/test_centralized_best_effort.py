from agentguard.guardrails import FactValuation, ProcessState
from agentguard.synthesis import load_spec, synthesize_guardrails


def test_centralized_best_effort_preserves_the_approved_vendor_route() -> None:
    spec = load_spec("examples/onboarding/onboarding_guardrail_config.yaml")
    guardrails = synthesize_guardrails(spec)

    allowed_actions = guardrails.policies_by_agent["procurement"][
        (ProcessState("assess_options"), FactValuation.from_dict(spec.process.initial_facts))]

    assert allowed_actions == frozenset({"select_approved_alternative"})


def test_basic_synthesis_keeps_all_locally_valid_procurement_actions() -> None:
    spec = load_spec("examples/onboarding/onboarding_guardrail_config.yaml")
    basic_spec = spec.model_copy(update={"synthesis": spec.synthesis.model_copy(update={"mode": "basic"})})
    guardrails = synthesize_guardrails(basic_spec)

    allowed_actions = guardrails.policies_by_agent["procurement"][
        (ProcessState("assess_options"), FactValuation.from_dict(basic_spec.process.initial_facts))]

    assert allowed_actions == frozenset({"request_policy_exception", "request_security_evidence", "select_approved_alternative"})
