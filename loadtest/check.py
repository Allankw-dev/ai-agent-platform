"""After a load test: was anything lost, done twice, or let past a limit? Reads only.

Run inside the load stack once Locust has stopped and the queue has drained:
    docker compose -f loadtest/compose.yml exec api python /loadtest/check.py
"""

import json
import os

from sqlalchemy import create_engine, text

QUERIES = {
    "runs by status": """
        SELECT status::text, count(*) FROM agent_runs GROUP BY 1 ORDER BY 1""",
    "lost: still queued or running": """
        SELECT count(*) FROM agent_runs WHERE status::text IN ('queued', 'running')""",
    "tool calls run more than once": """
        SELECT count(*) FROM (SELECT run_id, call_key FROM run_steps WHERE call_key IS NOT NULL
        GROUP BY 1, 2 HAVING count(*) > 1) d""",
    "Slack messages sent (all were rejected, so 0)": """
        SELECT count(*) FROM run_steps WHERE tool_key = 'slack.send_message'
        AND status::text = 'succeeded'""",
    "approvals by status": """
        SELECT status::text, count(*) FROM approvals GROUP BY 1 ORDER BY 1""",
    "organizations past their daily token quota": """
        SELECT count(*) FROM (SELECT r.org_id FROM agent_runs r JOIN org_limits l USING (org_id)
        WHERE r.created_at >= date_trunc('day', now())
        GROUP BY r.org_id, l.daily_token_quota
        HAVING sum(r.input_tokens + r.output_tokens) > l.daily_token_quota) o""",
    "tight-quota organizations: tokens used of 30,000": """
        SELECT o.name, sum(r.input_tokens + r.output_tokens) FROM agent_runs r
        JOIN org_limits l USING (org_id) JOIN organizations o ON o.id = r.org_id
        WHERE l.daily_token_quota = 30000 GROUP BY 1 ORDER BY 1""",
    "why runs failed": """
        SELECT left(coalesce(error, '?'), 100), count(*) FROM agent_runs
        WHERE status::text = 'failed' GROUP BY 1 ORDER BY 2 DESC LIMIT 10""",
    "runs taken over by another worker": """
        SELECT count(*) FROM agent_runs WHERE attempt > 1""",
}


def main() -> None:
    engine = create_engine(os.environ["MIGRATION_DATABASE_URL"])
    report = {}
    with engine.connect() as conn:
        for name, sql in QUERIES.items():
            rows = conn.execute(text(sql)).all()
            report[name] = rows[0][0] if len(rows) == 1 and len(rows[0]) == 1 else [
                list(map(str, r)) for r in rows]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
