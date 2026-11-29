#!/usr/bin/env bash
# Runs the backend verification suite and prints a summary.
# Every step runs even if an earlier one fails; exit code is non-zero if any step failed.
set -u

REPO_ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
BACKEND="$REPO_ROOT/backend"
PY="$BACKEND/.venv/bin/python"
STAMP="$(date +%Y%m%d-%H%M%S)"
RAW="$BACKEND/docs/test-reports/raw/$STAMP"
mkdir -p "$RAW"
cd "$BACKEND" || exit 2

declare -a NAMES=() RESULTS=()
run_step() {  # run_step <name> <command...>
  local name="$1"; shift
  local start end
  start=$(date +%s%N)
  "$@" >"$RAW/$name.log" 2>&1
  local rc=$?
  end=$(date +%s%N)
  NAMES+=("$name")
  RESULTS+=("$([ $rc -eq 0 ] && echo PASS || echo "FAIL(rc=$rc)") $(( (end - start) / 1000000 ))ms")
  return 0
}

# Test DB URL comes from backend/.env (YOGA_TEST_DATABASE_URL)
TEST_DB_URL="$(grep -E '^YOGA_TEST_DATABASE_URL=' .env | cut -d= -f2-)"

run_step compile "$PY" -m compileall -q src tests migrations
run_step imports "$PY" -c "import src.app, src.database.models, src.ingestion; print('ok')"
run_step pytest "$PY" -m pytest -q -rA --junitxml="$RAW/junit.xml"
run_step migrations bash -c "
  '$BACKEND/.venv/bin/alembic' -x db_url='$TEST_DB_URL' upgrade head &&
  '$BACKEND/.venv/bin/alembic' -x db_url='$TEST_DB_URL' downgrade base &&
  '$BACKEND/.venv/bin/alembic' -x db_url='$TEST_DB_URL' upgrade head"
run_step drift "$BACKEND/.venv/bin/alembic" -x db_url="$TEST_DB_URL" check

boot() {
  local port
  port=$("$PY" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])")
  YOGA_DATABASE_URL="$TEST_DB_URL" "$BACKEND/.venv/bin/uvicorn" main:app --workers 1 --port "$port" \
    >"$RAW/uvicorn.log" 2>&1 &
  local pid=$!
  local ok=1
  for _ in $(seq 1 20); do
    if curl -sf "http://127.0.0.1:$port/api/v1/health/ready"; then ok=0; break; fi
    sleep 0.5
  done
  kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
  return $ok
}
run_step boot boot

# Pytest counts from the junit file
PYTEST_COUNTS="$("$PY" - "$RAW/junit.xml" <<'EOF' 2>/dev/null
import sys, xml.etree.ElementTree as ET
try:
    r = ET.parse(sys.argv[1]).getroot()
    s = r if r.tag == "testsuite" else r.find("testsuite")
    t, f, e, sk = (int(s.get(k, 0)) for k in ("tests", "failures", "errors", "skipped"))
    print(f"{t - f - e - sk} passed, {f} failed, {e} errors, {sk} skipped")
except Exception as exc:
    print(f"unavailable ({exc})")
EOF
)"

# Keep only the 5 most recent raw runs
ls -1dt "$BACKEND/docs/test-reports/raw"/*/ 2>/dev/null | tail -n +6 | xargs -r rm -rf

echo "=== TEST SUMMARY ($STAMP) ==="
echo "commit: $(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null)$(git -C "$REPO_ROOT" diff --quiet HEAD -- backend 2>/dev/null || echo ' + uncommitted changes')"
FAILED=0
for i in "${!NAMES[@]}"; do
  printf '%-11s %s\n' "${NAMES[$i]}" "${RESULTS[$i]}"
  [[ "${RESULTS[$i]}" == FAIL* ]] && FAILED=1
done
echo "pytest:     $PYTEST_COUNTS"
echo "raw logs:   $RAW"
exit $FAILED
