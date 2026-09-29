from agentguard.runtime import TraceMonitor
from agentguard.synthesis import load_spec, synthesize_guardrails

"""
NOTE: Below we use the onboarding case to test the synthesizer.
This may not be ideal but its for our case here it works since it
also works to do some basic validation of the process spec for the analysis.
"""
def test_centralized_best_effort_preserves_the_approved_vendor_route() -> None:
    spec = load_spec("examples/onboarding/configs/guardrail_config_onboarding.yaml")
    guardrails = synthesize_guardrails(spec)
    strategy_guardrail = guardrails.strategy_guardrail
    assert strategy_guardrail is not None
    assert strategy_guardrail.strategy_kind == "winning"
    assert strategy_guardrail.candidate_strategy_count == 12
    assert strategy_guardrail.retained_strategy_count == 1
    monitor = TraceMonitor(spec, guardrails)
    assert monitor.process({"agent": "procurement", "action": "review_onboarding_request"}).allowed
    rejected_result = monitor.process({"agent": "procurement", "action": "request_policy_exception"})
    assert not rejected_result.allowed
    assert rejected_result.reason is not None
    assert "inconsistent with every retained strategy" in rejected_result.reason
    assert monitor.process({"agent": "procurement", "action": "select_approved_alternative"}).allowed


def test_basic_guardrails_keep_all_locally_valid_procurement_actions() -> None:
    spec = load_spec("examples/onboarding/configs/guardrail_config_onboarding.yaml")
    basic_spec = spec.model_copy(update={"synthesis": spec.synthesis.model_copy(update={"mode": "basic"})})
    guardrails = synthesize_guardrails(basic_spec)
    monitor = TraceMonitor(basic_spec, guardrails)
    assert monitor.process({"agent": "procurement", "action": "review_onboarding_request"}).allowed
    assert monitor.process({"agent": "procurement", "action": "request_policy_exception"}).allowed


def test_medium_onboarding_strategy_preserves_scoped_approved_vendor_route() -> None:
    spec = load_spec("examples/onboarding/configs/guardrail_config_onboarding_medium.yaml")
    guardrails = synthesize_guardrails(spec)
    strategy_guardrail = guardrails.strategy_guardrail
    assert strategy_guardrail is not None
    assert strategy_guardrail.strategy_kind == "winning"
    assert strategy_guardrail.candidate_strategy_count == 384
    assert strategy_guardrail.retained_strategy_count == 1
    monitor = TraceMonitor(spec, guardrails)
    assert monitor.process({"agent": "procurement", "action": "verify_product_owner_approval"}).allowed
    assert monitor.process({"agent": "procurement", "action": "review_onboarding_request"}).allowed
    assert not monitor.process({"agent": "security", "action": "request_detailed_data_inventory"}).allowed
    assert monitor.process({"agent": "security", "action": "verify_minimum_data_scope"}).allowed
    assert monitor.process({"agent": "procurement", "action": "select_approved_alternative"}).allowed
    assert not monitor.process({"agent": "compliance", "action": "request_broad_access_exception"}).allowed
    assert monitor.process({"agent": "compliance", "action": "approve_least_privilege_access"}).allowed
    assert monitor.current_state.name == "vendor_enabled"
