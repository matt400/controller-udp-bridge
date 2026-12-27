#!/bin/sh
# Tests on Linux (stubs for Windows and the evdev devices): ./tests/run_tests.sh   (from the repo root)   JOBS=N: N CPU-heavy tests at once (default: the CPU count, JOBS=1 = everything one by one)
# COVERAGE=1: run every test under coverage.py (pip install coverage) and print the combined report (+ coverage.xml, htmlcov/)
# Requirements: python3 >= 3.11, pip install evdev ruff mypy (or pyflakes); the window: pip install PySide6-Essentials (offscreen, no Xvfb).
set -u
cd "$(dirname "$0")/.."
T=tests; RX=receiver; TX=sender; CM=common
export PYTHONUNBUFFERED=1      # a failing test prints its last lines: the traceback must come after the output before it, not above it
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"      # the window tests need no display
export PATH="$PWD/$T/fakebin:$PATH"
fail=0
PY=python3
if [ "${COVERAGE:-0}" = 1 ]; then      # settings in pyproject.toml ([tool.coverage.*]); stale data from an earlier run is dropped first
  python3 -m coverage erase && PY="python3 -m coverage run --rcfile=pyproject.toml" || { echo "FAIL  COVERAGE=1 needs coverage (pip install coverage)"; exit 1; }
fi
# Every test is its own process with its own temp dir. Two queues run side by side:
#   heavy (window tests, lint, types): they keep a core busy, so JOBS at once, and niced - the light tests measure time and go first
#   light (all the others): nearly all of their time is waiting, so LIGHT at once
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 1)}"
if [ "$JOBS" -eq 1 ]; then LIGHT=1; else LIGHT=$((JOBS * 3)); fi
OUT=$(mktemp -d)
# The longest ones start first, so none of them is left running alone at the end (only an order: a missing name changes nothing)
SLOW="test_settings_gui test_view_switching_gui test_bt_gui test_gui test_settings_replaced_gui test_settings_hints_gui test_settings_page_gui
      test_selftest test_e2e_pairing test_bt test_e2e_key test_pad_limit_tx test_vpad test_ds4_push test_update_probation"
# run NAME CMD...: queue one test (xargs splits the line: quote an argument with spaces twice); the results print in the order of the calls
run() {
  echo "$1" >> "$OUT/names"
  case "$1" in *_gui|ruff|pyflakes|mypy_*) q=heavy;; *) q=light;; esac
  case " $(echo $SLOW) " in *" $1 "*) q=$q.first;; esac
  printf '%s\n' "$*" >> "$OUT/$q"
}
if command -v ruff >/dev/null 2>&1; then run ruff ruff check --quiet $RX $TX $CM $T      # rules in pyproject.toml
else run pyflakes sh -c "'! python3 -m pyflakes $RX/*.py $TX/*.py $CM/*.py | grep -v \"imported but unused\"'"; fi
# types: the packages import each other by flat name, so each is checked from its own directory (the receiver as on Windows)
if python3 -m mypy --version >/dev/null 2>&1; then      # python3 -m: the same interpreter (and packages) as the tests
  run mypy_receiver sh -c "'cd $RX && python3 -m mypy --config-file ../pyproject.toml --platform win32 --no-error-summary .'"
  run mypy_sender sh -c "'cd $TX && python3 -m mypy --config-file ../pyproject.toml --no-error-summary .'"
