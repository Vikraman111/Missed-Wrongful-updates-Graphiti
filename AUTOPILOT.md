# Autopilot state (owner away; authorized 2026-10-05 01:43 IST)

## Rules from the owner
- Post a status update in chat **at least every 25 minutes** (ticker: background `sleep`, re-armed every wake).
- **Hard cap: 30 hours** → stop all work by **2026-10-06 07:43 IST**.
- Local laptop + free Kaggle only. **No paid API, no GitHub/PRs, no publishing.**
- Scope: everything needed **up to LongMemEval being run fully**. Do NOT do optional items (4th fix, LongMemEval kill-counting, Mem0, code tidy, paper drafting). If done early, **stop; do not overdo**.
- At the end: write an in-depth **handover.md**, post a chat summary (state, alignment with the paper, whether results are publishable), then **shut the laptop down** (scheduled with a delay so the final message is delivered; CanPowerOff = yes).
- Start LongMemEval runs as soon as the build + pilot are done and a GPU is free (no need to wait for 5 AM).
- Before shutdown: make sure everything needed is stored (results/, notes.md, decision.md, handover.md, RUNLOG.md); shutdown no later than the 30 h cap.
- Answer side questions in chat only; log research findings/decisions in notes.md / decision.md.

## Plan / checklist
- [ ] A. Kaggle batch2 analysis (expected ~04:15): ours 14B vs PR #1729 14B vs base 14B; tie-break test (kg_ours_kepttime_8b_6k vs abl_kepttime_8b_6k); repeats (kg_ours_8b_6k, kg_fix1729_8b_6k_r2).
- [ ] B. LongMemEval knowledge-update (oracle split, 78 questions, user messages only, real session dates, local judge):
  - [ ] B1 build harness (lme_build.py, lme_answer.py, judge with LongMemEval's official prompt via local model)
  - [ ] B2 pilot (3 questions) on the laptop
  - [ ] B3 full runs: laptop = as-is + our fix (sequential); Kaggle = PR #1729 (+ our-fix 14B repeat on the other GPU) after batch2 finishes
  - [ ] B4 judge all three with the same local judge; analyse
- [ ] C. Must-have repeat: our fix on 14B (Kaggle, alongside B3).
- [ ] D. Statistics (Wilson CIs, paired McNemar) + figures for the main comparisons.
- [ ] E. handover.md + chat summary + scheduled shutdown; stop the sleep blocker.

## Log (newest last)
- 01:43 autopilot started; old cron jobs removed; 30 h sleep blocker started.
- 01:47 owner: start LME runs as soon as ready; guarantee shutdown within 30 h after storing everything.
