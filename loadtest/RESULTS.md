## steady (1st, original code) 200 users, 30 min, API 2 procs, worker conc 4
19,437 req, 10,919 failed (56%), p95 30 s; collapse after ~2 min: QueuePool TimeoutError (nested connection deadlock)
integrity: 245 succeeded, 16 awaiting, lost 0, double 0, Slack sent 0, quota overruns 0

## steady2 (fix 1: side pool), same settings, 13:08-13:45
72,046 req, 40 failed (0.056%) all ConnectionResetError/status 0 (keep-alive race; no API errors logged)
reads p95: agents 3.9 s, approvals 4.3, org 4.1, run 4.9, run(follow) 4.4, runs5 4.8, runs page 5.0, setup 4.1, usage 4.6
saves p95: reject 7.0 s, start run 7.7 s
RUN wait to start p50 33 s p95 45 s; total p50 35 s p95 48 s
runs: 2135 succeeded, 48 awaiting approval; lost 0; double 0; Slack sent 0; approvals 398 rejected 48 pending
quota overruns 0; tight orgs 28,400-28,800 of 30,000; 88 refused at quota (429, by design)
fakes: 2602 model calls, 446 tool calls, 21 injected errors; runs taken over 0; why failed: none
CPU during: api 207% (2 procs saturated), worker 113%, db 138%
profile (api proc, 40 s): tidy-up ~15% (sweep+reap side sessions), connect ~5% (pool churn, size 5)

## steady3 (fix 1 + fix 2: tidy-up only when due, pool 10+10), same settings
100,213 req, 45 failed (0.045%): 44 resets/status 0, 1 x 409 on reject (two managers, same approval: correct answer, test counted it)
reads p50 0.74-0.93 s, p95 2.1-2.6 s (was 3.9-5.0); saves p95 reject 3.3 s, start 4.3 s (was 7.0/7.7)
run polls 43,400 of 100,213 (runs wait longer, so each run is polled more): wait to start p50 64 s p95 80 s
runs 2199 succeeded, 33 awaiting; lost 0; double 0; Slack 0; quota overruns 0; tight 28,020-28,560 of 30,000; 119 refused at quota
fakes: 2692 calls, 451 tool calls, 42 injected errors
CPU at 10 min: api 206%, worker 59%, db 109%
