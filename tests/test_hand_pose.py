# SPDX-License-Identifier: MulanPSL-2.0
"""Pure unit tests for the hand_pose skill (no hardware / robonix runtime)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

PKG_ROOT = Path(__file__).resolve().parents[1]
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

from hand_pose_skill.poses import (  # noqa: E402
    ALIASES,
    CANONICAL_AXES,
    DEFAULT_HOLD_S,
    GESTURE_NAMES,
    MAX_HOLD_S,
    POSES,
    build_axis_map,
    canonical_axis,
    parse_hold_s,
    pose_vector,
    resolve_gesture,
    validate_pose,
)
from hand_pose_skill.primitive_clients import PrimitiveHand  # noqa: E402


class FakePB:
    @staticmethod
    def JointValue(name, value):  # noqa: N802 — mirrors generated protobuf class
        return SimpleNamespace(name=name, value=value)

    @staticmethod
    def MoveJoint_Request(targets):  # noqa: N802
        return SimpleNamespace(targets=targets)


class FakeMoveStub:
    def __init__(self, ok=True, message=""):
        self.ok = ok
        self.message = message
        self.calls = []

    def MoveJoint(self, request, timeout=None):  # noqa: N802
        self.calls.append((request, timeout))
        return SimpleNamespace(ok=self.ok, message=self.message)


STANDARD_NAMES = [
    "thumb_bend", "thumb_rotate", "index_bend",
    "middle_bend", "ring_bend", "pinky_bend",
]


class PoseDefinitionTests(unittest.TestCase):
    def test_every_pose_is_conservative_and_valid(self):
        self.assertEqual(set(GESTURE_NAMES), set(POSES))
        self.assertIn("open", POSES)
        for name, pose in POSES.items():
            validate_pose(pose)
            self.assertEqual(set(pose), set(CANONICAL_AXES), name)
            self.assertEqual(pose["thumb_rotate"], 0.0, f"{name} rotates the thumb")
            self.assertLessEqual(pose["thumb_bend"], 0.2, f"{name} bends thumb too far")
            for role in ("index", "middle", "ring", "pinky"):
                self.assertGreaterEqual(pose[role], 0.0, name)
                self.assertLessEqual(pose[role], 0.8, f"{name} hard-closes {role}")

    def test_open_is_all_zero(self):
        self.assertEqual(pose_vector("open"), {role: 0.0 for role in CANONICAL_AXES})

    def test_resolve_gesture_and_aliases(self):
        self.assertEqual(resolve_gesture("peace"), "peace")
        self.assertEqual(resolve_gesture("  PEACE "), "peace")
        self.assertEqual(resolve_gesture("victory"), "peace")
        for alias, target in ALIASES.items():
            self.assertEqual(resolve_gesture(alias), target)
            self.assertEqual(pose_vector(alias), POSES[target])

    def test_unknown_gesture_rejected(self):
        for bad in ("", "  ", "wave", "pinch"):
            with self.assertRaises(ValueError):
                resolve_gesture(bad)

    def test_extended_safe_poses(self):
        self.assertEqual(pose_vector("thumbs_up")["index"], 0.8)
        self.assertEqual(pose_vector("thumbs_up")["thumb_bend"], 0.0)
        self.assertEqual(pose_vector("six")["pinky"], 0.0)
        self.assertEqual(pose_vector("six")["ring"], 0.8)
        self.assertEqual(pose_vector("claw")["index"], 0.4)
        self.assertEqual(pose_vector("relaxed")["index"], 0.3)
        for alias in ("thumb_up", "like"):
            self.assertEqual(resolve_gesture(alias), "thumbs_up")
        for alias in ("shaka", "phone", "call_me"):
            self.assertEqual(resolve_gesture(alias), "six")
        self.assertEqual(resolve_gesture("half_grip"), "claw")
        self.assertEqual(resolve_gesture("rest"), "relaxed")

    def test_pose_vector_returns_copy(self):
        v = pose_vector("fist")
        v["index"] = 0.0
        self.assertEqual(POSES["fist"]["index"], 0.8)

    def test_parse_hold_s(self):
        self.assertEqual(parse_hold_s(""), DEFAULT_HOLD_S)
        self.assertEqual(parse_hold_s(None), DEFAULT_HOLD_S)
        self.assertEqual(parse_hold_s("1.5"), 1.5)
        self.assertEqual(parse_hold_s(" 3 "), 3.0)
        self.assertEqual(parse_hold_s("999"), MAX_HOLD_S)
        for bad in ("abc", "0", "-1", "nan", "inf"):
            with self.assertRaises(ValueError):
                parse_hold_s(bad)

    def test_validate_pose_rejects_bad_values(self):
        base = pose_vector("open")
        bad_cases = [
            {**base, "index": 1.01},
            {**base, "index": float("nan")},
            {**base, "index": True},
            {k: v for k, v in base.items() if k != "pinky"},
            {**base, "wrist": 0.0},
        ]
        for pose in bad_cases:
            with self.assertRaises(ValueError):
                validate_pose(pose)


class AxisMappingTests(unittest.TestCase):
    def test_canonical_axis_standard_and_variants(self):
        self.assertEqual(canonical_axis("thumb_bend"), "thumb_bend")
        self.assertEqual(canonical_axis("thumb_rotate"), "thumb_rotate")
        self.assertEqual(canonical_axis("thumb_cmc_pitch"), "thumb_bend")
        self.assertEqual(canonical_axis("thumb_cmc_yaw"), "thumb_rotate")
        self.assertEqual(canonical_axis("index_bend"), "index")
        self.assertEqual(canonical_axis("little_1_joint"), "pinky")
        self.assertIsNone(canonical_axis("wrist_yaw"))
        self.assertIsNone(canonical_axis(""))

    def test_build_axis_map_order_independent(self):
        mapping = build_axis_map(list(reversed(STANDARD_NAMES)))
        self.assertEqual(mapping["index"], "index_bend")
        self.assertEqual(mapping["pinky"], "pinky_bend")
        self.assertEqual(set(mapping), set(CANONICAL_AXES))

    def test_build_axis_map_accepts_d1_names(self):
        names = [
            "thumb_cmc_pitch", "thumb_cmc_yaw", "index_mcp_pitch",
            "middle_mcp_pitch", "ring_mcp_pitch", "pinky_mcp_pitch",
        ]
        mapping = build_axis_map(names)
        self.assertEqual(mapping["thumb_bend"], "thumb_cmc_pitch")
        self.assertEqual(mapping["thumb_rotate"], "thumb_cmc_yaw")
        self.assertEqual(mapping["index"], "index_mcp_pitch")

    def test_build_axis_map_rejects_missing_or_duplicate(self):
        with self.assertRaises(ValueError):
            build_axis_map(STANDARD_NAMES[:-1])
        with self.assertRaises(ValueError):
            build_axis_map(STANDARD_NAMES + ["index_flex"])


class PrimitiveHandTests(unittest.TestCase):
    def _hand(self, stub, names=None):
        mapping = build_axis_map(names or STANDARD_NAMES)
        return PrimitiveHand(
            move_joint_stub=stub, hand_pb2=FakePB, axis_map=mapping, channels=[]
        )

    def test_set_pose_maps_roles_to_actual_axis_names(self):
        # Reverse primitive order: targets must still land on the right names.
        names = list(reversed(STANDARD_NAMES))
        stub = FakeMoveStub()
        hand = self._hand(stub, names)
        hand.set_pose(pose_vector("peace"))
        self.assertEqual(len(stub.calls), 1)
        request, timeout = stub.calls[0]
        self.assertGreater(timeout, 0)
        sent = {t.name: t.value for t in request.targets}
        self.assertEqual(sent["thumb_bend"], 0.15)
        self.assertEqual(sent["thumb_rotate"], 0.0)
        self.assertEqual(sent["index_bend"], 0.0)
        self.assertEqual(sent["middle_bend"], 0.0)
        self.assertEqual(sent["ring_bend"], 0.8)
        self.assertEqual(sent["pinky_bend"], 0.8)

    def test_open_hand_sends_all_zeros(self):
        stub = FakeMoveStub()
        hand = self._hand(stub)
        hand.open_hand()
        request, _ = stub.calls[0]
        self.assertEqual(len(request.targets), 6)
        self.assertTrue(all(t.value == 0.0 for t in request.targets))

    def test_failed_rpc_raises(self):
        stub = FakeMoveStub(ok=False, message="hardware write failed")
        hand = self._hand(stub)
        with self.assertRaises(RuntimeError):
            hand.set_pose(pose_vector("fist"))

    def test_invalid_pose_rejected_before_rpc(self):
        stub = FakeMoveStub()
        hand = self._hand(stub)
        with self.assertRaises(ValueError):
            hand.set_pose({"index": 0.0})
        self.assertEqual(stub.calls, [])


if __name__ == "__main__":
    unittest.main()
