"""Everything the audit log records has words on the Activity page.

The web app writes `fixtures/activity_actions.json` from its own list of sentences (run
`npx vitest run activity -u` in `frontend/`). A new audit action fails here until it has one.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTION = re.compile(
    r'"((?:agent|api_key|approval|approval_settings|credential|deployment'
    r'|integration|invitation|member|org|organization|run|schedule|webhook)\.[a-z_]+)"'
)
# Text of the same shape that is not an audit action.
NOT_ACTIONS: set[str] = set()


def recorded_actions() -> set[str]:
    """Every action named in a module that writes to the audit log."""
    found = {"approval.approved", "approval.rejected"}  # built from the decision
    for path in (ROOT / "app").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "audit.record(" in source:
            # Names given to the log and to structlog look alike: skip the second.
            source = re.sub(r"log\.\w+\(\s*\"[^\"]+\"", "", source)
            found |= set(ACTION.findall(source))
    return found - NOT_ACTIONS


def test_every_recorded_action_has_words() -> None:
    fixture = ROOT / "tests" / "fixtures" / "activity_actions.json"
    assert recorded_actions() == set(json.loads(fixture.read_text(encoding="utf-8")))
