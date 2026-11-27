"""Store appointment context on clinical entries.

Revision ID: 20261125_01
Revises:
Create Date: 2026-11-25
"""

from alembic import op
import sqlalchemy as sa


revision = "20261125_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clinical_entries", sa.Column("id_appointments", sa.Integer(), nullable=True))
    op.add_column("clinical_entries", sa.Column("id_tipo_appointment", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_clinical_entries_appointment",
        "clinical_entries",
        "appointments",
        ["id_appointments"],
        ["id_appointments"],
    )
    op.create_foreign_key(
        "fk_clinical_entries_appointment_type",
        "clinical_entries",
        "cli_tipo_appointment",
        ["id_tipo_appointment"],
        ["id_tipo_appointment"],
    )
    op.create_index(
        "ix_clinical_entries_appointment",
        "clinical_entries",
        ["id_appointments"],
    )


def downgrade() -> None:
    op.drop_index("ix_clinical_entries_appointment", table_name="clinical_entries")
    op.drop_constraint("fk_clinical_entries_appointment_type", "clinical_entries", type_="foreignkey")
    op.drop_constraint("fk_clinical_entries_appointment", "clinical_entries", type_="foreignkey")
    op.drop_column("clinical_entries", "id_tipo_appointment")
    op.drop_column("clinical_entries", "id_appointments")
