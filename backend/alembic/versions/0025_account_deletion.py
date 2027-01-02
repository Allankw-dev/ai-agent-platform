"""People can delete their account; a deleted organization's log goes after 12 months

Revision ID: 0025
Revises: 0024
Create Date: 2027-01-02

The runtime role may not delete people or change the audit log, and that stays so. Three functions,
run as the owner, do exactly these jobs and nothing else:

- app_sole_owned_orgs(): the organizations the signed-in person is the only owner of. It takes the
  same per-organization lock as a member leaving (repositories/members.lock_org_members), so an
  owner cannot leave while another is deleting their account.
- app_delete_current_user(): deletes the signed-in person (app.user_id), never anyone else. It
  refuses while they are the only owner of an organization. It first takes their name and address
  out of the audit log, removes invitations to the address and leaves a marker (deleted_accounts),
  so a sign-in token that is still valid cannot create the profile again. Where Supabase keeps the
  sign-in account (auth.users) it deletes that too, in the same transaction: deleting that row
  also ends the person's sessions. Elsewhere (development, tests) there is no such table.
- app_purge_expired(): removes a deleted organization's log 12 months after the deletion, and the
  markers after 30 days. The worker runs it every hour (workers/tasks.py).

See docs/auth.md, "Deleting an account".
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FUNCTIONS = ("app_sole_owned_orgs()", "app_delete_current_user()", "app_purge_expired()")


def upgrade() -> None:
    op.create_table(
        "deleted_accounts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "deleted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_deleted_accounts")),
    )
    op.execute("ALTER TABLE deleted_accounts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE deleted_accounts FORCE ROW LEVEL SECURITY")
    # A person may see whether their own account was deleted, and nothing else.
    op.execute(
        "CREATE POLICY deleted_accounts_select ON deleted_accounts FOR SELECT "
        "USING (user_id = app_current_user_id())"
    )
    op.create_index(
        "ix_audit_logs_organization_deleted",
        "audit_logs",
        ["created_at"],
        postgresql_where=sa.text("action = 'organization.deleted'"),
    )

    op.execute(
        """
        CREATE FUNCTION app_sole_owned_orgs() RETURNS TABLE (org_id uuid, name text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        DECLARE
            person uuid := app_current_user_id();
            membership record;
        BEGIN
            IF person IS NULL THEN
                RAISE EXCEPTION 'no signed-in person' USING ERRCODE = '42501';
            END IF;
            -- In a fixed order, so two people deleting their accounts at once cannot deadlock.
            FOR membership IN
                SELECT m.org_id FROM organization_members m WHERE m.user_id = person
                ORDER BY m.org_id
            LOOP
                PERFORM pg_advisory_xact_lock(
                    hashtextextended('org-members:' || membership.org_id::text, 0)
                );
            END LOOP;
            RETURN QUERY
                SELECT o.id, o.name::text
                FROM organizations o
                JOIN organization_members me
                    ON me.org_id = o.id AND me.user_id = person AND me.role = 'owner'
                WHERE NOT EXISTS (
                    SELECT 1 FROM organization_members other
                    WHERE other.org_id = o.id AND other.role = 'owner' AND other.user_id <> person
                )
                ORDER BY o.name;
        END
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION app_delete_current_user() RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        DECLARE
            person uuid := app_current_user_id();
            address text;
        BEGIN
            IF person IS NULL THEN
                RAISE EXCEPTION 'no signed-in person' USING ERRCODE = '42501';
            END IF;
            IF EXISTS (SELECT 1 FROM app_sole_owned_orgs()) THEN
                RAISE EXCEPTION 'the only owner of an organization' USING ERRCODE = '55000';
            END IF;
            SELECT lower(u.email) INTO address FROM users u WHERE u.id = person;
            IF address IS NULL THEN
                RAISE EXCEPTION 'no such person' USING ERRCODE = '02000';
            END IF;

            -- What was done stays in the log; who did it does not.
            UPDATE audit_logs SET actor_name = NULL
                WHERE actor_user_id = person AND actor_name IS NOT NULL;
            UPDATE audit_logs SET details = details - 'name'
                WHERE resource_type = 'user' AND resource_id = person::text
                  AND details->>'name' IS NOT NULL;
            UPDATE audit_logs SET details = details - 'email'
                WHERE lower(details->>'email') = address;
            DELETE FROM organization_invitations WHERE lower(email) = address;

            INSERT INTO deleted_accounts (user_id) VALUES (person) ON CONFLICT DO NOTHING;
            -- Memberships go with the person; everything else they made stays with its
            -- organization, without their name (ON DELETE SET NULL).
            DELETE FROM users WHERE id = person;
            IF to_regclass('auth.users') IS NOT NULL THEN
                EXECUTE 'DELETE FROM auth.users WHERE id = $1' USING person;
            END IF;
        END
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION app_purge_expired() RETURNS TABLE (audit_entries bigint, markers bigint)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        DECLARE
            entries bigint;
            gone bigint;
        BEGIN
            DELETE FROM audit_logs entry
                WHERE entry.org_id IN (
                    SELECT deletion.org_id FROM audit_logs deletion
                    WHERE deletion.action = 'organization.deleted'
                      AND deletion.created_at < now() - interval '12 months'
                )
                AND NOT EXISTS (SELECT 1 FROM organizations o WHERE o.id = entry.org_id);
            GET DIAGNOSTICS entries = ROW_COUNT;
            DELETE FROM deleted_accounts WHERE deleted_at < now() - interval '30 days';
            GET DIAGNOSTICS gone = ROW_COUNT;
            RETURN QUERY SELECT entries, gone;
        END
        $$
        """
    )
    for function in FUNCTIONS:
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")

    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agent_app') THEN
                REVOKE ALL ON deleted_accounts FROM agent_app;
                GRANT SELECT ON deleted_accounts TO agent_app;
                GRANT EXECUTE ON FUNCTION {", ".join(FUNCTIONS)} TO agent_app;
            END IF;
            -- Supabase's Data API roles may never call these.
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON deleted_accounts FROM anon, authenticated;
                REVOKE ALL ON FUNCTION {", ".join(FUNCTIONS)} FROM anon, authenticated;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    for function in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {function}")
    op.drop_index("ix_audit_logs_organization_deleted", table_name="audit_logs")
    op.drop_table("deleted_accounts")
