"""Read case and label files, and run the validation layers from Plan 01.

Layer 1: the file is readable YAML holding a mapping.
Layer 2: its structure matches the model (types, required fields, vocabularies).
Layer 3: rules within the file (model validators in cases.py and labels.py).
Layer 4: rules across files (ID = filename, unique IDs, every case paired with one label).
Layer 5: labels against a frozen CIViC snapshot (snapshot/check_labels.py), when one is given.

Every problem is collected rather than raised, so one run reports everything that needs fixing.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from variant.cases import CaseFile
from variant.labels import LabelFile


@dataclass(frozen=True)
class Problem:
    path: Path
    location: str  # dotted field path, e.g. "must_include[3].match_class"; "" for the whole file
    message: str

    def __str__(self) -> str:
        where = f"{self.path}: {self.location}" if self.location else str(self.path)
        return f"{where}: {self.message}"


@dataclass
class Report:
    cases: dict[str, CaseFile] = field(default_factory=dict)
    labels: dict[str, LabelFile] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def read_yaml(path: Path) -> tuple[dict[str, Any] | None, list[Problem]]:
    """Layer 1. safe_load never executes code embedded in the file."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        location = f"line {mark.line + 1}" if mark else ""
        reason = getattr(exc, "problem", None) or str(exc)
        return None, [Problem(path, location, f"not valid YAML: {reason}")]
    if not isinstance(data, dict):
        return None, [Problem(path, "", "expected a mapping of fields at the top level")]
    return data, []


def load_case(path: Path) -> tuple[CaseFile | None, list[Problem]]:
    return _load(path, CaseFile)


def load_label(path: Path) -> tuple[LabelFile | None, list[Problem]]:
    return _load(path, LabelFile)


def _load[M: BaseModel](path: Path, model: type[M]) -> tuple[M | None, list[Problem]]:
    """Layers 2 and 3: Pydantic checks structure, then the model's own validators."""
    data, problems = read_yaml(path)
    if data is None:
        return None, problems
    try:
        return model.model_validate(data), []
    except ValidationError as exc:
        return None, [Problem(path, _location(err["loc"]), _message(err)) for err in exc.errors()]


def validate_dir(root: Path, snapshot: Path | None = None) -> Report:
    """Validate <root>/cases and <root>/labels (layers 1–4), and against a snapshot (layer 5)."""
    report = _validate_files(root)
    if snapshot is not None:
        # Imported here: the snapshot package imports Problem from this module.
        from variant.snapshot.build import load_dropped, load_evidence
        from variant.snapshot.check_labels import check_label

        evidence, dropped = load_evidence(snapshot), load_dropped(snapshot)
        for case_id, label in sorted(report.labels.items()):
            path = root / "labels" / f"{case_id}.yaml"
            report.problems.extend(check_label(path, label, evidence, dropped))
    return report


def _validate_files(root: Path) -> Report:
    report = Report()
    for kind, loader, store, id_field in (
        ("cases", load_case, report.cases, "id"),
        ("labels", load_label, report.labels, "case_id"),
    ):
        folder = root / kind
        if not folder.is_dir():
            report.problems.append(Problem(folder, "", "folder not found"))
            continue
        for path in sorted(folder.glob("*.yaml")):
            parsed, problems = loader(path)
            report.problems.extend(problems)
            if parsed is None:
                continue
            file_id = getattr(parsed, id_field)
            if file_id != path.stem:
                report.problems.append(
                    Problem(path, id_field, f"{file_id!r} must match the filename {path.stem!r}")
                )
            elif file_id in store:
                report.problems.append(Problem(path, id_field, f"duplicate ID {file_id!r}"))
            else:
                store[file_id] = parsed

    # Pairing is checked by filename so a file that failed validation still counts as present,
    # and its own problems aren't followed by a misleading "no matching file".
    case_ids = {p.stem for p in (root / "cases").glob("*.yaml")}
    label_ids = {p.stem for p in (root / "labels").glob("*.yaml")}
    for missing in sorted(case_ids - label_ids):
        report.problems.append(
            Problem(root / "cases" / f"{missing}.yaml", "", "no matching file in labels/")
        )
    for missing in sorted(label_ids - case_ids):
        report.problems.append(
            Problem(root / "labels" / f"{missing}.yaml", "", "no matching file in cases/")
        )
    return report


def _location(loc: tuple[int | str, ...]) -> str:
    parts: list[str] = []
    for item in loc:
        if isinstance(item, int):
            parts.append(f"[{item}]")
        else:
            parts.append(f".{item}" if parts else item)
    return "".join(parts)


def _message(err: Any) -> str:
    message = str(err["msg"])
    # Pydantic prefixes our own ValueError messages; the rule text reads better without it.
    return message.removeprefix("Value error, ")
