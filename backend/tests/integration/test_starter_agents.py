"""Every starter agent the web app offers is accepted by the real "create agent" endpoint.

`fixtures/starter_agents.json` is what the web app would send. Its own test writes the file
(`npx vitest run starters -u` in `frontend/`) and fails when the two are out of step.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.integration.engine_helpers import ADMIN, DEV, Workspace

STARTERS: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent.parent / "fixtures" / "starter_agents.json").read_text("utf-8")
)
INTEGRATIONS: dict[str, dict[str, Any]] = {
    "http": {"allowed_hosts": ["www.example.com"]},
    "slack": {"allowed_channels": ["C0123456789"]},
}


@pytest.mark.parametrize("starter", STARTERS, ids=lambda starter: str(starter["name"]))
async def test_the_api_accepts_it(workspace: Workspace, starter: dict[str, Any]) -> None:
    made: dict[str, str] = {}
    for provider, config in INTEGRATIONS.items():
        created = await workspace.api.post(
            ADMIN,
            f"{workspace.base}/integrations",
            json={"provider": provider, "name": provider, "config": config},
        )
        assert created.status_code == 201, created.text
        made[provider] = created.json()["id"]
    for tool in starter["config"]["tools"]:
        if "integration_id" in tool["config"]:
            tool["config"]["integration_id"] = made[tool["config"]["integration_id"]]

    response = await workspace.api.post(DEV, f"{workspace.base}/agents", json=starter)
    assert response.status_code == 201, response.text
    tools = response.json()["current_version"]["tools"]
    assert len(tools) == len(starter["config"]["tools"])
    # Whatever can change something outside waits for a person.
    assert all(tool["requires_approval"] for tool in tools if tool["is_sensitive"])
