"""Datenklassen für Regesten und Vokabular."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from importlib import resources
from typing import Any


@dataclass
class Entity:
    """Register-Entity eines Regests (Person, Ort, Sache, Ereignis)."""

    uuid: str
    label: str
    kind: str
    register_roles: list[str] = field(default_factory=list)


@dataclass
class Regest:
    """Ein Regest mit den Textfeldern, die an das LLM gehen."""

    uuid: str
    identifier: str
    heft: str
    nr: str
    fields: dict[str, str]
    entities: list[Entity] = field(default_factory=list)
    context: str | None = None

    def entity_ids(self) -> dict[str, Entity]:
        """Kurze IDs (E1, E2, ...) für den Prompt, damit das LLM keine UUIDs abschreiben muss."""
        return {f"E{i}": e for i, e in enumerate(self.entities, start=1)}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Regest:
        entities = [Entity(**e) for e in data.get("entities", [])]
        return cls(
            uuid=data["uuid"],
            identifier=data["identifier"],
            heft=data["heft"],
            nr=data["nr"],
            fields=dict(data["fields"]),
            entities=entities,
            context=data.get("context"),
        )


@dataclass
class Vocab:
    version: str
    roles: dict[str, str]
    person_only_roles: list[str]
    acts: dict[str, str]
    act_fields: dict[str, list[str]]
    prompt_rules: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Vocab:
        return cls(
            version=data["version"],
            roles=data["roles"],
            person_only_roles=data.get("person_only_roles", []),
            acts=data["acts"],
            act_fields=data.get("act_fields", {}),
            prompt_rules=data.get("prompt_rules", []),
        )


def load_vocab(name: str = "vocab_v1.json") -> Vocab:
    """Vokabular aus dem Paket laden (Dateiname gibt die Version vor)."""
    text = resources.files("extraction").joinpath(name).read_text(encoding="utf-8")
    return Vocab.from_dict(json.loads(text))
