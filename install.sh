#!/usr/bin/env bash
# Install jobkit into a job-search workspace.
# Usage: curl -fsSL https://raw.githubusercontent.com/bemor187/jobkit/main/install.sh | bash -s -- [ROOT]
#   or:  git clone https://github.com/bemor187/jobkit && bash jobkit/install.sh [ROOT]
#   or:  bash jobkit/install.sh --version
set -euo pipefail
ROOT="${1:-${JOBBOT_ROOT:-/workspace/job-search}}"
SRC="${JOBKIT_SRC:-$HOME/.jobkit-src}"
SELF_DIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)"
if [ -f "$SELF_DIR/skills/jobkit-setup/scripts/init_workspace.sh" ]; then
  SRC="$SELF_DIR"
elif [ -d "$SRC/.git" ]; then
  git -C "$SRC" pull --ff-only -q
else
  git clone -q --depth 1 https://github.com/bemor187/jobkit "$SRC"
fi
VERSION="$(cat "$SRC/VERSION" 2>/dev/null || echo unknown)"
if [ "${1:-}" = "--version" ] || [ "${1:-}" = "-V" ]; then
  echo "jobkit $VERSION"
  exit 0
fi
EXTRA=()
[ -f "$ROOT/.jobbot-root" ] && EXTRA+=(--update-tools)
bash "$SRC/skills/jobkit-setup/scripts/init_workspace.sh" "$ROOT" --skills-dir "$SRC/skills" ${EXTRA[@]+"${EXTRA[@]}"}
mkdir -p "$ROOT/tools"
cp "$SRC/VERSION" "$ROOT/tools/VERSION"
echo "jobkit $VERSION installed in $ROOT (source: $SRC)"
