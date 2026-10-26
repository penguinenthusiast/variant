"""Classify a record's disease relative to NSCLC using data/reference/disease_context.yaml."""

from dataclasses import dataclass
from pathlib import Path

import yaml

from variant.snapshot.records import DiseaseContext


class UnmappedLungDisease(ValueError):
    pass


@dataclass(frozen=True)
class DiseaseMap:
    by_doid: dict[str, DiseaseContext]
    by_name: dict[str, DiseaseContext]

    @classmethod
    def load(cls, path: Path) -> "DiseaseMap":
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        by_doid: dict[str, DiseaseContext] = {}
        by_name: dict[str, DiseaseContext] = {}
        for context in DiseaseContext:
            for entry in data.get(context.value, []):
                by_name[entry["name"]] = context
                if entry.get("doid"):
                    by_doid[str(entry["doid"])] = context
        return cls(by_doid, by_name)

    def classify(self, name: str, doid: str | None) -> DiseaseContext:
        if doid and doid in self.by_doid:
            context = self.by_doid[doid]
            listed = self.by_name.get(name)
            if listed is not None and listed is not context:
                raise ValueError(f"disease {name!r} (DOID {doid}) is listed under two contexts")
            return context
        if name in self.by_name:
            return self.by_name[name]
        if "lung" in name.lower():
            raise UnmappedLungDisease(
                f"lung disease {name!r} (DOID {doid or 'none'}) is not in disease_context.yaml; "
                "decide its context before building"
            )
        return DiseaseContext.OTHER
