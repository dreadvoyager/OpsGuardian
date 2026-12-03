"""Store a single-use manual recovery approval and its verification window."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_local_recovery"
down_revision = "0003_references"


def upgrade() -> None:
    op.create_table(
        "local_recoveries",
        sa.Column(
            "incident_id", postgresql.UUID(), sa.ForeignKey("incidents.id"), primary_key=True
        ),
        sa.Column("service_id", postgresql.UUID(), sa.ForeignKey("services.id"), nullable=False),
        sa.Column("image_id", sa.String(71), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("approved_version", sa.Integer()),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("observed_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('proposed', 'approved', 'deploying', 'verifying', 'verified', 'failed')"
        ),
    )
    op.create_index(
        "uq_local_recovery_in_flight",
        "local_recoveries",
        ["service_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('deploying', 'verifying')"),
    )


def downgrade() -> None:
    op.drop_table("local_recoveries")
