#!/usr/bin/env bash
# Exit (with one line explaining why) as soon as the local queue needs attention:
# a job finished answering, any step failed, the queue finished, or nothing progressed for STALL_MIN minutes.
# Usage: bash harness/watchdog.sh <start_line_of_queue_log>
cd "$(dirname "$0")/.."
LOG=results/queue_local.log
start=${1:-0}
STALL_MIN=${STALL_MIN:-20}
while true; do
  new=$(tail -n +"$((start + 1))" "$LOG" 2>/dev/null | grep -E "answered|FAILED|cannot|queue finished" | head -1)
  if [ -n "$new" ]; then echo "EVENT: $new (queue log line count now $(wc -l < "$LOG"))"; exit 0; fi
  # newest modification time among LLM call logs and the queue log (seconds since epoch)
  newest=$(stat -c %Y results/*/llm_calls.jsonl "$LOG" 2>/dev/null | sort -n | tail -1)
  if [ -n "$newest" ] && [ $(( $(date +%s) - newest )) -gt $(( STALL_MIN * 60 )) ]; then
    echo "STALL: no LLM call or queue activity for ${STALL_MIN} min (queue log lines $(wc -l < "$LOG"))"; exit 0
  fi
  if ! pgrep -f "queue_loca[l]" > /dev/null; then echo "QUEUE NOT RUNNING (log lines $(wc -l < "$LOG"))"; exit 0; fi
  sleep 30
done
