#!/usr/bin/env bash
# Held-out confirmation of our fix (decision D27): graph metrics only (no QA on this set). Safe to re-run: finished steps are skipped and an
# interrupted build is resumed. A failed step is logged and the queue moves on.
# Sleep is blocked for the whole queue by the systemd-inhibit wrapper in the launch command:
#   systemd-inhibit --what=sleep:idle:handle-lid-switch --who=graphiti-study --why=queue \
#       bash harness/queue_local.sh >> results/queue_local.log 2>&1
set -u
cd "$(dirname "$0")/.."
export SEMAPHORE_LIMIT=4 GRAPHITI_TELEMETRY_ENABLED=false PYTHONWARNINGS=ignore

log() { echo "[$(date '+%F %T')] $*"; }

build() {  # build <run_id> <venv> <patch> [extra run_build args...]
  local run=$1 venv=$2 patch=$3; shift 3
  if [ -f "results/$run/edges.json" ]; then log "skip build $run (done)"; return 0; fi
  local resume=""; [ -f "results/$run/episodes.jsonl" ] && resume="--resume"
  log "build $run (venv=$venv patch=$patch $* $resume)"
  mkdir -p "results/$run"
  GRAPHITI_PATCH=$patch "$venv/bin/python" harness/run_build.py --run-id "$run" "$@" $resume \
    >> "results/$run/build.log" 2>&1 || { log "FAILED build $run"; return 1; }
  log "built $run: $(tail -1 results/$run/build.log)"
}

score() {
  [ -f "results/$1/edges.json" ] || { log "cannot score $1 (no edges.json)"; return 1; }
  .venv/bin/python harness/score.py "results/$1" > "results/$1/score.log" 2>&1 \
    && log "scored $1" || log "FAILED score $1"
}

answer() {
  if [ -f "results/$1/answers/answers.json" ] && [ "$1" != test40_8b ]; then log "skip answer $1 (done)"; return 0; fi
  [ -f "results/$1/edges.json" ] || { log "cannot answer $1 (no edges.json)"; return 1; }
  .venv/bin/python harness/answer.py "results/$1" > "results/$1/answer.log" 2>&1 \
    && log "answered $1" || log "FAILED answer $1"
}

job() { build "$@" && score "$1" && answer "$1"; }

hjob() {   # build + score against the held-out answer key; the held-out set has no aligned questions
  build "$@" && { .venv/bin/python harness/score.py "results/$1" --source factconsolidation_heldout \
      > "results/$1/score.log" 2>&1 && log "scored $1" || log "FAILED score $1"; }
}
log "=== heldout queue start"
hjob heldout_base_8b    .venv        none   --source factconsolidation_heldout
hjob heldout_fix1729_8b .venv-pr1729 pr1729 --source factconsolidation_heldout
hjob heldout_ours_8b    .venv-ours   ours   --source factconsolidation_heldout
log "=== heldout queue finished"
