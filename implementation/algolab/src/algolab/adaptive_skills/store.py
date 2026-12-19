"""Append-only, versioned filesystem skill store.

Layout::

    root/
      revisions/<skill_id>/v<version>.json   immutable revision payloads
      events.jsonl                           hash-chained lifecycle/validation log
      provenance.jsonl                       hash-chained retrieval/deployment/eval log

Version files are write-once. Lifecycle state, validation history, and
version history are reconstructed from the event log and immutable revisions,
so transitions never destroy historical evidence.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from algolab.util import utc_now

from .errors import (
    CircularValidationError,
    DependencyCycleError,
    ImmutableVersionError,
    InvalidTransitionError,
    SkillNotFoundError,
    SkillSchemaError,
)
from .models import (
    PROPOSED,
    REJECTED,
    SKILL_SCHEMA_VERSION,
    VALIDATED,
    VALIDATING,
    Skill,
    revision_checksum,
    validate_lifecycle_transition,
    validate_revision_content,
    validate_validation_record,
)
from .provenance import HashChainedLog, canonical_json

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PROVENANCE_STAGES = frozenset(
    {
        "generation",
        "validation",
        "retrieval",
        "composition",
        "deployment",
        "evaluation",
    }
)


class SkillStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.revisions_dir = self.root / "revisions"
        self.revisions_dir.mkdir(parents=True, exist_ok=True)
        self.events = HashChainedLog(self.root / "events.jsonl")
        self.provenance = HashChainedLog(self.root / "provenance.jsonl")

    # ---- paths ----
    def _safe_skill_id(self, skill_id: str) -> str:
        if (
            not isinstance(skill_id, str)
            or not _ID_RE.match(skill_id)
            or ".." in skill_id
        ):
            raise SkillSchemaError(f"unsafe skill_id: {skill_id!r}")
        return skill_id

    def _skill_dir(self, skill_id: str) -> Path:
        return self.revisions_dir / self._safe_skill_id(skill_id)

    def _revision_path(self, skill_id: str, version: int) -> Path:
        return self._skill_dir(skill_id) / f"v{version}.json"

    def _versions(self, skill_id: str) -> list[int]:
        directory = self._skill_dir(skill_id)
        if not directory.exists():
            return []
        versions: list[int] = []
        for p in directory.iterdir():
            if p.is_file() and p.name.startswith("v") and p.name.endswith(".json"):
                middle = p.name[1:-5]
                if middle.isdigit():
                    versions.append(int(middle))
        return sorted(versions)

    # ---- revisions ----
    def _dependency_graph(self) -> dict[str, set[str]]:
        graph: dict[str, set[str]] = {}
        if not self.revisions_dir.exists():
            return graph
        for skill_dir in sorted(self.revisions_dir.iterdir()):
            if not skill_dir.is_dir():
                continue
            sid = skill_dir.name
            graph.setdefault(sid, set())
            for version in self._versions(sid):
                obj = json.loads(
                    self._revision_path(sid, version).read_text(encoding="utf-8")
                )
                for dep in obj.get("dependencies", []):
                    graph[sid].add(str(dep["skill_id"]))
        return graph

    def _check_cycles(self, new_skill_id: str, deps: list[dict[str, Any]]) -> None:
        graph = self._dependency_graph()
        graph.setdefault(new_skill_id, set())
        graph[new_skill_id] = graph[new_skill_id] | {str(d["skill_id"]) for d in deps}
        visiting: set[str] = set()
        visited: set[str] = set()

        def dfs(node: str, path: list[str]) -> None:
            if node in visiting:
                cycle = " -> ".join([*path, node])
                raise DependencyCycleError(f"dependency cycle detected: {cycle}")
            if node in visited:
                return
            visiting.add(node)
            for nxt in sorted(graph.get(node, set())):
                dfs(nxt, [*path, node])
            visiting.remove(node)
            visited.add(node)

        for node in sorted(graph):
            dfs(node, [])
        # Ensure dependencies exist (any version if version omitted).
        for dep in deps:
            sid = str(dep["skill_id"])
            if not self._versions(sid):
                raise SkillNotFoundError(f"dependency skill not found: {sid}")
            ver = dep.get("version")
            if ver is not None and ver not in self._versions(sid):
                raise SkillNotFoundError(f"dependency version not found: {sid} v{ver}")

    def create_version(
        self, draft: dict[str, Any], *, timestamp: str | None = None
    ) -> Skill:
        content = dict(draft)
        content.setdefault("schema_version", SKILL_SCHEMA_VERSION)
        content.setdefault("created_at", timestamp or utc_now())
        skill_id = content.get("skill_id")
        if not isinstance(skill_id, str):
            raise ValueError("skill_id required")
        self._safe_skill_id(skill_id)
        existing = self._versions(skill_id)
        if "version" not in content or content["version"] is None:
            content["version"] = (max(existing) + 1) if existing else 1
        version = content["version"]
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise ValueError("version must be int >= 1")
        if version in existing:
            raise ImmutableVersionError(
                f"skill {skill_id} v{version} already exists; create a new version"
            )
        generation = content.get("generation")
        if isinstance(generation, dict):
            generation = dict(generation)
            generation.setdefault("generated_at", content["created_at"])
            content["generation"] = generation
        content["revision_checksum"] = revision_checksum(content)
        validate_revision_content(content)
        deps = content.get("dependencies", [])
        self._check_cycles(skill_id, deps)
        directory = self._skill_dir(skill_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = self._revision_path(skill_id, version)
        payload = canonical_json(content) + "\n"
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(payload)
        except FileExistsError as exc:
            raise ImmutableVersionError(
                f"skill {skill_id} v{version} already exists"
            ) from exc
        self.events.append(
            {
                "type": "version_created",
                "skill_id": skill_id,
                "version": version,
                "status": PROPOSED,
                "revision_checksum": content["revision_checksum"],
                "evidence_refs": list(content.get("evidence_refs", [])),
                "timestamp": content["created_at"],
            }
        )
        return self.get(skill_id, version)

    # ---- read/projection ----
    def _load_revision(self, skill_id: str, version: int) -> dict[str, Any]:
        path = self._revision_path(skill_id, version)
        if not path.exists():
            raise SkillNotFoundError(f"skill not found: {skill_id} v{version}")
        obj = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            raise SkillNotFoundError(f"invalid revision file: {path}")
        return obj

    def _project(self, skill_id: str, version: int, content: dict[str, Any]) -> Skill:
        status = PROPOSED
        validation_history: list[dict[str, Any]] = []
        lifecycle_history: list[dict[str, Any]] = []
        updated_at = content.get("created_at")
        for entry in self.events.read_entries():
            if (
                entry.get("skill_id") != skill_id
                or int(entry.get("version", -1)) != version
            ):
                continue
            etype = entry.get("type")
            if etype == "transition":
                lifecycle_history.append(
                    {
                        "from": entry.get("from_status"),
                        "to": entry.get("to_status"),
                        "reason": entry.get("reason"),
                        "evidence_refs": list(entry.get("evidence_refs", [])),
                        "actor": entry.get("actor", "system"),
                        "timestamp": entry.get("timestamp") or entry.get("recorded_at"),
                        "event_seq": entry.get("seq"),
                    }
                )
                status = str(entry.get("to_status"))
                updated_at = entry.get("timestamp") or entry.get("recorded_at")
            elif etype == "validation_recorded":
                validation_history.append(
                    {
                        "validation_id": entry.get("validation_id"),
                        "validator": entry.get("validator"),
                        "validated_at": entry.get("validated_at"),
                        "status": entry.get("status"),
                        "independent": entry.get("independent"),
                        "tests": list(entry.get("tests", [])),
                        "metrics": dict(entry.get("metrics", {})),
                        "evidence_refs": list(entry.get("evidence_refs", [])),
                        "validation_tasks": list(entry.get("validation_tasks", [])),
                        "notes": entry.get("notes"),
                        "stage": "validation",
                    }
                )
                updated_at = entry.get("validated_at") or entry.get("recorded_at")
        version_history: list[dict[str, Any]] = []
        for v in self._versions(skill_id):
            rev = self._load_revision(skill_id, v)
            # status of each version from events
            v_status = PROPOSED
            for entry in self.events.read_entries():
                if (
                    entry.get("skill_id") == skill_id
                    and int(entry.get("version", -1)) == v
                    and entry.get("type") == "transition"
                ):
                    v_status = str(entry.get("to_status"))
            version_history.append(
                {
                    "version": v,
                    "created_at": rev.get("created_at"),
                    "revision_checksum": rev.get("revision_checksum"),
                    "change_summary": rev.get("change_summary"),
                    "status": v_status,
                }
            )
        return Skill(
            content=content,
            status=status,
            validation_history=validation_history,
            lifecycle_history=lifecycle_history,
            version_history=version_history,
            updated_at=updated_at,
        )

    def get(self, skill_id: str, version: int | None = None) -> Skill:
        self._safe_skill_id(skill_id)
        versions = self._versions(skill_id)
        if not versions:
            raise SkillNotFoundError(f"skill not found: {skill_id}")
        if version is None:
            version = versions[-1]
        content = self._load_revision(skill_id, version)
        return self._project(skill_id, version, content)

    def list_skills(
        self, *, status: str | None = None, latest_only: bool = True
    ) -> list[Skill]:
        out: list[Skill] = []
        if not self.revisions_dir.exists():
            return out
        for directory in sorted(self.revisions_dir.iterdir()):
            if not directory.is_dir():
                continue
            versions = self._versions(directory.name)
            if latest_only and versions:
                versions = [versions[-1]]
            for version in versions:
                skill = self.get(directory.name, version)
                if status is None or skill.status == status:
                    out.append(skill)
        out.sort(key=lambda s: (s.skill_id, s.version))
        return out

    def available_skill_summaries(self) -> list[dict[str, Any]]:
        return [
            {
                "skill_id": s.skill_id,
                "version": s.version,
                "status": s.status,
                "revision_checksum": s.revision_checksum_value,
                "skill_kind": s.content.get("skill_kind"),
            }
            for s in self.list_skills(latest_only=True)
        ]

    # ---- lifecycle / validation ----
    def transition(
        self,
        skill_id: str,
        version: int | None,
        to_status: str,
        *,
        reason: str,
        evidence_refs: list[str] | None = None,
        actor: str = "system",
        timestamp: str | None = None,
    ) -> Skill:
        if not isinstance(reason, str) or not reason.strip():
            raise InvalidTransitionError("transition reason required")
        skill = self.get(skill_id, version)
        validate_lifecycle_transition(skill.status, to_status)
        refs = list(evidence_refs or [])
        if to_status in (VALIDATED, REJECTED, "RETIRED") and not refs:
            raise InvalidTransitionError(
                f"transition to {to_status} requires evidence_refs"
            )
        if to_status == VALIDATED:
            latest_val = (
                skill.validation_history[-1] if skill.validation_history else None
            )
            if not latest_val or latest_val.get("status") != VALIDATED:
                raise InvalidTransitionError(
                    "cannot transition to VALIDATED without a passing validation record"
                )
        if to_status == REJECTED and skill.status == VALIDATING:
            latest_val = (
                skill.validation_history[-1] if skill.validation_history else None
            )
            if not latest_val or latest_val.get("status") != REJECTED:
                raise InvalidTransitionError(
                    "cannot reject a validating skill without a failing validation record"
                )
        ts = timestamp or utc_now()
        self.events.append(
            {
                "type": "transition",
                "skill_id": skill.skill_id,
                "version": skill.version,
                "from_status": skill.status,
                "to_status": to_status,
                "reason": reason,
                "evidence_refs": refs,
                "actor": actor,
                "timestamp": ts,
            }
        )
        return self.get(skill.skill_id, skill.version)

    def record_validation(
        self,
        skill_id: str,
        version: int | None,
        record: dict[str, Any],
    ) -> Skill:
        skill = self.get(skill_id, version)
        if skill.status != VALIDATING:
            raise InvalidTransitionError(
                "validation can only be recorded in VALIDATING state"
            )
        validate_validation_record(record)
        if not record["independent"]:
            raise CircularValidationError("validation must be independent")
        generator = str((skill.content.get("generation") or {}).get("generator", ""))
        if record["validator"] == generator:
            raise CircularValidationError(
                "validator must differ from the skill generator"
            )
        gen_refs = set(skill.content.get("evidence_refs", []))
        gen_refs |= set(
            (skill.content.get("generation") or {}).get("generation_evidence_refs", [])
        )
        overlap = sorted(gen_refs & set(record["evidence_refs"]))
        if overlap:
            raise CircularValidationError(
                f"validation reuses generation evidence (circular validation): {overlap[:5]}"
            )
        self.events.append(
            {
                "type": "validation_recorded",
                "skill_id": skill.skill_id,
                "version": skill.version,
                "timestamp": record["validated_at"],
                **record,
            }
        )
        return self.get(skill.skill_id, skill.version)

    # ---- provenance ----
    def append_provenance(self, record: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(record, dict):
            raise ValueError("provenance record must be object")
        stage = record.get("stage")
        if stage not in _PROVENANCE_STAGES:
            raise ValueError(f"invalid provenance stage: {stage!r}")
        body = dict(record)
        body["available_skills"] = self.available_skill_summaries()
        return self.provenance.append(body)

    def provenance_entries(self) -> list[dict[str, Any]]:
        return self.provenance.read_entries()

    # ---- export/integrity ----
    def export_skill(self, skill_id: str, version: int | None = None) -> dict[str, Any]:
        return self.get(skill_id, version).to_dict()

    def export_all(self) -> list[dict[str, Any]]:
        return [s.to_dict() for s in self.list_skills(latest_only=False)]

    def verify(self) -> dict[str, Any]:
        errors: list[str] = []
        ok_events, event_errors = self.events.verify()
        ok_prov, prov_errors = self.provenance.verify()
        errors.extend(f"events: {e}" for e in event_errors)
        errors.extend(f"provenance: {e}" for e in prov_errors)
        for directory in (
            sorted(self.revisions_dir.iterdir()) if self.revisions_dir.exists() else []
        ):
            if not directory.is_dir():
                continue
            for version in self._versions(directory.name):
                path = self._revision_path(directory.name, version)
                try:
                    obj = json.loads(path.read_text(encoding="utf-8"))
                    validate_revision_content(obj)
                    if obj.get("revision_checksum") != revision_checksum(obj):
                        errors.append(
                            f"{directory.name} v{version}: revision checksum mismatch"
                        )
                except Exception as exc:  # noqa: BLE001 - verification reports all failures
                    errors.append(f"{directory.name} v{version}: {exc}")
        return {"ok": ok_events and ok_prov and not errors, "errors": errors}
