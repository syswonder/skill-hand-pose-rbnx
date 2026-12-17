#!/usr/bin/env bash
# SPDX-License-Identifier: MulanPSL-2.0
# hand_pose skill build phase.
#
# Self-contained: creates a uv-managed venv under rbnx-build/, installs the
# robonix skill runtime deps (grpcio / mcp / fastmcp), runs rbnx codegen --mcp
# so the lifecycle gRPC stubs and the typed MCP Request/Response classes
# (hand_pose_mcp) are generated under rbnx-build/codegen/, and verifies the
# generated imports.
set -euo pipefail
# Use TUNA mirror for uv/pip when on a domestic (CN) network. Override via env.
: "${UV_INDEX_URL:=https://pypi.tuna.tsinghua.edu.cn/simple}"
: "${PIP_INDEX_URL:=https://pypi.tuna.tsinghua.edu.cn/simple}"
export UV_INDEX_URL PIP_INDEX_URL
PKG="${RBNX_PACKAGE_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$PKG"

BUILD="rbnx-build"
VENV="$BUILD/venv"

if [[ "${RBNX_BUILD_CLEAN:-}" == "1" ]]; then
    echo "[hand_pose/build] clean: removing $BUILD"
    rm -rf "$BUILD"
fi

if ! command -v uv >/dev/null 2>&1; then
    echo "[hand_pose/build] error: 'uv' not found on PATH. Install: https://docs.astral.sh/uv/" >&2
    exit 1
fi
[[ -d "$VENV" ]] || uv venv "$VENV"

# Install runtime + codegen deps only when the marker is missing (idempotent
# builds; versions mirror pylib/robonix-api/pyproject.toml).
if [[ ! -f "$BUILD/.deps-installed" ]]; then
    echo "[hand_pose/build] uv pip install deps → $VENV"
    uv pip install --python "$VENV/bin/python" \
        "grpcio==1.80.0" \
        "grpcio-tools==1.76.0" \
        "protobuf==6.33.6" \
        "mcp>=1.27,<2" \
        "fastmcp>=3,<5" \
        "uvicorn>=0.30"
    touch "$BUILD/.deps-installed"
fi

echo "[hand_pose/build] rbnx codegen"
RBNX_CODEGEN_PYTHON="$PKG/$VENV/bin/python" \
    PATH="$PKG/$VENV/bin:$PATH" \
    rbnx codegen --mcp -p "$PKG"

# Verify generated stubs import cleanly so a missing PYTHONPATH cannot degrade
# into a registration timeout at rbnx boot.
CODEGEN_PYTHONPATH="$PKG/$BUILD/codegen/proto_gen:$PKG/$BUILD/codegen/robonix_mcp_types"
ROBONIX_API="$(rbnx path robonix-api)"
PYTHONPATH="$CODEGEN_PYTHONPATH:$ROBONIX_API:${PYTHONPATH:-}" "$VENV/bin/python" - <<'PY'
import robonix_contracts_pb2
import robonix_contracts_pb2_grpc
import robonix_api
from hand_pose_mcp import ShowGesture_Request, ShowGesture_Response

print("[hand_pose/build] generated gRPC + MCP imports OK:", ShowGesture_Request.__name__, ShowGesture_Response.__name__)
PY

echo "[hand_pose/build] done."
