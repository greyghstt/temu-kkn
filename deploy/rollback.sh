#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE:-/srv/temu-kkn}"
exec 9>"$BASE/.release.lock"
flock 9
[[ "$1" =~ ^[0-9]{8}-[0-9]{6}-[a-f0-9]{16}$ ]]
dest="$BASE/releases/$1"
[[ -f "$dest/healthz" && -f "$dest/index.html" && ! -L "$dest" ]]
ln -sfn "$dest" "$BASE/.current-new"
mv -Tf "$BASE/.current-new" "$BASE/current"
