#!/bin/bash
set -eu
python3 tests/browser/start-local.py "$1" 24884 & server=$!
trap 'kill "$server"' EXIT
sleep .4
node tests/browser/next.cjs http://127.0.0.1:24884

node tests/browser/filter_quality.cjs http://127.0.0.1:24884

node tests/browser/contacts.cjs http://127.0.0.1:24884
