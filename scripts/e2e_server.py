"""A workbench for end-to-end tests (Plan 08, item 6): a fresh database and the scripted model.

The agent here is the test suite's OracleClient, so Playwright journeys exercise every screen,
including agent runs with live steps, without a network call or any spend.

    uv run --extra workbench python scripts/e2e_server.py 8100
"""

import sys
import tempfile
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from fake_llm import OracleClient  # noqa: E402

from variant.workbench.app import create_app  # noqa: E402

if __name__ == "__main__":
    scratch = Path(tempfile.mkdtemp(prefix="variant-e2e-"))
    app = create_app(
        scratch / "e2e.sqlite",
        ROOT / "data" / "snapshots" / "2026-10-01",
        ROOT / "data" / "reference",
        client_factory=OracleClient,
        model="fake/oracle",
        ledger=scratch / "ledger.json",
    )
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8100
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
