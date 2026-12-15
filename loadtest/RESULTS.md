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

## diag (run by the owner, 200 people, 15 min, API 4 processes, worker 12 slots)
65,980 req, 42 failed (0.06%), all dropped connections (status 0); no API errors
pages p50 0.06-0.11 s, p95 0.87-1.1 s; saves p95 reject 1.7 s, start 2.1 s
run wait to start p50 42 s, p95 54 s; 1,455 succeeded, 41 awaiting approval; lost 0, double 0, quota overruns 0
database: every query kind averaged under 4 ms; all queries together ~75 s of database time in 15 min
CPU during load: api 398% (4 processes full), db 191%, worker 152% (12 processes, mostly idle), locust 51%

Why runs waited: at most 4 AI calls at once on the shared key (provider_max_concurrent_calls,
default {"gemini": 4}); with ~2 s replies that is ~2 calls/s, the measured 1.9. Worker slots
waited for it. The load stack now allows 64 for the fake AI; the real value is chosen per
Gemini plan at hosting.
Why the database was busy: each worker step opened a new connection (new process + password
check). Worker tasks now keep a small pool of their own (TASK_POOL_SIZE).

## diag2 (worker fix merged, owner's run, 200 people, 15 min, API 4, worker 12, AI limit 64)
61,671 req, 4 failed (0.01%); pages p95 0.35-0.47 s (p50 0.04-0.08 s); saves p95 reject 0.77 s, start 0.80 s
run wait to start p50 0.14 s, p95 0.91 s (was 42/54 s); run total p50 2.6 s, p95 3.8 s
2,264 succeeded, 30 awaiting approval; lost 0, double 0, quota overruns 0
Note: a leftover load generator from a stopped 2-hour test was still running (its tokens were no
longer valid after the restart, but each request still cost the API a token check). A second
diag2 run straight after measured pages p95 1.3-1.9 s with the same leftover; not used.
run.ps1 now removes leftovers before each test.

## crash (crash.ps1: 60 people, 9 min, API 4, worker 12; database on a volume)
Kills, with SIGKILL: worker at +2 min (back after 20 s), database at +3.5 min (back after 10 s),
API at +5 min (back after 5 s); then up to 10 min for interrupted runs to be recovered.
Requests refused while a part is down are counted as failures (3.5-5%), and speed during the
outages is not a target; what this test checks is the last three lines of its summary.

Runs 1-3 each lost one run, all at the moment the database was killed; each was fixed with a test
that failed first:
1. Crashed mid-run, and the worker could not mark it failed: the heartbeat still took the run off
   the active list, so no sweep looked at it.
2. Same, but while saving the answer (after the heartbeat had ended normally).
   Fix for both: when even marking the run failed is impossible, the worker lists it as active
   again, and the scheduler's sweep takes it over once it goes quiet.
3. The worker could not claim a new run at all, so it stayed queued with its task used up.
   Fix: the task is tried again (15 s, doubling to 5 min, for about a day); a claim is one
   statement, so it can never start a run twice.

Run 4 (all three fixes): 11,541 requests; ready again 3 s after the database crash and 11 s after
the API crash; runs still open 1 s after the load ended: 0.
no run lost (0), no tool call run twice (0), no organization past its quota (0): PASS.
(In run 4 the database kill did not land on a claim, so fix 3 is proven by its tests only.)
