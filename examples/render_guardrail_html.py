from __future__ import annotations

import html
import sys
from pathlib import Path

import yaml


DEFAULT_SPEC_PATH = Path("examples/booking_guardrail_config.yaml")
DEFAULT_OUTPUT_PATH = Path("examples/guardrail_rules.html")


def _build_mermaid(spec: dict) -> str:
    process = spec["process"]
    lines = ["stateDiagram-v2", f"    [*] --> {process['initial_state']}"]
    for action in spec["actions"]:
        lines.append(f"    {action['from']} --> {action['to']}: {action['id']}")
    return "\n".join(lines)


def render_html(spec: dict) -> str:
    mermaid_diagram = html.escape(_build_mermaid(spec))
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
                </style>
              </head>
              <body>
                <main>
                  <h1>{html.escape(spec["process"]["id"])}</h1>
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
