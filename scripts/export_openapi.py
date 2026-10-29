"""Write the workbench API schema for the React app's generated types (Plan 07, D5).

uv run --extra workbench python scripts/export_openapi.py && (cd web && npm run types)
"""

import json
import tempfile
from pathlib import Path

from variant.workbench.app import create_app

ROOT = Path(__file__).resolve().parents[1]

with tempfile.TemporaryDirectory() as tmp:
    app = create_app(
        Path(tmp) / "schema.sqlite", ROOT / "data/snapshots/2026-10-01", ROOT / "data/reference"
    )
    schema = app.openapi()
schema["paths"] = {k: v for k, v in schema["paths"].items() if k.startswith("/api/")}
out = ROOT / "web/src/api/openapi.json"
out.write_text(json.dumps(schema, indent=1) + "\n", encoding="utf-8")
print(f"wrote {out} ({len(schema['paths'])} API paths)")
