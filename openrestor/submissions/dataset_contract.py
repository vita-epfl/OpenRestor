"""Dataset-specific submission validation and safe inference manifests.

This module defines the contract; the hosted runner must materialize each
opaque input path from the accompanying organizer-only mapping.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterable, Mapping
from typing import Any

DATASETS = frozenset({"synthetic_simple", "blind_synthetic", "blind_real"})
COVERAGE = frozenset({"full", "partial"})


def select_evaluation_rows(
    rows: Iterable[Mapping[str, Any]], spec: Mapping[str, Any], available_classes: Iterable[str]
) -> list[Mapping[str, Any]]:
    """Select declared diagnostic classes; blind submissions always cover all rows."""
    classes = set(available_classes)
    validate_submission(spec, classes)
    result = list(rows)
    if spec["dataset"] == "synthetic_simple":
        if any(row.get("degradation_recipe_id") not in classes for row in result):
            raise ValueError("input contains a class outside the selected benchmark")
        if spec["coverage"] == "partial":
            selected = set(spec["supported_classes"])
            result = [row for row in result if row["degradation_recipe_id"] in selected]
            if {row["degradation_recipe_id"] for row in result} != selected:
                raise ValueError("each declared class must have at least one evaluation item")
    if not result:
        raise ValueError("no evaluation items selected")
    return result


def validate_submission(spec: Mapping[str, Any], available_classes: Iterable[str]) -> None:
    """Validate selection and class coverage against a specific benchmark version."""
    dataset = spec.get("dataset")
    if dataset not in DATASETS:
        raise ValueError("dataset must select exactly one of the three public benchmark datasets")
    coverage = spec.get("coverage")
    if coverage not in COVERAGE:
        raise ValueError("coverage must be full or partial")
    if dataset != "synthetic_simple":
        if "degradation_access" in spec:
            raise ValueError("degradation_access applies only to synthetic_simple")
        if coverage != "full" or "supported_classes" in spec:
            raise ValueError(
                "blind datasets require full coverage and must not declare degradation classes"
            )
        return
    access = spec.get("degradation_access")
    if access not in {"informed", "blind"}:
        raise ValueError("synthetic_simple requires degradation_access informed or blind")
    if access == "blind" and coverage != "full":
        raise ValueError("blind synthetic_simple submissions require full coverage")
    allowed = set(available_classes)
    if not allowed or any(not isinstance(x, str) or not x for x in allowed):
        raise ValueError("the selected benchmark must have a nonempty set of classes")
    classes = spec.get("supported_classes")
    if coverage == "full":
        if classes is not None and (
            not isinstance(classes, list)
            or any(not isinstance(c, str) for c in classes)
            or len(classes) != len(set(classes))
            or set(classes) != allowed
        ):
            raise ValueError("full coverage must include every class or omit supported_classes")
    else:
        if (
            not isinstance(classes, list)
            or not classes
            or any(not isinstance(c, str) for c in classes)
        ):
            raise ValueError("partial coverage requires a nonempty list of class names")
        if len(classes) != len(set(classes)) or not set(classes) < allowed:
            raise ValueError(
                "partial classes must be unique and a strict subset of the selected benchmark"
            )


def build_inference_manifest(
    rows: Iterable[Mapping[str, Any]],
    dataset: str,
    secret: bytes,
    available_classes: Iterable[str],
    *,
    degradation_access: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Return an allowlisted manifest and private ID/path mapping, without writing audio.

    A secret HMAC key makes public IDs opaque; use a securely generated per-run
    key, keep it private, and persist the resulting mapping for scorer joins.
    """
    if dataset not in DATASETS:
        raise ValueError("unknown dataset")
    if dataset == "synthetic_simple" and degradation_access not in {"informed", "blind"}:
        raise ValueError("synthetic_simple requires degradation_access informed or blind")
    if dataset != "synthetic_simple" and degradation_access is not None:
        raise ValueError("degradation_access applies only to synthetic_simple")
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ValueError("secret must be at least 32 random bytes")
    allowed = set(available_classes)
    public: list[dict[str, Any]] = []
    private: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in rows:
        original_id = row.get("id")
        source_path = row.get("degraded_path")
        if not isinstance(original_id, str) or not original_id or original_id in seen:
            raise ValueError("input IDs must be nonempty and unique")
        if not isinstance(source_path, str) or not source_path:
            raise ValueError("missing degraded_path")
        seen.add(original_id)
        identifier = hmac.new(
            secret, (dataset + "\0" + original_id).encode(), hashlib.sha256
        ).hexdigest()
        inference_path = identifier + ".wav"
        item: dict[str, Any] = {
            "id": identifier,
            "degraded_path": inference_path,
            "sample_rate": row.get("sample_rate"),
            "channels": row.get("channels"),
            "duration_seconds": row.get("duration_seconds"),
        }
        if (
            not isinstance(item["sample_rate"], int)
            or item["sample_rate"] <= 0
            or not isinstance(item["channels"], int)
            or item["channels"] <= 0
            or not isinstance(item["duration_seconds"], int | float)
            or not 0 < item["duration_seconds"] < float("inf")
        ):
            raise ValueError("invalid audio metadata")
        if dataset == "synthetic_simple":
            name = row.get("degradation_recipe_id")
            if name not in allowed:
                raise ValueError("synthetic_simple item has an unknown degradation class")
            if degradation_access == "informed":
                item["degradation_class"] = name
        public.append(item)
        private.append(
            {
                "public_id": identifier,
                "original_id": original_id,
                "source_path": source_path,
                "inference_path": inference_path,
            }
        )
    if not public:
        raise ValueError("input manifest must not be empty")
    return public, private
