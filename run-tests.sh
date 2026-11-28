#!/data/data/com.termux/files/usr/bin/bash
# Tests the logic that does not need a phone screen (filters, limits, protocol, network code).
# Needs kotlinc and python (pkg install python).
set -euo pipefail
cd "$(dirname "$0")"
PY="$(command -v python3 || command -v python)" || { echo "pkg install python"; exit 1; }
OUT="$(mktemp -d)"
SERVER=""
trap '[ -n "$SERVER" ] && kill "$SERVER" 2>/dev/null; rm -rf "$OUT"' EXIT
kotlinc -include-runtime -d "$OUT/tests.jar" app/src/com/lzy/assistant/core/*.kt tests/CoreTests.kt
"$PY" tests/fake_server.py > "$OUT/port" &
SERVER=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$OUT/port" ] && break; sleep 0.5; done
java -cp "$OUT/tests.jar" CoreTestsKt "http://127.0.0.1:$(cat "$OUT/port")"

echo "==> Simulated auto reply flow (fake Android classes, no phone)"
A=app/src/com/lzy/assistant
{
    echo 'package com.lzy.assistant'
    echo 'object R { object string {'
    i=0
    for name in $(sed -n 's/.*<string name="\([a-z_]*\)".*/\1/p' app/res/values/strings.xml); do
        i=$((i + 1)); echo "const val $name = $i"
    done
    echo '} }'
} > "$OUT/R.kt"
kotlinc -include-runtime -d "$OUT/sim.jar" $A/core/*.kt $A/Settings.kt $A/ReplyEngine.kt $A/ReplyListenerService.kt \
    tests/sim/*.kt "$OUT/R.kt"
java -cp "$OUT/sim.jar" SimTestsKt

echo "==> Relay server"
"$PY" backend/test_server.py
