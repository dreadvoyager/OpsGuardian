"""Distinguish archived incidents from verified recovery."""

import sqlalchemy as sa
from alembic import op

revision = "0005_incident_archive"
down_revision = "0004_local_recovery"


def upgrade() -> None:
    op.add_column("incidents", sa.Column("archived_at", sa.DateTime(timezone=True)))
    op.add_column(
        "incidents",
        sa.Column("is_fixture", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_check_constraint(
        "ck_incidents_archive_state",
        "incidents",
        "(archived_at IS NOT NULL) = (state = 'ARCHIVED') AND (archived_at IS NULL OR resolved_at IS NULL)",
    )
    op.drop_index("uq_incidents_active_fingerprint", table_name="incidents")
    op.create_index(
        "uq_incidents_active_fingerprint",
        "incidents",
        ["fingerprint"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL AND archived_at IS NULL"),
    )
    op.create_index(
        "ix_audit_incident_event", "audit_events", ["incident_id", "action", "timestamp"]
    )


def downgrade() -> None:
    # Archived incidents may share a fingerprint with open ones. The old schema cannot represent that.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM incidents WHERE archived_at IS NOT NULL) THEN
                RAISE EXCEPTION 'Archive records must be preserved before downgrading';
            END IF;
        END $$;
    """)
    op.drop_index("ix_audit_incident_event", table_name="audit_events")
    op.drop_index("uq_incidents_active_fingerprint", table_name="incidents")
    op.create_index(
        "uq_incidents_active_fingerprint",
        "incidents",
        ["fingerprint"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )
    op.drop_constraint("ck_incidents_archive_state", "incidents", type_="check")
    op.drop_column("incidents", "is_fixture")
    op.drop_column("incidents", "archived_at")
