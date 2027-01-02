# Running Ackgate on your own server

This is the whole product, with every feature, on one machine: the website, the API, the worker,
the database and sign-in. No account with Supabase, Vercel or anyone else is needed. Your agents
need an AI account to think with, which each organization connects itself on the **Connections** page.

Installing it, registering by email, inviting people, backing up, losing the server and restoring it
are tested on every pull request (`infrastructure/self-host/test.py`).

## Try it on your computer first

You need [Docker](https://docs.docker.com/get-docker/) (with Compose 2.24.4 or newer) and Git. On
Windows, use Git Bash, which comes with Git.

```bash
git clone https://github.com/Allankw-dev/ai-agent-platform.git
cd ai-agent-platform/infrastructure/self-host
bash setup.sh http://localhost:8080
docker compose up -d --build
```

The first build takes several minutes. Then open http://localhost:8080 and create an account. No mail
leaves your computer: the message that confirms your address is at http://localhost:8025.

To remove it again, **with everything in it**: `docker compose down --volumes`, then delete `.env`.

## What a real server needs

- A Linux machine with 4 GB of memory and 20 GB of disk, with Docker. At rest Ackgate uses about 750 MB
  (measured, with the default two runs at once); building the website and running agents take more.
- **A domain name** whose DNS record (A, and AAAA if the server has IPv6) points to it. A bare IP
  address is not enough: browsers would send passwords unencrypted.
- **Ports 80 and 443 open** to the internet. The https certificate is fetched from Let's Encrypt and
  renewed by itself, and that only works if they can reach the server.
- **A mail server to send through** (SMTP): your mail provider's, or a sending service's. People confirm
  their address by email and reset their password by email, so nobody can register without it.

## Setting it up

1. On the server, get the code and make the settings, with your own address:

   ```bash
   git clone https://github.com/Allankw-dev/ai-agent-platform.git
   cd ai-agent-platform/infrastructure/self-host
   bash setup.sh https://ackgate.example.com
   ```

   This writes `.env`, with a new password or key for everything that needs one.
2. Open `.env` and fill in the mail server: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and
   `SMTP_FROM` (the address mail comes from). Put a password with special characters in single quotes.
   Fill in `LEGAL_OPERATOR_NAME` and `LEGAL_CONTACT_EMAIL` as well: `/privacy` and `/terms` show them.
3. **Copy `.env` to a safe place that is not this server**, such as a password manager. It holds the
   only keys to your saved connections and your backups.
4. Start it:

   ```bash
   docker compose up -d --build
   ```

   Open your address. If it does not answer after a few minutes, see "When something is wrong".
5. Create your account and your organization. Then, **unless strangers may register**, set
   `DISABLE_SIGN_UP=true` in `.env` and run `docker compose up -d` again. Everyone who has an account can
   still sign in. To add a colleague later, open it for a moment: an invitation lets a person into an
   organization, but they still have to create an account first.
6. Set up the daily backup, below.

**The privacy policy and the terms are not yours yet.** `/privacy` and `/terms` describe the service at
`ackgate.vercel.app`: they name its providers, the country its data is in and Kenyan law, which will
not be true of your server. Before you let anyone outside your own company in, rewrite both
(`frontend/src/app/(marketing)/privacy/page.tsx` and `terms/page.tsx`) and run
`docker compose up -d --build`.

**If you change Ackgate and others use your copy over a network**, its licence (AGPL-3.0) asks you to
offer them your changed source code.

## Backups

```bash
docker compose run --rm backup
```

This writes one encrypted file to `backups/`, opens it again to make sure it is good, and removes files
older than 28 days. To prove that the newest one can be restored, without touching anything:

```bash
docker compose run --rm backup bash -c \
  'bash /infrastructure/backup/drill.sh "$(ls /backups/ackgate-*.gpg | tail -1)"'
```

Every day at 3:00, with `crontab -e` (put in the folder where you cloned it):

```
0 3 * * * cd /home/you/ai-agent-platform/infrastructure/self-host && docker compose run --rm -T backup >> backup.log 2>&1
```

Look at `backup.log` now and then: cron tells nobody when it fails. **Copy the files to another
place** as well: a backup on the same machine is lost with it. They cannot be opened without
`BACKUP_PASSPHRASE` from `.env`. `docs/backups.md` says what is in them.

## Updating

```bash
docker compose run --rm backup
git pull
docker compose up -d --build
```

The tables are brought up to date by themselves before the new version starts. Runs in progress
are finished first or taken over afterwards. Ackgate is unreachable for a moment. If you changed files
yourself, commit them before `git pull`.

## When the server is lost

On a new server, with your copy of `.env` and the newest backup file:

1. Get the code as in step 1 above, but **do not run `setup.sh`**: put your `.env` in
   `infrastructure/self-host/`, and the backup file in `infrastructure/self-host/backups/`.
2. Start only the database and sign-in, and put the backup in:

   ```bash
   docker compose up -d --wait db auth
   docker compose run --rm backup bash /infrastructure/backup/restore.sh /backups/<file>
   docker compose exec -T db psql -U postgres < ../backup/after-restore.sql
   ```

   The last line cancels the runs that were open when the backup was made, so that nothing is done twice.
3. Point the domain name to the new server, then `docker compose up -d --build`.
4. Delete again the accounts and organizations that people had deleted after that backup.

## When something is wrong

`docker compose ps -a` shows what runs. `docker compose logs --tail 50 <name>` shows why something
does not.

| What you see | Look at |
| --- | --- |
| The browser warns about the certificate, or cannot connect | `logs proxy`. The domain must point here, and ports 80 and 443 must be open in the server's firewall **and** the provider's. |
| "fill in the mail server in .env first" | `SMTP_HOST` or `SMTP_FROM` is empty. |
| Registering fails, or no mail arrives | `logs auth`. Usually a wrong mail password, or a provider that refuses the address in `SMTP_FROM`. |
| The website does not change after editing `.env` | Its address and the operator's name are built in: `docker compose up -d --build`. |
| Runs stay "queued" | `logs worker` |

## Good to know

- **Only the proxy can be reached from outside** (ports 80 and 443). The database, the queue and the
  sign-in server's own management pages are not open to the internet.
- **Agents cannot reach your private network.** HTTP tools refuse private addresses on purpose, so a
  model cannot be talked into reading something internal. An internal service needs a public https
  address to be used as a tool.
- **There is no shared AI key.** Each organization connects its own AI account, as on the hosted service.
- **Changing the address** later: change `SITE_URL` and `PROXY_ADDRESS` in `.env`, then
  `docker compose up -d --build`. Everyone has to sign in again. Invitation links already sent stop working.
- **Do not change the three database passwords or the keys in `.env`.** The database keeps the
  passwords it was made with, and a new `CREDENTIAL_ENCRYPTION_KEY` cannot open what the old one saved.
- **More work at once:** add `WORKER_CONCURRENCY=4` to `.env` (2 when unset). Each one uses memory.
- Help is given by the community, on GitHub. Report security problems as `SECURITY.md` says.
