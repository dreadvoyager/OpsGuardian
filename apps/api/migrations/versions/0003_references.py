"""Assign stable incident references and add durable investigation snapshots."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_references"
down_revision = "0002_incidents"


def upgrade() -> None:
    op.add_column("incidents", sa.Column("incident_number", sa.BigInteger(), nullable=True))
    op.execute("""
        WITH numbered AS (SELECT id, row_number() OVER (ORDER BY opened_at, id) AS number
                          FROM incidents)
        UPDATE incidents i SET incident_number = n.number FROM numbered n WHERE i.id = n.id
    """)
    op.execute("CREATE SEQUENCE incident_number_seq AS bigint OWNED BY incidents.incident_number")
    op.execute("""
        SELECT setval('incident_number_seq', coalesce(max(incident_number), 1),
                      count(*) > 0) FROM incidents
    """)
    op.alter_column(
        "incidents",
        "incident_number",
        existing_type=sa.BigInteger(),
        nullable=False,
        server_default=sa.text("nextval('incident_number_seq')"),
    )
    op.create_unique_constraint("uq_incidents_incident_number", "incidents", ["incident_number"])
    op.create_check_constraint("ck_incidents_positive_number", "incidents", "incident_number > 0")
    op.create_table(
        "incident_investigations",
        sa.Column(
            "incident_id", postgresql.UUID(), sa.ForeignKey("incidents.id"), primary_key=True
        ),
        sa.Column(
            "outbox_id",
            postgresql.UUID(),
            sa.ForeignKey("outbox.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("incident_investigations")
    op.drop_column("incidents", "incident_number")
