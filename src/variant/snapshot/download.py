"""Pull one CIViC monthly release into data/snapshots/<date>/raw and write its manifest."""

import csv
import hashlib
import json
import shutil
import tempfile
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, BinaryIO
from urllib.request import urlopen

RELEASE_FILES = (
    "ClinicalEvidenceSummaries",
    "MolecularProfileSummaries",
    "VariantSummaries",
    "FeatureSummaries",
)
BASE_URL = "https://civicdb.org/downloads"
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

Opener = Callable[[str], BinaryIO]


def release_name(release: date) -> str:
    """CIViC names releases like 01-Oct-2026 and publishes them on the first of the month."""
    if release.day != 1:
        raise ValueError(
            f"CIViC releases are dated the 1st of the month, not {release.isoformat()}"
        )
    return f"01-{_MONTHS[release.month - 1]}-{release.year}"


def release_url(release: date, file: str) -> str:
    name = release_name(release)
    return f"{BASE_URL}/{name}/{name}-{file}.tsv"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_rows(path: Path) -> int:
    with path.open(newline="", encoding="utf-8") as fh:
        return sum(1 for _ in csv.DictReader(fh, delimiter="\t"))


def pull(snapshot_dir: Path, release: date, opener: Opener = urlopen) -> dict[str, Any]:
    """Download every release file and write manifest.json. Never overwrites a snapshot."""
    if snapshot_dir.exists():
        raise FileExistsError(f"{snapshot_dir} already exists; snapshots are never overwritten")
    snapshot_dir.parent.mkdir(parents=True, exist_ok=True)
    files: dict[str, Any] = {}
    # Download into a temporary folder and move it into place only when everything succeeded,
    # so a failed pull never leaves a half-written snapshot behind.
    tmp = Path(tempfile.mkdtemp(prefix=".pull-", dir=snapshot_dir.parent))
    try:
        raw = tmp / "raw"
        raw.mkdir()
        for file in RELEASE_FILES:
            url = release_url(release, file)
            target = raw / f"{file}.tsv"
            with opener(url) as response, target.open("wb") as out:
                shutil.copyfileobj(response, out)
            files[f"{file}.tsv"] = {
                "url": url,
                "sha256": sha256(target),
                "rows": count_rows(target),
            }
        manifest = {
            "schema_version": 1,
            "release": release_name(release),
            "release_date": release.isoformat(),
            "pulled_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "files": files,
        }
        write_manifest(tmp, manifest)
        tmp.chmod(0o755)  # mkdtemp creates the folder private (0700)
        tmp.rename(snapshot_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return manifest


def read_manifest(snapshot_dir: Path) -> dict[str, Any]:
    return json.loads((snapshot_dir / "manifest.json").read_text(encoding="utf-8"))


def write_manifest(snapshot_dir: Path, manifest: dict[str, Any]) -> None:
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    (snapshot_dir / "manifest.json").write_text(text, encoding="utf-8")
