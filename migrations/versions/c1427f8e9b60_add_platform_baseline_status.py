"""Add independent regression baseline status for each platform.

Revision ID: c1427f8e9b60
Revises: eb7303e132c0
Create Date: 2026-12-16 14:30:00.000000

"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = 'c1427f8e9b60'
down_revision = 'eb7303e132c0'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'regression_test',
        sa.Column('baseline_status_linux', sa.String(length=50), nullable=False, server_default='unknown')
    )
    op.add_column(
        'regression_test',
        sa.Column('baseline_status_windows', sa.String(length=50), nullable=False, server_default='unknown')
    )

    op.execute(
        """
        UPDATE regression_test
        SET baseline_status_linux = 'established'
        WHERE last_passed_on_linux IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE regression_test
        SET baseline_status_windows = 'established'
        WHERE last_passed_on_windows IS NOT NULL
        """
    )


def downgrade():
    op.drop_column('regression_test', 'baseline_status_windows')
    op.drop_column('regression_test', 'baseline_status_linux')
