"""Add password recovery and session version fields.

Revision ID: 20261126_01
Revises: 20261125_01
"""

from alembic import op
import sqlalchemy as sa


revision = "20261126_01"
down_revision = "20261125_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("auth_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("recovery_password", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("recovery_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("recovery_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("recovery_attempts", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("users", "recovery_attempts")
    op.drop_column("users", "recovery_requested_at")
    op.drop_column("users", "recovery_expires_at")
    op.drop_column("users", "recovery_password")
    op.drop_column("users", "auth_version")
