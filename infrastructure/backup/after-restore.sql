-- Run in the Supabase SQL editor after a restore, BEFORE the server starts (docs/backups.md).
--
-- Runs that were open when the backup was made come back open, and the server would carry on with
-- them by itself. They may have finished since, so their actions could happen twice. This cancels
-- them the way the app does: the approval, the waiting step, the run, its last event and the
-- activity record. People can start a run again when they still want it. Safe to run twice.
BEGIN;

CREATE TEMPORARY TABLE open_runs ON COMMIT DROP AS
SELECT id, org_id FROM agent_runs WHERE status IN ('queued', 'running', 'awaiting_approval');

CREATE TEMPORARY TABLE open_approvals ON COMMIT DROP AS
SELECT id, org_id, run_id FROM approvals
WHERE status = 'pending' AND run_id IN (SELECT id FROM open_runs);

UPDATE approvals SET status = 'cancelled', decided_at = now()
WHERE id IN (SELECT id FROM open_approvals);

UPDATE run_steps
SET status = 'skipped', finished_at = now(),
    error = 'The run was cancelled when the service was restored from a backup.'
WHERE status = 'awaiting_approval' AND run_id IN (SELECT id FROM open_runs);

-- A run has at most one pending approval (uq_approvals_one_pending_per_run).
WITH numbered AS (
    UPDATE agent_runs r SET event_seq = r.event_seq + 1
    FROM open_approvals a WHERE r.id = a.run_id
    RETURNING r.org_id, r.id AS run_id, r.event_seq, a.id AS approval_id
)
INSERT INTO run_events (org_id, run_id, seq, type, data)
SELECT org_id, run_id, event_seq, 'approval.decided',
       jsonb_build_object('approval_id', approval_id, 'decision', 'cancelled')
FROM numbered;

WITH cancelled AS (
    UPDATE agent_runs r
    SET status = 'cancelled', finished_at = now(), checkpoint = NULL, event_seq = r.event_seq + 1
    FROM open_runs o WHERE r.id = o.id
    RETURNING r.org_id, r.id AS run_id, r.event_seq
)
INSERT INTO run_events (org_id, run_id, seq, type, data)
SELECT org_id, run_id, event_seq, 'run.cancelled', '{}' FROM cancelled;

INSERT INTO audit_logs (org_id, action, resource_type, resource_id, details)
SELECT org_id, 'approval.cancelled', 'approval', id::text,
       jsonb_build_object('run_id', run_id, 'reason', 'restored_from_backup')
FROM open_approvals
UNION ALL
SELECT org_id, 'run.cancelled', 'run', id::text, jsonb_build_object('reason', 'restored_from_backup')
FROM open_runs;

COMMIT;
