"""Follows docs/self-hosting.md from an empty computer to a lost and restored server.

    python infrastructure/self-host/test.py

Needs Docker and Python 3.10 or newer, nothing else. CI runs it. It uses a project name of its own
and removes what it made. It stops where a real installation exists: it would use the same .env and
images. `--keep` leaves the result running, to look at in a browser.
"""

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
BACKUPS = HERE / "backups"
PORT = os.environ.get("TEST_PORT", "8180")
MAIL_PORT = os.environ.get("TEST_MAIL_PORT", "8125")
SITE = f"http://localhost:{PORT}"
MAIL = f"http://localhost:{MAIL_PORT}"
ENV = os.environ | {
    "COMPOSE_PROJECT_NAME": "ackgate-selftest",
    "MAIL_PORT": MAIL_PORT,
    "MSYS_NO_PATHCONV": "1",  # Git Bash on Windows: leave container paths alone
}
# By its full path: on Windows a bare "bash" is WSL's, where Docker may be missing.
BASH = shutil.which("bash") or "bash"
PASSWORD = "correct-horse-battery"
failures: list[str] = []


def check(name: str, passed: bool, detail: object = "") -> None:
    print(f"{'ok   ' if passed else 'FAIL '} {name}", flush=True)
    if not passed:
        failures.append(name)
        print(f"      {str(detail)[:800]}", flush=True)


def run(*command: str, stdin: str | None = None, **extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=HERE, env=ENV | extra, input=stdin, text=True, encoding="utf-8",
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )  # fmt: skip


def compose(*arguments: str, stdin: str | None = None, **extra: str) -> str:
    result = run("docker", "compose", *arguments, stdin=stdin, **extra)
    if result.returncode != 0:
        raise SystemExit(f"docker compose {' '.join(arguments)} failed:\n{result.stdout[-3000:]}")
    return result.stdout


def sql(text: str) -> str:
    psql = ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-U", "postgres"]
    return compose("exec", "-T", "db", *psql, stdin=text).strip()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: object) -> None:  # type: ignore[override]
        return None


opener = urllib.request.build_opener(NoRedirect)


def http(
    method: str, url: str, body: object = None, token: str | None = None, **headers: str
) -> tuple[int, str, dict[str, str]]:
    headers |= {"apikey": "self-hosted", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data, headers, method=method)
    try:
        with opener.open(request, timeout=20) as response:
            return response.status, response.read().decode(), dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(), dict(error.headers)
    except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
        return 0, str(error), {}


def wait_until_ready() -> None:
    for _ in range(90):
        api, web = http("GET", f"{SITE}/api/v1/health/ready")[0], http("GET", SITE)[0]
        if (api, web) == (200, 200):
            return
        time.sleep(1)
    raise SystemExit(f"It did not start:\n{run('docker', 'compose', 'logs', '--tail=40').stdout}")


