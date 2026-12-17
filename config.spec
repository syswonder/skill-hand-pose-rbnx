# Runtime config accepted by the hand_pose skill.
#
# This file documents the mapping passed as this package's `config:` value in
# robonix_manifest.yaml. The hand_pose skill has NO tunable config — the
# gesture name and hold duration are per-call MCP arguments, and the pose
# vectors are fixed (conservative, thumb-neutral) in hand_pose_skill/poses.py.
# Pass an empty `config: {}`.

config: {}
