# SPDX-License-Identifier: MulanPSL-2.0
"""Safe static poses, gesture-name resolution, and axis-name mapping.

The poses are deliberately conservative: every gesture keeps the thumb in
neutral rotation (``thumb_rotate == 0``) and only slightly bends it, so the
thumb never sweeps across the palm or pinches against the fingers. The four
finger bends stay inside 0..0.8 (never hard against the mechanical stops).
All values are normalized [0,1] in the robonix hand-primitive convention:

  thumb_bend   0 = extended, 1 = fully flexed
  thumb_rotate 0 = neutral,  1 = full opposition across the palm
  index/middle/ring/pinky
               0 = extended, 1 = fully flexed

Axis roles are matched by name (``build_axis_map``) rather than by position in
``hand/info``, so the same poses work on any hand primitive exposing the
standard six-axis layout (Inspire RH56, D1, ...).
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

CANONICAL_AXES = (
    "thumb_bend",
    "thumb_rotate",
    "index",
    "middle",
    "ring",
    "pinky",
)

# Safe static poses in canonical-axis terms.
POSES: dict[str, dict[str, float]] = {
    "open": {
        "thumb_bend": 0.0,
        "thumb_rotate": 0.0,
        "index": 0.0,
        "middle": 0.0,
        "ring": 0.0,
        "pinky": 0.0,
    },
    "fist": {
        "thumb_bend": 0.2,
        "thumb_rotate": 0.0,
        "index": 0.8,
        "middle": 0.8,
        "ring": 0.8,
        "pinky": 0.8,
    },
    "point": {
        "thumb_bend": 0.15,
        "thumb_rotate": 0.0,
        "index": 0.0,
        "middle": 0.8,
        "ring": 0.8,
        "pinky": 0.8,
    },
    "peace": {
        "thumb_bend": 0.15,
        "thumb_rotate": 0.0,
        "index": 0.0,
        "middle": 0.0,
        "ring": 0.8,
        "pinky": 0.8,
    },
    "three": {
        "thumb_bend": 0.15,
        "thumb_rotate": 0.0,
        "index": 0.0,
        "middle": 0.0,
        "ring": 0.0,
        "pinky": 0.8,
    },
    "thumbs_up": {
        "thumb_bend": 0.0,
        "thumb_rotate": 0.0,
        "index": 0.8,
        "middle": 0.8,
        "ring": 0.8,
        "pinky": 0.8,
    },
    "six": {
        "thumb_bend": 0.0,
        "thumb_rotate": 0.0,
        "index": 0.8,
        "middle": 0.8,
        "ring": 0.8,
        "pinky": 0.0,
    },
    "claw": {
        "thumb_bend": 0.2,
        "thumb_rotate": 0.0,
        "index": 0.4,
        "middle": 0.4,
        "ring": 0.4,
        "pinky": 0.4,
    },
    "relaxed": {
        "thumb_bend": 0.1,
        "thumb_rotate": 0.0,
        "index": 0.3,
        "middle": 0.3,
        "ring": 0.3,
        "pinky": 0.3,
    },
}

ALIASES: dict[str, str] = {
    "paper": "open",
    "rock": "fist",
    "scissors": "peace",
    "victory": "peace",
    "two": "peace",
    "one": "point",
    "thumb_up": "thumbs_up",
    "like": "thumbs_up",
    "shaka": "six",
    "phone": "six",
    "call_me": "six",
    "half_grip": "claw",
    "rest": "relaxed",
}

GESTURE_NAMES = tuple(POSES)
ALIAS_NAMES = tuple(ALIASES)

DEFAULT_HOLD_S = 2.0
MAX_HOLD_S = 10.0


def resolve_gesture(name: str) -> str:
    """Validate a user gesture name and return its canonical pose name.

    Accepts canonical names and documented aliases, case-insensitively, with
    optional surrounding whitespace. Raises ValueError on anything else.
    """
    key = (name or "").strip().lower().replace("-", "_").replace(" ", "_")
    key = ALIASES.get(key, key)
    if key not in POSES:
        supported = ", ".join(GESTURE_NAMES + ALIAS_NAMES)
        raise ValueError(
            f"unknown gesture {name!r}; supported: {supported}"
        )
    return key


def pose_vector(name: str) -> dict[str, float]:
    """Return a copy of the canonical-axis pose for ``name`` (alias-aware)."""
    return dict(POSES[resolve_gesture(name)])


def parse_hold_s(text: str | None) -> float:
    """Parse the optional hold duration: empty -> default, else a positive
    float clamped to MAX_HOLD_S. Raises ValueError for non-numeric/<=0."""
    s = (text or "").strip()
    if not s:
        return DEFAULT_HOLD_S
    try:
        value = float(s)
    except ValueError as exc:
        raise ValueError(f"hold_s must be a number, got {text!r}") from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"hold_s must be positive, got {value}")
    return min(value, MAX_HOLD_S)


def canonical_axis(name: str) -> str | None:
    """Map a primitive axis name to a canonical role, or None if unknown.

    Handles the standard contract names (``index_bend``, ``thumb_rotate``, ...)
    as well as common variants such as ``thumb_cmc_pitch`` /
    ``thumb_cmc_yaw`` (D1-style) and ``little_*`` for the pinky.
    """
    n = (name or "").strip().lower()
    if not n:
        return None
    if "thumb" in n:
        if any(k in n for k in ("rotate", "oppose", "yaw", "sway", "abduct")):
            return "thumb_rotate"
        return "thumb_bend"
    if "index" in n:
        return "index"
    if "middle" in n:
        return "middle"
    if "ring" in n:
        return "ring"
    if "pinky" in n or "little" in n:
        return "pinky"
    return None


def build_axis_map(axis_names: Iterable[str]) -> dict[str, str]:
    """Map each canonical role to the primitive's actual axis name.

    Requires all six canonical roles to be present exactly once. Extra
    unrecognized axes are ignored (they simply hold position). Raises
    ValueError on missing or duplicate roles.
    """
    axes = [str(n) for n in axis_names]
    mapping: dict[str, str] = {}
    unknown: list[str] = []
    for name in axes:
        role = canonical_axis(name)
        if role is None:
            unknown.append(name)
            continue
        if role in mapping:
            raise ValueError(
                f"hand axis layout has duplicate {role!r} axis: "
                f"{mapping[role]!r} and {name!r}"
            )
        mapping[role] = name
    missing = [role for role in CANONICAL_AXES if role not in mapping]
    if missing:
        detail = f" (saw axes: {', '.join(axes) or 'none'}"
        if unknown:
            detail += f"; unrecognized: {', '.join(unknown)}"
        detail += ")"
        raise ValueError(
            f"hand axis layout is missing required role(s): "
            f"{', '.join(missing)}{detail}"
        )
    return mapping


def validate_pose(pose: Mapping[str, float]) -> None:
    """Validate that a pose has values for exactly the canonical axes, each
    finite and within [0,1]."""
    missing = [role for role in CANONICAL_AXES if role not in pose]
    extra = sorted(set(pose) - set(CANONICAL_AXES))
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"missing {', '.join(missing)}")
        if extra:
            parts.append(f"unexpected {', '.join(extra)}")
        raise ValueError(f"invalid pose axes: {'; '.join(parts)}")
    for role in CANONICAL_AXES:
        value = pose[role]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"pose value {role!r} must be a number, got {value!r}")
        f = float(value)
        if not math.isfinite(f) or not 0.0 <= f <= 1.0:
            raise ValueError(
                f"pose value {role!r}={value!r} outside normalized [0, 1]"
            )
