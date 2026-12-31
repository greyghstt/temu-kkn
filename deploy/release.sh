#!/usr/bin/env bash
# Build + rilis atomik Temu KKN. Fail-closed: gagal = rilis lama tetap live.
set -euo pipefail
PROJECT="${PROJECT:-$HOME/projects/grey-kkn-web}"
BASE="${BASE:-/srv/grey-kkn-web}"
PROJECT="$(realpath "$PROJECT")"
BASE="$(realpath -m "$BASE")"
LIVE_PROJECT="$HOME/projects/grey-kkn-web"
LIVE_DB="$HOME/projects/grey-kkn-radar/data/radar.sqlite"
# Only the canonical production checkout may default to the live database.
if [[ "$PROJECT" == "$LIVE_PROJECT" && "$BASE" == /srv/grey-kkn-web ]]; then
    DB="${DB:-$LIVE_DB}"
else
    : "${DB:?Staging requires an explicit disposable -- DB environment variable}"
    [[ "$(realpath "$DB")" != "$(realpath -m "$LIVE_DB")" ]]
fi
DB="$(realpath "$DB")"
[[ -f "$DB" && -r "$DB" ]]
mkdir -p "$BASE/releases"
install -d -m 700 "$BASE/private"
exec 9>"$BASE/.release.lock"; flock -w 30 9 || { echo "build lain berjalan" >&2; exit 75; }
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="$BASE/releases/.tmp-$STAMP"
trap 'if [[ -n "$TMP" && -d "$TMP" && "$TMP" == "$BASE"/releases/* && "$(readlink -f "$BASE/current" || true)" != "$(readlink -f "$TMP")" ]]; then rm -rf -- "$TMP"; fi' EXIT
SNAP="$BASE/private/.tmp-$STAMP.sqlite"
trap 'if [[ -n "$TMP" && -d "$TMP" && "$TMP" == "$BASE"/releases/* && "$(readlink -f "$BASE/current" || true)" != "$(readlink -f "$TMP")" ]]; then rm -rf -- "$TMP"; fi; rm -f -- "$SNAP"' EXIT
# Cheap offline regression gate before spending time building or publishing.
NODE_BIN="${NODE_BIN:-$(command -v node || true)}"
if [[ -z "$NODE_BIN" ]]; then
    NODE_BIN="$(ls -1 "$HOME"/.nvm/versions/node/*/bin/node 2>/dev/null | sort -V | tail -1 || true)"
fi
if [[ -z "$NODE_BIN" || ! -x "$NODE_BIN" ]]; then
    echo "Node.js diperlukan untuk gate predikat filter" >&2
    exit 1
fi
(cd "$PROJECT" && python3 -B -m unittest discover -s tests && "$NODE_BIN" tests/filter_logic.cjs)
python3 "$PROJECT/src/build_site.py" --db "$DB" --out "$TMP" --snapshot "$SNAP"
python3 - "$SNAP" <<'PYTHON'
import sqlite3, sys
from pathlib import Path
p = Path(sys.argv[1])
assert p.stat().st_mode & 0o077 == 0
with sqlite3.connect(p.as_uri() + "?mode=ro", uri=True) as db:
    assert db.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    assert not db.execute("PRAGMA foreign_key_check").fetchall()
PYTHON
python3 "$PROJECT/tests/browser/check.py" "$TMP"
python3 "$PROJECT/tests/browser/publiccheck.py" "$TMP"
python3 "$PROJECT/tests/browser/cohort.py" "$TMP"
python3 "$PROJECT/tests/browser/integrity.py" "$TMP" "$SNAP"
test -f "$TMP/index.html" && test -f "$TMP/healthz"
find "$TMP" -type d -exec chmod 755 {} +
find "$TMP" -type f -exec chmod 644 {} +
HASH="$(python3 -c "import json;print(json.load(open('$TMP/release.json'))['hash'])")"
DEST="$BASE/releases/$STAMP-$HASH"
[[ "$HASH" =~ ^[0-9a-f]{16}$ && ! -e "$DEST" ]]
mv -T "$TMP" "$DEST"
TMP="$DEST"
mv -T "$SNAP" "$BASE/private/$STAMP-$HASH.sqlite"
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
        (base / "private" / (d.name + ".sqlite")).unlink(missing_ok=True)
PYTHON
echo "released $DEST hash=$HASH"