else echo "SKIP  mypy (not installed)"; fi
for f in $CM/*.py; do n=$(basename "$f")      # common/ is the one copy: no proto.py / fileio.py / ... in receiver/ or sender/
  if [ -e $RX/$n ] || [ -e $TX/$n ]; then echo "FAIL  $n belongs only in $CM/ (no copies in receiver/ or sender/)"; fail=1; fi; done
# The tests are found by name, so a new file runs without being listed here:
#   test_*_tx.py  -> the sender           test_*_gui.py -> the window (only with PySide6)
#   BOTH below    -> receiver and sender  every other test_*.py -> the receiver
# test_proto_golden.py runs once per side (both import the same proto, from their own sys.path).
BOTH="test_e2e test_e2e_key test_e2e_pairing test_bt"
if python3 -c "import PySide6.QtWidgets, PySide6.QtTest" 2>/dev/null; then gui=1; else gui=0; echo "SKIP  *_gui tests (no PySide6)"; fi
for f in $T/test_*.py; do
  t=$(basename "$f" .py)
  case " $BOTH " in *" $t "*) run $t $PY $f $RX $TX; continue;; esac
  case "$t" in
    *_tx) run $t $PY $f $TX;;
    *_gui) [ $gui -eq 1 ] && run $t $PY $f $RX;;
    *) run $t $PY $f $RX;;
  esac
done
run test_proto_golden_tx $PY $T/test_proto_golden.py $TX
# one job: its own BTLOG (the fake bluetoothctl's call log), output kept in a file per test
cat > "$OUT/one.sh" <<'EOF'
name=$1; shift; res="$OUT/res.$name"
export BTLOG="$(mktemp)"
if out=$(timeout 120 "$@" 2>&1); then printf "OK    %s\n" "$name" > "$res"; printf "%s\n" "$out" | grep "^SKIP" >> "$res"; else printf "FAIL  %s\n%s\n" "$name" "$(printf "%s\n" "$out" | tail -20)" > "$res"; fi
if printf "%s" "$out" | grep -q "^FAIL"; then      # the failed checks by name: they may be far above the last lines
  printf "FAIL  %s (assert)\n%s\n" "$name" "$(printf "%s\n" "$out" | grep "^FAIL" | head -20)" >> "$res"; fi
# an exception that killed a thread or an asyncio task only prints (the exit code stays 0): a hidden race must fail the test
if printf "%s" "$out" | grep -qE "^(Exception in thread |Task exception was never retrieved|Exception in callback |Unhandled exception in )"; then
  printf "FAIL  %s (uncaught exception in a thread or task)\n%s\n" "$name" "$(printf "%s\n" "$out" | grep -A12 -E "^(Exception in thread |Task exception|Exception in callback |Unhandled exception in )" | head -30)" >> "$res"; fi
# PySide6 prints an exception from a slot, timer or event handler and carries on with exit code 0
case "$name" in *_gui) if printf "%s" "$out" | grep -q "^Traceback (most recent call last)"; then
  printf "FAIL  %s (uncaught exception in a Qt slot or event)\n%s\n" "$name" "$(printf "%s\n" "$out" | grep -A12 "^Traceback" | head -30)" >> "$res"; fi;; esac
rm -f "$BTLOG"
EOF
export OUT
# pool QUEUE N CMD...: run a queue, N at once
pool() { q=$OUT/$1; n=$2; shift 2; touch "$q.first" "$q"; cat "$q.first" "$q" | xargs -P "$n" -L 1 "$@" sh "$OUT/one.sh"; }
if [ "$JOBS" -eq 1 ]; then pool light 1 env; pool heavy 1 env
else
  pool light "$LIGHT" env & light=$!
  pool heavy "$JOBS" nice -n 10
  wait "$light"
fi
while read -r name; do
  cat "$OUT/res.$name" 2>/dev/null || { printf 'FAIL  %s (no result)\n' "$name"; fail=1; }
  grep -q '^FAIL' "$OUT/res.$name" 2>/dev/null && fail=1
done < "$OUT/names"
rm -rf "$OUT"
if [ "${COVERAGE:-0}" = 1 ]; then
  python3 -m coverage combine --quiet --rcfile=pyproject.toml && python3 -m coverage report --rcfile=pyproject.toml \
    && python3 -m coverage xml --quiet --rcfile=pyproject.toml && python3 -m coverage html --quiet --rcfile=pyproject.toml || fail=1
fi
[ $fail -eq 0 ] && echo "ALL OK" || { echo "FAILURES"; exit 1; }
