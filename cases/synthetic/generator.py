"""Seeded generator for abstract finite AgentGuard processes."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Literal

from agentguard.config import FactMap, Spec


ProcessFamily = Literal["winning", "best_effort"]


@dataclass(frozen=True)
class GeneratedProcess:
    """A generated specification together with independently known structure."""
    spec: Spec
    family: ProcessFamily
    stage_count: int
    choice_count: int
    agent_ids: tuple[str, ...]
    terminal_state: str
    agent_by_state: dict[str, str]
    action_ids_by_state: dict[str, tuple[str, ...]]
    preferred_action_by_state: dict[str, str]
    inferior_action_ids_by_state: dict[str, tuple[str, ...]]
    action_stage: dict[str, int]
    dead_end_action_ids: frozenset[str]
    environment_outcomes: tuple[dict[str, FactMap], ...]
    free_stage_count: int
    expected_candidate_strategy_count: int
    expected_retained_strategy_count: int


def generate_process(stage_count: int,
                     agent_count: int,
                     choice_count: int,
                     scenario_count: int,
                     family: ProcessFamily,
                     seed: int,
                     free_stage_fraction: float) -> GeneratedProcess:
    """Generate one reproducible process with planted winning or best-effort structure."""
    if stage_count < 2:
        raise ValueError("stage_count must be at least 2")
    if not 1 <= agent_count <= stage_count:
        raise ValueError("agent_count must be between 1 and stage_count")
    if choice_count < 2:
        raise ValueError("choice_count must be at least 2")
    if scenario_count < choice_count:
        raise ValueError("scenario_count must be at least choice_count")
    if not 0 <= free_stage_fraction < 1:
        raise ValueError("free_stage_fraction must be at least 0 and less than 1")

    random_generator = random.Random(seed)
    state_names = [f"state_{stage_index:03d}" for stage_index in range(stage_count + 1)]
    agent_ids = tuple(f"agent_{agent_index}" for agent_index in range(agent_count))
    agent_order = list(agent_ids)
    random_generator.shuffle(agent_order)

    nonterminal_stage_indexes = list(range(stage_count - 1))
    maximum_free_stages = max(0, len(nonterminal_stage_indexes) - 1)
    requested_free_stages = round(len(nonterminal_stage_indexes) * free_stage_fraction)
    free_stage_count = min(requested_free_stages, maximum_free_stages)
    free_stage_indexes = frozenset(random_generator.sample(nonterminal_stage_indexes, free_stage_count))

    actions: list[dict[str, object]] = []
    available_actions_by_agent: dict[str, list[str]] = {agent_id: [] for agent_id in agent_ids}
    agent_by_state: dict[str, str] = {}
    action_ids_by_state: dict[str, tuple[str, ...]] = {}
    preferred_action_by_state: dict[str, str] = {}
    inferior_action_ids_by_state: dict[str, tuple[str, ...]] = {}
    action_stage: dict[str, int] = {}
    dead_end_action_ids: set[str] = set()
    uncertain_choice_by_action: dict[str, int] = {}

    for stage_index in range(stage_count):
        state_name = state_names[stage_index]
        owner = agent_order[stage_index % agent_count]
        agent_by_state[state_name] = owner
        stage_action_ids = tuple(f"action_{stage_index:03d}_{choice_index:02d}" for choice_index in range(choice_count))
        action_ids_by_state[state_name] = stage_action_ids
        for choice_index, action_id in enumerate(stage_action_ids):
            action_stage[action_id] = stage_index
            action: dict[str, object] = {"id": action_id,
                                         "from": state_name,
                                         "to": state_names[stage_index + 1],
                                         "preconditions": {"viable": True}}
            if stage_index == stage_count - 1:
                if family == "winning" and choice_index == 0:
                    action["effects"] = {"goal_reached": True}
                else:
                    action["possible_outcomes"] = [{"goal_reached": True}, {"goal_reached": False}]
                    uncertain_choice_by_action[action_id] = choice_index
            elif stage_index in free_stage_indexes:
                action["effects"] = {"viable": True}
            elif choice_index == 0:
                action["effects"] = {"viable": True}
            else:
                action["effects"] = {"viable": False}
                dead_end_action_ids.add(action_id)
            actions.append(action)
            available_actions_by_agent[owner].append(action_id)

        if stage_index in free_stage_indexes or (family == "best_effort" and stage_index == stage_count - 1):
            inferior_action_ids_by_state[state_name] = ()
        else:
            preferred_action_by_state[state_name] = stage_action_ids[0]
            inferior_action_ids_by_state[state_name] = stage_action_ids[1:]

    scenario_winners = [scenario_index % choice_count for scenario_index in range(scenario_count)]
    random_generator.shuffle(scenario_winners)
    environment_scenarios: list[dict[str, object]] = []
    environment_outcomes: list[dict[str, FactMap]] = []
    for scenario_index, winning_choice_index in enumerate(scenario_winners):
        outcomes = {action_id: {"goal_reached": choice_index == winning_choice_index}
                    for action_id, choice_index in uncertain_choice_by_action.items()}
        environment_scenarios.append({"id": f"scenario_{scenario_index:03d}", "outcomes": outcomes})
        environment_outcomes.append(outcomes)

    shared_goal = {"facts": {"viable": True, "goal_reached": True}}
    raw_spec = {"process": {"id": f"synthetic_{family}_{stage_count}_{seed}",
                             "initial_state": state_names[0],
                             "max_steps": stage_count,
                             "initial_facts": {"viable": True, "goal_reached": False}},
                "states": state_names,
                "actions": actions,
                "agents": [{"id": agent_id,
                              "available_actions": available_actions_by_agent[agent_id],
                              "goals": [shared_goal]}
                             for agent_id in agent_ids],
                "synthesis": {"mode": "centralized_best_effort", "environment_scenarios": environment_scenarios}}

    retained_final_choices = 1 if family == "winning" else choice_count
    return GeneratedProcess(spec=Spec.model_validate(raw_spec),
                            family=family,
                            stage_count=stage_count,
                            choice_count=choice_count,
                            agent_ids=agent_ids,
                            terminal_state=state_names[-1],
                            agent_by_state=agent_by_state,
                            action_ids_by_state=action_ids_by_state,
                            preferred_action_by_state=preferred_action_by_state,
                            inferior_action_ids_by_state=inferior_action_ids_by_state,
                            action_stage=action_stage,
                            dead_end_action_ids=frozenset(dead_end_action_ids),
                            environment_outcomes=tuple(environment_outcomes),
                            free_stage_count=free_stage_count,
                            expected_candidate_strategy_count=choice_count ** stage_count,
                            expected_retained_strategy_count=choice_count ** free_stage_count * retained_final_choices)
