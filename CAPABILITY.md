---
description: Show safe static gestures (open, fist, point, peace, three, thumbs_up, six, claw, relaxed) on a six-axis dexterous hand, hold briefly, then return to open. One MCP tool; hand-only, no arm/camera. User-invocable via the LLM/pilot.
---

# hand_pose — safe static hand gestures

Moves a six-axis dexterous hand into a conservative static pose, holds it for
a requested time, then returns the hand to a safe open pose. Hand-only — it
never moves the arm or uses the camera. User-invocable via the LLM/pilot
("比个耶" / "握拳" / "指一下" / "出剪刀" / "张开手").

Generic six-axis hand skill (MulanPSL-2.0). The skill is a pure robonix
**consumer**: it discovers the hand primitive via atlas and drives it over gRPC
(`hand/move_joint`, `hand/info`). It never touches the serial port or hardware
bus itself. Poses are defined in canonical axis roles and mapped to the
primitive's reported axis names at activation, so any hand primitive exposing
the standard six-axis layout can be driven.

## Interface (1 MCP tool)

### `robonix/skill/hand_pose/show_gesture`

Move to one safe static pose, hold it, then return the hand to open.

| param     | type   | default | meaning |
|-----------|--------|---------|---------|
| `gesture` | string | —       | Required. Pose name (see below); aliases accepted, case-insensitive. |
| `hold_s`  | string | `"2"`   | Optional: how long to hold the pose in seconds (e.g. `"3"`). Empty = 2 s; capped at 10 s. |

Returns `{ok, message}`. Blocks until the hold finishes and the hand is open
again. `ok=true` if the pose was held and the hand reopened.

| Gesture | Aliases | Pose (canonical normalized axes) |
|---------|---------|-----------------------------------|
| `open`   | `paper` | thumb_bend 0.0, thumb_rotate 0.0, all four fingers 0.0 |
| `fist`   | `rock`  | thumb_bend 0.2, thumb_rotate 0.0, all four fingers 0.8 |
| `point`  | `one`   | thumb_bend 0.15, thumb_rotate 0.0, index 0.0, middle/ring/pinky 0.8 |
| `peace`  | `scissors`, `victory`, `two` | thumb_bend 0.15, thumb_rotate 0.0, index/middle 0.0, ring/pinky 0.8 |
| `three`  | —       | thumb_bend 0.15, thumb_rotate 0.0, index/middle/ring 0.0, pinky 0.8 |
| `thumbs_up` | `thumb_up`, `like` | thumb_bend 0.0, thumb_rotate 0.0, all four fingers 0.8 |
| `six`    | `shaka`, `phone`, `call_me` | thumb_bend 0.0, thumb_rotate 0.0, index/middle/ring 0.8, pinky 0.0 |
| `claw`   | `half_grip` | thumb_bend 0.2, thumb_rotate 0.0, all four fingers 0.4 |
| `relaxed` | `rest`  | thumb_bend 0.1, thumb_rotate 0.0, all four fingers 0.3 |

Axis convention: `0` = extended/open, `1` = flexed/closed (`thumb_rotate`:
`0` = neutral, `1` = full opposition across the palm).

## Behaviour

- **Conservative poses.** Every pose keeps `thumb_rotate = 0` (thumb stays in
  neutral rotation and never sweeps across the palm), bends the thumb at most
  0.2, and keeps finger flexion at or below 0.8 (no hard mechanical-stop
  clench). There is no thumb/finger pinch or self-contact pose in this skill.
- **Hold + release.** The pose is sent as one `hand/move_joint` RPC, held for
  `hold_s`, then the hand is commanded fully open. The open is issued from a
  `finally` block, so mid-call errors still try to reopen the hand; the
  pose is also opened on `on_deactivate`.
- **Serialised.** The single tool holds an internal lock, so overlapping calls
  run one at a time.
- **Body limits are the primitive's job.** The normalized [0,1] targets are
  interpreted by the hand primitive through its per-body `axis_angle_ranges`,
  force and speed limits (`init_force_g` / `max_force_g` / `max_speed_raw`).
  The primitive's configured force ceiling keeps incidental contact
  force-limited.

## What this skill does NOT do

- No hardware access — the hand primitive owns the bus/port; the skill only
  drives it over atlas-resolved gRPC.
- No arm motion / no camera — gestures are hand-only.
- No pinch/OK pose or finger dance (see `skill-hand-gesture-rbnx` for dance).
- No async task-id / cancel surface — a gesture is a short, synchronous call.

## Dependencies

Connected via atlas at `on_activate` (`connect_primitives`); the skill returns
`Deferred` for retry until the primitive is online and exposes a supported
six-axis layout:

| primitive | contracts used | transport |
|-----------|----------------|-----------|
| any six-axis hand primitive | `hand/move_joint`, `hand/info` | gRPC |

`hand/info` supplies axis names; they are matched to canonical roles
(thumb bend / thumb oppose-or-rotate / index / middle / ring / pinky) so axis
ordering is irrelevant.

## Assets & config

None. The skill has no tunable config and no model / calibration assets.

## Lifecycle

Skill-kind: `rbnx boot` stops at INACTIVE; the executor fires `CMD_ACTIVATE` on
the first MCP call. `on_init` is a no-op (no config). `on_activate` connects the
hand primitive. `on_deactivate` opens the hand and drops the handle.
`on_shutdown` only releases channels (no motion).
