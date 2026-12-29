"""add user.deactivated_at

Revision ID: f1a2b3c4d5e6
Revises: eb7303e132c0
Create Date: 2026-12-20 12:00:00.000000

"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = 'f1a2b3c4d5e6'
down_revision = 'eb7303e132c0'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('user', sa.Column('deactivated_at', sa.DateTime(timezone=True), nullable=True))
    # Accounts deactivated before this column existed were anonymised with
    # these exact names/emails; mark them so their old sessions end too.
    op.execute(
        "UPDATE `user` SET deactivated_at = UTC_TIMESTAMP() "
        "WHERE name = CONCAT('Anonymous ', id) "
        "AND email = CONCAT('unknown', id, '@ccextractor.org')"
    )


def downgrade():
    op.drop_column('user', 'deactivated_at')