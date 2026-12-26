"""
RoadSaathi v3.1 — Edge RK3588 Configuration Toggle
Controls rider safety, visibility, crossing classes, and hard-negative flagging
without altering the baseline zero-copy RKNN2 C++ pipeline.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class EdgeV31Config:
    enabled: bool = _env_bool("EDGE_V31_ENABLED", True)
    enable_helmet_detection: bool = _env_bool("EDGE_V31_HELMET", True)
    enable_night_visibility: bool = _env_bool("EDGE_V31_NIGHT_VISIBILITY", True)
    enable_crossing_safety: bool = _env_bool("EDGE_V31_CROSSINGS", True)
    enable_hard_negative_flags: bool = _env_bool("EDGE_V31_HARD_NEGATIVES", True)
    min_independent_passes: int = int(os.getenv("EDGE_V31_MIN_PASSES", "3"))
    dpdp_blur_enabled: bool = _env_bool("EDGE_V31_DPDP_BLUR", True)
    raw_spool_retention_days: int = int(os.getenv("EDGE_V31_RAW_RETENTION_DAYS", "30"))
    v31_classes: List[str] = field(
        default_factory=lambda: [
            "rider_with_helmet",
            "rider_no_helmet",
            "night_headlight_on",
            "night_headlight_off",
            "reflective_gear",
            "faded_zebra_crossing",
        ]
    )
    hard_negative_labels: List[str] = field(
        default_factory=lambda: ["shadow", "puddle", "tar_patch", "manhole", "blocked_view"]
    )


DEFAULT_EDGE_V31_CONFIG = EdgeV31Config()