def sign_up(email: str, back_to: str) -> tuple[int, str, str]:
    """What the register form does (the PKCE flow). Returns the status, the answer, the verifier."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    status, text, _ = http(
        "POST",
        f"{SITE}/auth/v1/signup?redirect_to={urllib.parse.quote(back_to, safe='')}",
        {
            "email": email,
            "password": PASSWORD,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "s256",
        },
    )
    return status, text, verifier


def link_in_mail(email: str) -> str:
    for _ in range(20):
        query = urllib.parse.quote(f"to:{email}")
        found = json.loads(http("GET", f"{MAIL}/api/v1/search?query={query}")[1])["messages"]
        if found:
            message = json.loads(http("GET", f"{MAIL}/api/v1/message/{found[0]['ID']}")[1])
            match = re.search(r'href="([^"]+)"', message["HTML"])
            return match[1].replace("&amp;", "&") if match else ""
        time.sleep(0.5)
    return ""


def sign_in(email: str) -> tuple[int, dict[str, object]]:
    status, text, _ = http(
        "POST", f"{SITE}/auth/v1/token?grant_type=password", {"email": email, "password": PASSWORD}
    )
    return status, json.loads(text)


def new_person(email: str) -> str:
    """Registers, follows the link in the mail and returns the access token."""
    _, _, verifier = sign_up(email, f"{SITE}/auth/callback?next=%2Fdashboard")
    _, _, headers = http("GET", link_in_mail(email))
    target = urllib.parse.urlsplit(headers.get("Location", ""))
    code = urllib.parse.parse_qs(target.query).get("code", [""])[0]
    url = f"{SITE}/auth/v1/token?grant_type=pkce"
    answer = http("POST", url, {"auth_code": code, "code_verifier": verifier})
    return str(json.loads(answer[1]).get("access_token", ""))


def test_setup() -> None:
    bad = run(BASH, "setup.sh", "http://ackgate.example.com")
    check("An address without https is refused", bad.returncode != 0 and not ENV_FILE.exists())
    made = run(BASH, "setup.sh", SITE)
    check("setup.sh makes the settings", made.returncode == 0 and ENV_FILE.exists(), made.stdout)
    before = ENV_FILE.read_text()
    again = run(BASH, "setup.sh", SITE)
    kept = ENV_FILE.read_text() == before
    check("and never replaces them", again.returncode != 0 and kept, again.stdout)
    no_mail = run("docker", "compose", "config", "--quiet", SMTP_HOST="")
    check("Without a mail server it says so", "mail server" in no_mail.stdout, no_mail.stdout)


def test_outside() -> None:
    status, page, headers = http("GET", SITE)
    policy = headers.get("Content-Security-Policy", "")
    check("The website opens", status == 200 and "Ackgate" in page, status)
    check("It talks only to this server", f"connect-src 'self' {SITE};" in policy, policy)
    for path in ("/auth/v1/admin/users", "/api/docs", "/api/openapi.json"):
        check(f"{path} is closed", http("GET", f"{SITE}{path}")[0] == 404)
    ports = compose("ps", "--format", "{{.Service}} {{.Ports}}")
    published = {line.split()[0] for line in ports.splitlines() if "->" in line}
    check("Only the proxy and the test mailbox have a port", published == {"proxy", "mail"}, ports)


def test_people() -> str:
    status, text, _ = sign_up("ada@example.com", f"{SITE}/auth/callback?next=%2Fdashboard")
    check("Registering works", status == 200 and "access_token" not in text, text)
    status, answer = sign_in("ada@example.com")
    unconfirmed = answer.get("error_code") == "email_not_confirmed"
    check("but nobody gets in before confirming", status == 400 and unconfirmed, answer)
    link = link_in_mail("ada@example.com")
    check("The mail links to this server", link.startswith(f"{SITE}/auth/v1/verify?"), link)
    status, _, headers = http("GET", link)
    target = headers.get("Location", "")
    check("The link leads back to the website", target.startswith(f"{SITE}/auth/callback?"), target)
    status, answer = sign_in("ada@example.com")
    token = str(answer.get("access_token"))
    check("and then signing in works", status == 200, answer)

    sign_up("eve@example.com", "https://evil.example/steal")
    target = http("GET", link_in_mail("eve@example.com"))[2].get("Location", "")
    check("A link cannot lead to another site", target.startswith(SITE), target)

    status, text, _ = http("GET", f"{SITE}/api/v1/auth/me", token=token)
    check("The API knows the person", status == 200 and "ada@example.com" in text, text)
    status, text, _ = http("GET", f"{SITE}/api/v1/auth/me", token=token[:-6] + "AAAAAA")
    check("and refuses a changed token", status == 401, text)
    return token


def test_work(token: str) -> None:
    organizations = f"{SITE}/api/v1/organizations"
    body = {"name": "Duka Ltd", "slug": "duka"}
    status, text, _ = http("POST", organizations, body, token)
    check("An organization can be made", status == 201, text)
    invitations = f"{organizations}/{json.loads(text)['id']}/invitations"
    invited = {"email": "bob@example.com", "role": "member"}
    status, text, _ = http("POST", invitations, invited, token)
    link = json.loads(text).get("invite_url", "")
    check("An invitation links to this server", link.startswith(f"{SITE}/invite/"), text)
    accept = {"token": link.rsplit("/", 1)[-1]}
    bob = new_person("bob@example.com")
    status, text, _ = http("POST", f"{SITE}/api/v1/invitations/accept", accept, bob)
    check("The invited person can join", status == 200, text)
    ping = ["celery", "-A", "app.workers.celery_app", "inspect", "ping", "--timeout", "10"]
    answer = run("docker", "compose", "exec", "-T", "worker", *ping).stdout
    check("The worker is listening", "pong" in answer, answer)
    problems = sql((HERE / "../supabase/check.sql").read_text(encoding="utf-8"))
    check("The database protects every organization (check.sql)", problems == "", problems)


def test_lost_server(token: str) -> None:
    """A backup, a deleted account, then a server that is gone: the steps of the guide."""
    made = compose("run", "--rm", "backup")
    names = re.findall(r"ackgate-\w+\.dump\.gpg", made)
    check("A backup is made", len(names) == 1, made)
    drill = compose("run", "--rm", "backup", "bash", "/infrastructure/backup/drill.sh", f"/backups/{names[0]}")
    check("and can be restored", "PASSED" in drill, drill)

    bob = str(sign_in("bob@example.com")[1]["access_token"])
    status, text, _ = http("DELETE", f"{SITE}/api/v1/auth/me", {"confirm_email": "bob@example.com"}, bob)
    gone = sql("SELECT count(*) FROM auth.users WHERE email = 'bob@example.com'") == "0"
    check("Deleting an account removes the sign-in too", status == 204 and gone, text)

    compose("down", "--volumes")
    compose("up", "-d", "--wait", "db", "auth")
    restore = ["bash", "/infrastructure/backup/restore.sh", f"/backups/{names[0]}"]
    compose("run", "--rm", "backup", *restore)
    sql((HERE / "../backup/after-restore.sql").read_text(encoding="utf-8"))
    compose("up", "-d")
    wait_until_ready()
    status, answer = sign_in("ada@example.com")
    check("After a restore people sign in as before", status == 200, answer)
    text = http("GET", f"{SITE}/api/v1/organizations", token=str(answer.get("access_token")))[1]
    check("and find their organizations", "Duka Ltd" in text, text)


def test_closing_sign_up() -> None:
    compose("up", "-d", "--wait", "auth", DISABLE_SIGN_UP="true")
    status, text, _ = sign_up("late@example.com", SITE)
    check("New accounts can be switched off", status == 422 and "signup_disabled" in text, text)
    check("without locking anyone out", sign_in("ada@example.com")[0] == 200)


def main() -> int:
    if ENV_FILE.exists() or BACKUPS.exists():
        print(f"STOPPED: {HERE} holds the settings or backups of a real installation.")
        return 1
    finished = False
    try:
        test_setup()
        compose("up", "-d", "--build")
        wait_until_ready()
        test_outside()
        token = test_people()
        test_work(token)
        test_lost_server(token)
        test_closing_sign_up()
        finished = True
    finally:
        if failures or not finished:
            print(run("docker", "compose", "logs", "--no-color", "--tail", "40").stdout, flush=True)
        if "--keep" not in sys.argv:
            run("docker", "compose", "down", "--volumes")
            # The backups belong to the container's user, so a container removes them.
            run("docker", "run", "--rm", "-v", f"{HERE}:/here", "postgres:17", "rm", "-rf", "/here/backups")
            ENV_FILE.unlink(missing_ok=True)
    print(f"{len(failures)} failed." if failures else "All passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
