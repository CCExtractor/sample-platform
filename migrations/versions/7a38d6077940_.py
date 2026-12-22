"""Stop expecting an output file from 11 regression tests that don't write one.

Each of these tests has a single output, an empty or BOM-only file, and has
reported "No output generated" while exiting with the expected code.

Runs that find nothing to write (no command passes --bom):

    RT 3    BOM-only .srt   exit code 10
    RT 7    empty .txt      exit code 0
    RT 16   empty .srt      exit code 0
    RT 20   empty .srt      exit code 10
    RT 63   empty .srt      exit code 10
    RT 167  BOM-only .srt   exit code 10
    RT 218  BOM-only .srt   exit code 10
    RT 220  BOM-only .srt   exit code 10

Without --bom CCExtractor writes no BOM (#1268, #1383), so these runs leave a
0-byte file, and since #1877 dinit_write() deletes 0-byte output files. The
last Linux run before #1877 (test 7702) recorded a file for all eight; none
has been recorded since (test 7704 on).

Commands that never write a caption file:

    RT 224  --xmltv=3 --out=null             exit code 10
    RT 238  --stdout --quiet --no-fontcolor  exit code 0
    RT 239  --stdout --quiet --no-fontcolor  exit code 0

These have never recorded a result file.

Ignoring the output is how the platform already says "no file expected"
(RT 53-62, which have the same BOM-only reference, and RT 242,
--xmltv=1 --out=null): the test is judged on its exit code alone.

Revision ID: 7a38d6077940
Revises: eb7303e132c0
Create Date: 2026-12-21 12:00:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '7a38d6077940'
down_revision = 'eb7303e132c0'
branch_labels = None
depends_on = None

TESTS = '3, 7, 16, 20, 63, 167, 218, 220, 224, 238, 239'


def upgrade():
    """Stop expecting an output file from these tests."""
    # `ignore` is a reserved word in MySQL and has to stay quoted.
    op.execute(f"UPDATE regression_test_output SET `ignore` = 1 WHERE regression_id IN ({TESTS})")


def downgrade():
    """Expect the output files again."""
    op.execute(f"UPDATE regression_test_output SET `ignore` = 0 WHERE regression_id IN ({TESTS})")
