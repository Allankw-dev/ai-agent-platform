"""Simulated businesses using Ackgate: each has an owner, an admin and two developers.

Each person signs in, joins their business by invitation (the owner creates it), then keeps doing
what people do: open the Overview, look at runs, try the agent and follow the run to its end, and,
for owners and admins, answer what is waiting. One run in five asks to post in Slack; those are
rejected, so nothing is ever sent outside. Every tenth business has a tight daily quota, so the
quota is tested under load too. Besides Locust's own numbers it records:
  RUN wait to start   created -> started, from the server's own timestamps
  RUN total           created -> finished (or paused for approval)
"""

import itertools
import os
import random
import uuid
from datetime import datetime
from typing import Any

import gevent
import requests
from locust import HttpUser, between, events, task

FAKES = os.environ.get("FAKES_URL", "http://fakes:9999")
PEOPLE = 4  # per business: owner, admin, developer, developer
ROLES = ["owner", "admin", "developer", "developer"]
CHANNEL = "C0LOADTEST1"
FOLLOW_SECONDS = 180
BUSINESSES: dict[int, dict[str, Any]] = {}
NUMBERS = itertools.count()
ENDED = {"succeeded", "failed", "cancelled", "awaiting_approval"}


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class Person(HttpUser):
    wait_time = between(5, 15)

    def on_start(self) -> None:
        number = next(NUMBERS)
        self.business, slot = divmod(number, PEOPLE)
        self.role = ROLES[slot]
        self.email = f"person{number}@load{self.business}.example.com"
        token = requests.get(f"{FAKES}/token", params={"email": self.email}, timeout=10).json()
        self.client.headers["Authorization"] = f"Bearer {token['token']}"
        if slot == 0:
            self._open_business()
        else:
            self._join()
        info = BUSINESSES[self.business]
        self.org, self.agent = info["org"], info["agent"]
        self.base = f"/api/v1/organizations/{self.org}"

    def _post(self, path: str, body: dict[str, Any], name: str, **kw: Any) -> dict[str, Any]:
        response = self.client.post(path, json=body, name=name, **kw)
        response.raise_for_status()
        return dict(response.json())

    def _open_business(self) -> None:
        tight = self.business % 10 == 9
        org = self._post("/api/v1/organizations", {"name": f"Load business {self.business}"},
                         "setup: create organization")
        base = f"/api/v1/organizations/{org['id']}"
        self.client.put(f"{base}/limits", name="setup: limits", json={
            "max_concurrent_runs": 50,
            "daily_token_quota": 30_000 if tight else 2_000_000_000,
        }).raise_for_status()
        slack = self._post(f"{base}/integrations", {
            "provider": "slack", "name": "Team Slack",
            "config": {"allowed_channels": [CHANNEL]}, "secret": "xoxb-load-test-not-a-real-token",
        }, "setup: connection")
        agent = self._post(f"{base}/agents", {"name": "Daily sales", "config": {
            "provider": "gemini", "model": "gemini-load-test",
            "system_instructions": "Report today's sales. Ask before posting anywhere.",
            "tools": [{"tool_key": "slack.send_message", "config": {"integration_id": slack["id"]}}],
            "limits": {"max_total_tokens": 2_000 if tight else 50_000},
        }}, "setup: agent")
        invites = {}
        for slot in range(1, PEOPLE):
            email = f"person{self.business * PEOPLE + slot}@load{self.business}.example.com"
            made = self._post(f"{base}/invitations", {"email": email, "role": ROLES[slot]},
                              "setup: invite")
            invites[email] = made["invite_url"].rstrip("/").rsplit("/", 1)[-1]
        BUSINESSES[self.business] = {"org": org["id"], "agent": agent["id"], "invites": invites,
                                     "tight": tight}

    def _join(self) -> None:
        for _ in range(240):
            if self.business in BUSINESSES:
                break
            gevent.sleep(0.5)
        token = BUSINESSES[self.business]["invites"][self.email]
        self._post("/api/v1/invitations/accept", {"token": token}, "setup: accept invitation")

    # ---------- what people do ----------

    @task(6)
    def overview(self) -> None:
        get = self.client.get
        get(self.base, name="GET organization")
        get(f"{self.base}/setup", name="GET setup")
        get(f"{self.base}/runs", params={"limit": 5}, name="GET runs (latest 5)")
        get(f"{self.base}/agents", params={"limit": 6}, name="GET agents")
        get(f"{self.base}/approvals", params={"status": "pending", "limit": 5},
            name="GET approvals waiting")
        get(f"{self.base}/usage", params={"days": 1}, name="GET usage today")

    @task(3)
    def runs_page(self) -> None:
        page = self.client.get(f"{self.base}/runs", params={"limit": 20}, name="GET runs page")
        items = page.json().get("items", []) if page.ok else []
        if items:
            self.client.get(f"{self.base}/runs/{random.choice(items)['id']}", name="GET run")

    @task(2)
    def try_agent(self) -> None:
        ask = random.random() < 0.2
        message = ("[ask] Post today's sales in Slack." if ask else "What were today's sales?")
        with self.client.post(
            f"{self.base}/agents/{self.agent}/runs", json={"message": message},
            headers={"Idempotency-Key": str(uuid.uuid4())}, name="POST start run",
            catch_response=True,
        ) as response:
            if response.status_code == 429 and BUSINESSES[self.business]["tight"]:
                response.success()  # the tight quota doing its job; counted separately
                events.request.fire(request_type="RUN", name="refused: daily quota reached",
                                    response_time=0, response_length=0, exception=None, context={})
                return
            if response.status_code != 201:
                response.failure(f"{response.status_code} {response.text[:120]}")
                return
            run = response.json()
        self._follow(run["id"])

    def _follow(self, run_id: str) -> None:
        for _ in range(FOLLOW_SECONDS // 2):
            gevent.sleep(2)
            response = self.client.get(f"{self.base}/runs/{run_id}", name="GET run (following)")
            if not response.ok:
                continue
            run = response.json()
            if run["status"] in ENDED:
                self._record(run)
                return
        events.request.fire(request_type="RUN", name="total", response_time=FOLLOW_SECONDS * 1000,
                            response_length=0, context={},
                            exception=Exception(f"not finished in {FOLLOW_SECONDS}s"))

    def _record(self, run: dict[str, Any]) -> None:
        created = _time(run["created_at"])
        if run.get("started_at"):
            wait = (_time(run["started_at"]) - created).total_seconds() * 1000
            events.request.fire(request_type="RUN", name="wait to start", response_time=wait,
                                response_length=0, exception=None, context={})
        end = run.get("finished_at") or run.get("updated_at")
        failed = Exception(f"run {run['status']}: {run.get('error')}") if (
            run["status"] == "failed") else None
        if end:
            events.request.fire(request_type="RUN", name=f"total ({run['status']})",
                                response_time=(_time(end) - created).total_seconds() * 1000,
                                response_length=0, exception=failed, context={})

    @task(2)
    def answer_waiting(self) -> None:
        if self.role not in ("owner", "admin"):
            return
        page = self.client.get(f"{self.base}/approvals", params={"status": "pending", "limit": 5},
                               name="GET approvals waiting")
        items = page.json().get("items", []) if page.ok else []
        if items:
            # Owner and admin may answer the same approval at once: the second gets 409, correctly.
            with self.client.post(f"{self.base}/approvals/{items[0]['id']}/reject",
                                  json={"note": "Not today."}, name="POST reject",
                                  catch_response=True) as answer:
                if answer.status_code == 409:
                    answer.success()
