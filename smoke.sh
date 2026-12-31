#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m unittest discover -s tests
(cd engine && python3 -m unittest discover -s tests)
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
(cd engine
 python3 -m radar --db "$root/demo.sqlite" import fixtures/sample.jsonl --fixture
 python3 -m radar --db "$root/demo.sqlite" analyze)
python3 src/build_site.py --db "$root/demo.sqlite" --out "$root/site" --snapshot "$root/domain.sqlite"
python3 tests/browser/check.py "$root/site"
python3 tests/browser/publiccheck.py "$root/site"
python3 tests/browser/integrity.py "$root/site" "$root/domain.sqlite"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["ok"] and d["entries"]==2' "$root/site/healthz"
