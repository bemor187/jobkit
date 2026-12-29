#!/usr/bin/env bash
# Install jobkit into a job-search workspace.
# Usage: curl -fsSL https://raw.githubusercontent.com/bemor187/jobkit/main/install.sh | bash -s -- [ROOT]
#   or:  git clone https://github.com/bemor187/jobkit && bash jobkit/install.sh [ROOT]
set -euo pipefail
ROOT="${1:-${JOBBOT_ROOT:-/workspace/job-search}}"
SRC="${JOBKIT_SRC:-$HOME/.jobkit-src}"
if [ -f "$(dirname "$0")/skills/jobkit-setup/scripts/init_workspace.sh" ] 2>/dev/null; then
  SRC="$(cd "$(dirname "$0")" && pwd)"
elif [ -d "$SRC/.git" ]; then
  git -C "$SRC" pull --ff-only -q
else
  git clone -q --depth 1 https://github.com/bemor187/jobkit "$SRC"
fi
EXTRA=()
[ -f "$ROOT/.jobbot-root" ] && EXTRA+=(--update-tools)
bash "$SRC/skills/jobkit-setup/scripts/init_workspace.sh" "$ROOT" --skills-dir "$SRC/skills" "${EXTRA[@]}"
echo "jobkit installed in $ROOT (source: $SRC)"
