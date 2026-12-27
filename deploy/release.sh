#!/usr/bin/env bash
# Build + rilis atomik Temu KKN. Fail-closed: gagal = rilis lama tetap live.
set -euo pipefail
PROJECT="${PROJECT:-$PWD}"
BASE="${BASE:-/srv/temu-kkn}"
mkdir -p "$BASE/releases"
exec 9>"$BASE/.release.lock"; flock -w 30 9 || { echo "build lain berjalan" >&2; exit 75; }
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="$BASE/releases/.tmp-$STAMP"
trap 'if [[ -n "$TMP" && -d "$TMP" && "$TMP" == "$BASE"/releases/* && "$(readlink -f "$BASE/current" || true)" != "$(readlink -f "$TMP")" ]]; then rm -rf -- "$TMP"; fi' EXIT
python3 "$PROJECT/src/build_site.py" --db "${KKN_DB:?set KKN_DB}" --out "$TMP"
python3 "$PROJECT/tests/browser/check.py" "$TMP"
python3 "$PROJECT/tests/browser/publiccheck.py" "$TMP"
python3 "$PROJECT/tests/browser/cohort.py" "$TMP"
python3 "$PROJECT/tests/browser/integrity.py" "$TMP"
test -f "$TMP/index.html" && test -f "$TMP/healthz"
find "$TMP" -type d -exec chmod 755 {} +
find "$TMP" -type f -exec chmod 644 {} +
HASH="$(python3 -c "import json;print(json.load(open('$TMP/release.json'))['hash'])")"
DEST="$BASE/releases/$STAMP-$HASH"
[[ "$HASH" =~ ^[0-9a-f]{16}$ && ! -e "$DEST" ]]
mv -T "$TMP" "$DEST"
TMP="$DEST"
ln -sfn "$DEST" "$BASE/.current-new"
mv -Tf "$BASE/.current-new" "$BASE/current"
TMP=""
# simpan 5 rilis terakhir
python3 - "$BASE" <<'PYTHON' || echo "Retensi rilis perlu diperiksa" >&2
import re,sys,shutil
from pathlib import Path
base=Path(sys.argv[1])
releases=sorted((d for d in (base/'releases').iterdir()
    if re.fullmatch(r'[0-9]{8}-[0-9]{6}-[0-9a-f]{16}',d.name)
    and not d.is_symlink() and d.is_dir()),reverse=True)
for d in releases[5:]:
    if d.resolve() != (base/'current').resolve():
        shutil.rmtree(d)
PYTHON
echo "released $DEST hash=$HASH"
