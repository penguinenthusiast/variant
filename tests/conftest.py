import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

PILOT = Path(__file__).resolve().parents[1] / "data" / "pilot"
P01 = "P01-egfr-l858r-t790m"
P03 = "P03-braf-v600e-no-tumor"


@pytest.fixture
def pilot_copy(tmp_path: Path) -> Path:
    """A private copy of data/pilot that a test may break without touching the real files."""
    root = tmp_path / "pilot"
    shutil.copytree(PILOT, root)
    return root


Editor = Callable[[str, str, Callable[[dict[str, Any]], None]], Path]


@pytest.fixture
def edit(pilot_copy: Path) -> Editor:
    """edit(kind, case_id, change): load one YAML file from the copy, change it, write it back."""

    def _edit(kind: str, case_id: str, change: Callable[[dict[str, Any]], None]) -> Path:
        path = pilot_copy / kind / f"{case_id}.yaml"
        data = yaml.safe_load(path.read_text())
        change(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False))
        return path

    return _edit
