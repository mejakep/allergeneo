"""user roles: admin or view-only

Revision ID: b7c1d2e3f4a5
Revises: 845fada6e89c
Create Date: 2026-12-17 12:00:00

Every existing user becomes an admin, which is what they were before.
The upgrade is a plain ALTER TABLE ADD COLUMN, not a batch rebuild, so the
users table (parent of audit_entries) is never dropped and recreated.
"""
from alembic import op
import sqlalchemy as sa


revision = 'b7c1d2e3f4a5'
down_revision = '845fada6e89c'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('role', sa.String(length=16), server_default='admin', nullable=False))


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('role')
