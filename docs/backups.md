# Backups

Supabase's free plan keeps no backups. This is how the hosted database is copied, how we know a
copy works, and what to do on the day it is needed.

## Everyday use

On Windows, in PowerShell 7, with Docker Desktop installed. Once:

```powershell
.\scripts\backup.ps1 -Setup
```

It asks for the session pooler address (Supabase, **Connect**; copy it while it still says
`[YOUR-PASSWORD]` or `[YOUR-DATABASE-PASSWORD]`) and the password of `postgres`, and makes up the backup
passphrase itself. It then makes the first backup, runs the drill on it, and from then on does both
**every day at 20:00** (`-At 07:30` for another time). If the computer is off at that time, it happens
when it is next on.

It works without a window. Every hour it looks whether the day's backup was made, and makes it if a run
failed or was cut off. You only hear about it when a day fails: after three tries a window says why, and
how old the newest backup is. The last run is written to `%LOCALAPPDATA%\Ackgate\last-backup.log`.

| To | Run |
| --- | --- |
| make a backup now, such as before a migration | `.\scripts\backup.ps1` |
| run the drill and read the row counts | `.\scripts\backup.ps1 -Drill` |
| copy the passphrase, to keep it somewhere else too | `.\scripts\backup.ps1 -CopyPassphrase` |
| give it a new `postgres` password or another time | `.\scripts\backup.ps1 -Setup` again |
| stop, and forget the database password | `.\scripts\backup.ps1 -TurnOff` |

**What it cannot do:** run while the computer is off or nobody is signed in to Windows. Everything that
happened after the last backup is lost if the database is. The daily run starts Docker Desktop when it is
closed, and leaves it open. It uses the scripts in this folder: if you move the folder, run `-Setup` again.
After an update of `backup.ps1`, make one backup by hand: that renews the daily task too.

**Where the passwords are.** In `%LOCALAPPDATA%\Ackgate\backup.clixml`, encrypted by Windows: only your
Windows user on this computer can read them, which also means any program you run can. Nothing is in
this repository, in a log or on a command line.

**Two things must not exist only on this computer:** the passphrase (if the computer is lost, or someone
else resets your Windows password, the saved one cannot be read any more) and a copy of the
backups. Keep the passphrase in a password manager, and a copy of the files in `AckgateBackups` (in your
home folder) in a cloud drive: they are useless without the passphrase. Do not keep both in the same
place. Delete copies there after 28 days too (see below).

## What is in it

- Every table, function, policy and permission of Ackgate (the schema `public`).
- The sign-in accounts (`auth.users`, `auth.identities`), with their hashed passwords. Without them
  a restore would bring back organizations nobody can sign in to.
- **Not** the sign-in sessions or one-time codes: people sign in again after a restore.
- **Not** `CREDENTIAL_ENCRYPTION_KEY`. Saved connection secrets stay encrypted in the backup, and
  **without that key they cannot be read after a restore**. Keep it in the password manager.
- **Not** Supabase's own settings (sign-in options, redirect addresses): `docs/hosting.md`, step 1.

The file is encrypted with AES-256 (`gpg --symmetric`), so any computer with GnuPG can open it. After
writing it, the script opens it again and reads it to the end; a file that fails is deleted and
counts as no backup. It also refuses a passphrase that does not open the newest earlier backup, so
a typing mistake cannot make a copy nobody can open. To change the passphrase, start a new folder.

**28 days.** Each successful backup removes our own files in the folder that are older. The privacy
policy promises that deleted data leaves the backups within 30 days. If no backup is made for a
while, nothing is removed either: delete the old files by hand.

## The drill

`-Drill` starts a database inside a container without a network, restores the file into it with the
same script a real restore uses, and then checks that:

- every query of `infrastructure/supabase/check.sql` comes back empty (row-level security, permissions);
- the server's role sees no organization without saying which one it works for;
- the rows are there: it prints how many each table has. **Look at these numbers.**

It touches nothing else and leaves nothing behind.

## When the database is lost

1. **Stop the server** (Render, suspend), so nobody writes to a half-restored database.
2. Make a new Supabase project in **Frankfurt** and do steps 1 and 2 of `docs/hosting.md` (settings,
   `setup.sql`). **Do not run the migrations**: the backup brings the tables.
3. Restore, giving the **new** project's address and password:

   ```powershell
   .\scripts\backup.ps1 -Restore
   ```

   It refuses a database that already has tables or accounts, and it is all or nothing: if anything
   fails, nothing was changed.
4. In the SQL editor, run `infrastructure/supabase/check.sql` (every query must return no rows) and then
   `infrastructure/backup/after-restore.sql`. The second one cancels the runs that were open when the
   backup was made. Otherwise the server would carry on with them by itself as soon as it starts,
   and actions that were already done could be done again.
5. Give the server the new `DATABASE_URL`, `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`, and the
   **same** `CREDENTIAL_ENCRYPTION_KEY`; give Vercel the new Supabase address and key.
6. Start the server again and redeploy the website.
7. **Delete again what people had deleted.** An account or organization deleted after the backup was
   made is back. If the old database can still be read, its `deleted_accounts` table and the
   `organization.deleted` entries in `audit_logs` say which. If not, tell people, so they can repeat it.

## Without Windows

The work is done by three scripts in `infrastructure/backup/`, run in the official `postgres:17` image:

```bash
export DATABASE_URL BACKUP_PASSPHRASE   # set them without typing them into the shell's history
docker run --rm -e DATABASE_URL -e BACKUP_PASSPHRASE \
  -v "$PWD/infrastructure:/infrastructure:ro" -v "$HOME/ackgate-backups:/backups" \
  postgres:17 bash /infrastructure/backup/backup.sh
```

`restore.sh /backups/<file>` and `drill.sh /backups/<file>` work the same way. Connections must be
encrypted unless `PGSSLMODE` says otherwise. The image must be at least as new as the database: if Supabase
moves to a newer Postgres, `pg_dump` stops and says so; raise the version in `scripts/backup.ps1`
and `infrastructure/backup/test.sh`.

`infrastructure/backup/test.sh` backs up a migrated, filled database, restores it into an empty one and
compares every row, policy and permission. CI runs it on every pull request.
