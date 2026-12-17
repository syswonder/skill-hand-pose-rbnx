# skill-hand-pose-rbnx

*[中文版](./README_CN.md)*

`robonix.skill.hand_pose` — makes a six-axis dexterous hand show safe static
gestures (`open`, `fist`, `point`, `peace`, `three`, `thumbs_up`, `six`,
`claw`, `relaxed`), hold the pose briefly, then return to open. One MCP tool,
hand only.

Follows the current Robonix skill package conventions:

- `package_manifest.yaml` declares `transport: mcp` for the skill contract;
- the shared lifecycle Driver (`robonix/lifecycle/driver`) is auto-provided and
  omitted from the manifest;
- `scripts/build.sh` / `scripts/start.sh` are self-contained (uv venv +
  `rbnx codegen --mcp`);
- raw gRPC channels are closed on `on_deactivate` / `on_shutdown`; `on_shutdown`
  returns `Ok()`;
- the skill is a pure consumer: it discovers any hand primitive exposing the
  standard `robonix/primitive/hand/*` contracts via atlas and drives it over
  gRPC.

## Capabilities

| Contract | Transport | What it does |
|---|---|---|
| `robonix/skill/hand_pose/show_gesture` | MCP | show one static gesture for `hold_s` seconds (default 2, capped at 10), then open the hand |

See [`CAPABILITY.md`](./CAPABILITY.md) for call semantics and the full pose table.

### Gestures

| Gesture | Aliases | Look |
|---|---|---|
| `open` | `paper` | all fingers extended |
| `fist` | `rock` | four fingers loosely closed, thumb neutral |
| `point` | `one` | index extended, middle/ring/pinky closed |
| `peace` | `scissors`, `victory`, `two` | index + middle extended, ring/pinky closed |
| `three` | — | index + middle + ring extended, pinky closed |
| `thumbs_up` | `thumb_up`, `like` | thumb extended, all four fingers loosely closed |
| `six` | `shaka`, `phone`, `call_me` | thumb + pinky extended, index/middle/ring closed |
| `claw` | `half_grip` | all fingers half curved 0.4, thumb slightly bent |
| `relaxed` | `rest` | all fingers gently curved 0.3 |

All poses are **conservative**: `thumb_rotate` stays `0` (thumb never sweeps
across the palm), `thumb_bend <= 0.2`, finger bends `<= 0.8` (no hard-stop
clench, no pinch/self-contact pose). Values are normalized `[0,1]` per axis
(`0` = open/extended, `1` = flexed/closed).

## Runtime dependencies

Pure robonix **consumer**: `on_activate` discovers the primitive through atlas
and drives it over gRPC. It never touches the serial port / hardware bus.

| Primitive | Contracts used |
|---|---|
| any six-axis hand primitive (`robonix/primitive/hand`) | `hand/info`, `hand/move_joint` |

While the primitive is offline, `on_activate` returns `Deferred` to be retried.
Axis names come from `hand/info` and are mapped to canonical roles (thumb bend,
thumb rotate/oppose, index, middle, ring, pinky), so the primitive's axis order
does not matter.

## Configuration

None. Pass `config: {}` in the deployment manifest.

## Build and run

```bash
# From this repository root:
bash scripts/build.sh
PYTHONPATH=. python3 -m unittest discover -s tests -v
rbnx validate .

# In a deployment manifest (e.g. robot-inspire-rh56/robonix_manifest.yaml):
#   skill:
#     - name: hand_pose
#       url: https://github.com/syswonder/skill-hand-pose-rbnx
#       branch: main
#       config: {}
```

Skill-kind packages stay `INACTIVE` after `rbnx boot`; the executor fires
`CMD_ACTIVATE` on the first MCP call. That is the expected state, not a startup
failure.

## Safety

- Normalized [0,1] targets are interpreted by the hand primitive under its
  per-body limits (`axis_angle_ranges`, force/speed ceilings in its manifest
  config), so incidental finger/thumb contact is force-limited.
- The gestures are unloaded static poses; check nothing is in the hand's way
  first.
- The hand returns to fully open after the hold, on mid-call error, and on
  `on_deactivate`.
- Operator confirmation is required before reuse or real-hand execution.

## Layout

```
package_manifest.yaml   config.spec   CAPABILITY.md   README.md   README_CN.md   LICENSE
scripts/{build.sh, start.sh}
capabilities/{show_gesture.v1.toml, lib/hand_pose/srv/ShowGesture.srv}
hand_pose_skill/{__init__.py, main.py, primitive_clients.py, poses.py}
tests/test_hand_pose.py
```

## License

MulanPSL-2.0 (see `LICENSE`).
