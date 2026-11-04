"""Formato ``v1`` do payload de cada recurso da evidência bruta (JSON estável)."""

import json
from datetime import datetime
from typing import Any, Final

from revarq.application.funnel_v13.evidence import (
    PairInputs,
    PullRequestHarvest,
    StructuralMeasures,
)
from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata

__all__ = [
    "FORMAT",
    "decode_harvest",
    "decode_merged_count",
    "decode_metadata",
    "decode_structure",
    "encode_harvest",
    "encode_merged_count",
    "encode_metadata",
    "encode_structure",
]

FORMAT: Final = "v1"


def _dump(values: dict[str, Any]) -> str:
    return json.dumps(values, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _load(payload: str) -> dict[str, Any]:
    try:
        values = json.loads(payload)
    except json.JSONDecodeError as error:
        raise ContractViolation(f"raw evidence payload is not JSON: {error}") from error
    if not isinstance(values, dict):
        raise ContractViolation("raw evidence payload must be a JSON object")
    return values


def encode_metadata(meta: RepositoryMetadata) -> str:
    return _dump(
        {
            "repo_id": meta.repo_id.value,
            "primary_language": meta.primary_language,
            "stars": meta.stars,
            "merged_pr_total": meta.merged_pr_total,
            "last_commit_at": meta.last_commit_at.isoformat(),
            "default_branch": meta.default_branch,
            "is_fork": meta.is_fork,
            "is_archived": meta.is_archived,
            "is_mirror": meta.is_mirror,
            "has_build_manifest": meta.has_build_manifest,
            "description": meta.description,
            "topics": list(meta.topics),
            "created_at": None if meta.created_at is None else meta.created_at.isoformat(),
            "license_spdx": meta.license_spdx,
            "primary_language_share": meta.primary_language_share,
            "has_gitmodules": meta.has_gitmodules,
            "vendored_ratio": meta.vendored_ratio,
            "pushed_at": None if meta.pushed_at is None else meta.pushed_at.isoformat(),
            "database_id": meta.database_id,
            "is_template": meta.is_template,
            "disk_usage_kb": meta.disk_usage_kb,
            "has_ci": meta.has_ci,
        }
    )


def decode_metadata(payload: str) -> RepositoryMetadata:
    v = _load(payload)
    created = v["created_at"]
    return RepositoryMetadata(
        repo_id=RepoId.parse(v["repo_id"]),
        primary_language=v["primary_language"],
        stars=v["stars"],
        merged_pr_total=v["merged_pr_total"],
        last_commit_at=datetime.fromisoformat(v["last_commit_at"]),
        default_branch=v["default_branch"],
        is_fork=v["is_fork"],
        is_archived=v["is_archived"],
        is_mirror=v["is_mirror"],
        has_build_manifest=v["has_build_manifest"],
        description=v["description"],
        topics=tuple(v["topics"]),
        created_at=None if created is None else datetime.fromisoformat(created),
        license_spdx=v["license_spdx"],
        primary_language_share=v["primary_language_share"],
        has_gitmodules=v["has_gitmodules"],
        vendored_ratio=v["vendored_ratio"],
        pushed_at=None if v.get("pushed_at") is None else datetime.fromisoformat(v["pushed_at"]),
        database_id=v.get("database_id"),
        is_template=v.get("is_template", False),
        disk_usage_kb=v.get("disk_usage_kb"),
        has_ci=v.get("has_ci"),
    )


def encode_merged_count(count: int) -> str:
    return _dump({"merged_prs": count})


def decode_merged_count(payload: str) -> int:
    return int(_load(payload)["merged_prs"])


def encode_harvest(harvest: PullRequestHarvest) -> str:
    return _dump(
        {
            "total": harvest.total,
            "readable": harvest.readable,
            "human_authored": harvest.human_authored,
        }
    )


def decode_harvest(payload: str) -> PullRequestHarvest:
    v = _load(payload)
    return PullRequestHarvest(v["total"], v["readable"], v["human_authored"])


_STRUCTURE_FIELDS: Final = (
    "modules",
    "modules_with_instability",
    "cross_edges",
    "production_files",
    "parsed_files",
    "edges",
    "unresolved_edges",
    "valid_pairs",
)
_OPTIONAL_STRUCTURE_FIELDS: Final = ("production_loc", "pair_failure")


def encode_structure(measures: StructuralMeasures) -> str:
    pairs = measures.pairs
    return _dump(
        {
            **{
                name: getattr(measures, name)
                for name in (*_STRUCTURE_FIELDS, *_OPTIONAL_STRUCTURE_FIELDS)
            },
            "pairs": None
            if pairs is None
            else {
                "reviewed_by_window": list(pairs.reviewed_by_window),
                "edges_by_snapshot": list(pairs.edges_by_snapshot),
            },
        }
    )


def decode_structure(payload: str) -> StructuralMeasures:
    v = _load(payload)
    pairs = v.get("pairs")
    return StructuralMeasures(
        **{name: v[name] for name in _STRUCTURE_FIELDS},
        **{name: v.get(name) for name in _OPTIONAL_STRUCTURE_FIELDS},
        pairs=None
        if pairs is None
        else PairInputs(tuple(pairs["reviewed_by_window"]), tuple(pairs["edges_by_snapshot"])),
    )
