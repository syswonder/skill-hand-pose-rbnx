# SPDX-License-Identifier: MulanPSL-2.0
"""hand_pose — show safe static gestures on a six-axis dexterous hand.

One LLM-callable MCP tool for any hand primitive exposing the standard
six-axis layout (thumb bend, thumb oppose, index, middle, ring, pinky):

  * show_gesture(gesture, hold_s) — move to one safe static pose, hold it for
                                    hold_s seconds, then return to open.

The skill is a pure robonix consumer — it discovers the hand primitive via
atlas and drives it over gRPC (hand/info + hand/move_joint); it never touches
the hardware bus. Poses are defined in canonical axis roles and mapped onto the
primitive's axis names at activation, so the skill is body-agnostic.

Lifecycle (skill-kind): rbnx boot stops at INACTIVE; the executor fires
CMD_ACTIVATE on the first MCP call. on_activate connects the hand primitive;
on_deactivate opens the hand and drops the handle.
"""
from __future__ import annotations

import logging
import threading
import time

from robonix_api import Skill, Ok, Err, Deferred

hand_pose = Skill(id="hand_pose", namespace="robonix/skill/hand_pose")

# Codegen output (rbnx codegen --mcp): typed dataclasses derived from
# capabilities/lib/hand_pose/srv/ShowGesture.srv.
from hand_pose_mcp import (  # noqa: E402
    ShowGesture_Request, ShowGesture_Response,
)

from hand_pose_skill.poses import (  # noqa: E402
    GESTURE_NAMES, ALIAS_NAMES, parse_hold_s, pose_vector, resolve_gesture,
)

log = logging.getLogger("hand_pose")

_state: dict = {
    "hand": None,
    "lock": threading.Lock(),
}

_SUPPORTED = ", ".join(GESTURE_NAMES + ALIAS_NAMES)


def _show(hand, gesture: str, hold_s: float) -> None:
    """Move to the named pose, hold it, then return to open (always)."""
    pose = pose_vector(gesture)
    try:
        hand.set_pose(pose)
        time.sleep(hold_s)
    finally:
        # Return to the safe open pose regardless of how the hold ended.
        hand.open_hand()


# ── @hand_pose.mcp: the LLM-callable tool ────────────────────────────
@hand_pose.mcp("robonix/skill/hand_pose/show_gesture")
def show_gesture(req: ShowGesture_Request) -> ShowGesture_Response:
    """展示灵巧手的静态手势（安全姿势）并保持几秒，然后手回到张开。
    Show one safe static gesture and hold it, then return the hand to open.
    Use this when the user asks the hand to make a gesture / pose such as
    "比个耶" (peace), "指一下" (point), "握拳" (fist), "张开手" (open),
    "出石头/剪刀/布" (rock/scissors/paper), or "伸三根手指" (three).
    Supported `gesture` values: open (also paper), fist (also rock),
    point (also one), peace (also scissors/victory/two), three,
    thumbs_up (also thumb_up/like), six (also shaka/phone/call_me),
    claw (also half_grip), relaxed (also rest).
    Optional `hold_s` is how long to hold the pose in seconds (empty = 2 s;
    capped at 10 s). Blocks until the gesture finishes and the hand is open
    again. Returns ok=true if the pose was held and the hand reopened."""
    hand = _state["hand"]
    if hand is None:
        return ShowGesture_Response(ok=False, message="skill not activated (no hand connection)")
    try:
        name = resolve_gesture(req.gesture)
        hold_s = parse_hold_s(req.hold_s)
    except ValueError as exc:
        return ShowGesture_Response(
            ok=False, message=f"bad argument: {exc} (supported: {_SUPPORTED})"
        )
    try:
        with _state["lock"]:
            _show(hand, name, hold_s)
    except Exception as exc:  # noqa: BLE001
        log.exception("show_gesture failed")
        return ShowGesture_Response(ok=False, message=f"error: {exc}")
    return ShowGesture_Response(
        ok=True, message=f"showed '{name}' for {hold_s:g}s, then opened"
    )


# ── Lifecycle ────────────────────────────────────────────────────────
@hand_pose.on_init
def init(cfg: dict):
    """REGISTERED → INACTIVE. Light: no tunable config. Don't open the hand
    yet — the user may have spawned us just to inspect the cap tree."""
    _ = cfg
    log.info("init ok")
    return Ok()


@hand_pose.on_activate
def activate():
    """INACTIVE → ACTIVE. Discover + connect the hand primitive over gRPC.
    Returns Deferred(...) when the primitive isn't online yet — rbnx boot / the
    executor surface that and retry."""
    from hand_pose_skill.primitive_clients import connect_primitives

    try:
        log.info("connecting hand primitive via atlas ...")
        hand = connect_primitives(hand_pose)
    except RuntimeError as exc:
        # Most likely the primitive is not up yet — let the framework retry.
        return Deferred(str(exc))

    _state["hand"] = hand
    log.info("activated — ready for %d gestures (%d axes)", len(GESTURE_NAMES), hand.num_joints)
    return Ok()


@hand_pose.on_deactivate
def deactivate():
    """ACTIVE → INACTIVE. Open the hand and drop the handle; the primitive
    channel is auto-closed by the Capability framework. Idempotent."""
    hand = _state["hand"]
    if hand is not None:
        try:
            hand.open_hand()
        except Exception:  # noqa: BLE001
            log.exception("open_hand on deactivate failed")
        try:
            hand.close()
        except Exception:  # noqa: BLE001
            log.exception("closing hand channels on deactivate failed")
    _state["hand"] = None
    log.info("deactivated")
    return Ok()


@hand_pose.on_shutdown
def shutdown():
    """any → TERMINATED. Last-chance cleanup (no motion)."""
    hand = _state["hand"]
    if hand is not None:
        try:
            hand.close()
        except Exception:  # noqa: BLE001
            log.exception("closing hand channels on shutdown failed")
    _state["hand"] = None
    log.info("shutdown")
    return Ok()


def main() -> int:
    hand_pose.run()
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
