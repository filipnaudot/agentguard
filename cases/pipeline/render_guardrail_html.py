from __future__ import annotations

import html
import sys
from pathlib import Path

import yaml


DEFAULT_SPEC_PATH = Path(__file__).resolve().parents[1] / "onboarding/medium/spec.yaml"
DEFAULT_OUTPUT_PATH = DEFAULT_SPEC_PATH.with_name("graph.html")
AGENT_COLORS = [("#dbeafe", "#2563eb"),
                ("#dcfce7", "#16a34a"),
                ("#fef3c7", "#d97706"),
                ("#fce7f3", "#db2777"),
                ("#ede9fe", "#7c3aed"),
                ("#cffafe", "#0891b2")]
SHARED_COLOR = ("#f3f4f6", "#4b5563")
TERMINAL_COLOR = ("#e5e7eb", "#6b7280")
STATE_LABELS = {
    "intake": "Review request",
    "compliance_review": "Conduct compliance review",
}


def _display_label(identifier: str) -> str:
    return identifier.replace("_", " ").capitalize()


def _state_owners(spec: dict) -> dict[str, set[str]]:
    action_owners: dict[str, set[str]] = {}
    for agent in spec["agents"]:
        for action_id in agent["available_actions"]:
            action_owners.setdefault(action_id, set()).add(agent["id"])
    state_owners = {state: set() for state in spec["states"]}
    for action in spec["actions"]:
        state_owners[action["from"]].update(action_owners.get(action["id"], set()))
    return state_owners


def _build_mermaid(spec: dict) -> str:
    process = spec["process"]
    lines = ["stateDiagram-v2", f"    [*] --> {process['initial_state']}"]
    for state in spec["states"]:
        lines.append(f'    state "{STATE_LABELS.get(state, _display_label(state))}" as {state}')
    for action in spec["actions"]:
        lines.append(f"    {action['from']} --> {action['to']}: {_display_label(action['id'])}")
    state_owners = _state_owners(spec)
    for agent_index, agent in enumerate(spec["agents"]):
        fill_color, stroke_color = AGENT_COLORS[agent_index % len(AGENT_COLORS)]
        lines.append(f"    classDef agent_{agent_index} fill:{fill_color},stroke:{stroke_color},color:#111827")
        agent_states = [state for state, owners in state_owners.items() if owners == {agent['id']}]
        if agent_states:
            lines.append(f"    class {','.join(agent_states)} agent_{agent_index}")
    shared_states = [state for state, owners in state_owners.items() if len(owners) > 1]
    if shared_states:
        fill_color, stroke_color = SHARED_COLOR
        lines.append(f"    classDef shared fill:{fill_color},stroke:{stroke_color},color:#111827,stroke-width:3px")
        lines.append(f"    class {','.join(shared_states)} shared")
    states_with_outgoing_actions = {action["from"] for action in spec["actions"]}
    terminal_states = [state for state in spec["states"] if state not in states_with_outgoing_actions]
    if terminal_states:
        fill_color, stroke_color = TERMINAL_COLOR
        lines.append(f"    classDef terminal fill:{fill_color},stroke:{stroke_color},color:#111827")
        lines.append(f"    class {','.join(terminal_states)} terminal")
    return "\n".join(lines)


def _build_legend(spec: dict) -> str:
    legend_items = []
    for agent_index, agent in enumerate(spec["agents"]):
        fill_color, stroke_color = AGENT_COLORS[agent_index % len(AGENT_COLORS)]
        color_swatch = f'<span class="legend-color" style="background:{fill_color}; border-color:{stroke_color}"></span>'
        legend_items.append(f'<span class="legend-item">{color_swatch}{html.escape(_display_label(agent["id"]+" agent"))}</span>')
    if any(len(owners) > 1 for owners in _state_owners(spec).values()):
        fill_color, stroke_color = SHARED_COLOR
        color_swatch = f'<span class="legend-color" style="background:{fill_color}; border-color:{stroke_color}"></span>'
        legend_items.append(f'<span class="legend-item">{color_swatch}Shared</span>')
    states_with_outgoing_actions = {action["from"] for action in spec["actions"]}
    if any(state not in states_with_outgoing_actions for state in spec["states"]):
        fill_color, stroke_color = TERMINAL_COLOR
        color_swatch = f'<span class="legend-color" style="background:{fill_color}; border-color:{stroke_color}"></span>'
        legend_items.append(f'<span class="legend-item">{color_swatch}Terminal state</span>')
    return "".join(legend_items)


def render_html(spec: dict) -> str:
    mermaid_diagram = html.escape(_build_mermaid(spec))
    legend = _build_legend(spec)
    return f"""<!doctype html>
              <html lang="en">
              <head>
                <meta charset="utf-8">
                <meta name="viewport" content="width=device-width, initial-scale=1">
                <title>Guardrail State Machine</title>
                <script type="module">
                  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
                  mermaid.initialize({{ startOnLoad: true }});
                </script>
                <style>
                  body {{
                    margin: 0;
                    padding: 24px;
                    font-family: sans-serif;
                    background: #fafafa;
                  }}
                  main {{
                    max-width: 1100px;
                    margin: 0 auto;
                    background: white;
                    border: 1px solid #ddd;
                    border-radius: 12px;
                    padding: 24px;
                  }}
                  .legend {{
                    display: flex;
                    flex-wrap: wrap;
                    gap: 12px;
                    margin-bottom: 20px;
                  }}
                  .legend-item {{
                    display: inline-flex;
                    align-items: center;
                    gap: 6px;
                  }}
                  .legend-color {{
                    width: 16px;
                    height: 16px;
                    border: 2px solid;
                    border-radius: 4px;
                  }}
                </style>
              </head>
              <body>
                <main>
                  <div class="legend">{legend}</div>
                  <div class="mermaid">
                    {mermaid_diagram}
                  </div>
                </main>
              </body>
              </html>
            """


def main() -> None:
    spec_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SPEC_PATH
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUTPUT_PATH
    with spec_path.open("r", encoding="utf-8") as handle:
        spec = yaml.safe_load(handle)
    output_path.write_text(render_html(spec), encoding="utf-8")
    print(output_path)


if __name__ == "__main__":
    main()
