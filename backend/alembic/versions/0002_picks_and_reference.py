"""picks, goals, hidden activities, fixed-slot progress, quests, player stats, reference data

Additive only: existing rows and tables are untouched.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa
import cla.db.models


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

PER_RSN = {
    'goal': [sa.Column('kind', sa.String(), nullable=False), sa.Column('ref', sa.String(), nullable=False)],
    'hidden_activity': [sa.Column('activity_name', sa.String(), nullable=False)],
    'missing_quest': [sa.Column('quest', sa.String(), nullable=False)],
}


def upgrade() -> None:
    op.add_column('player_log', sa.Column('dates', sa.JSON(), nullable=True))
    op.create_table(
        'player_stats',
        sa.Column('rsn_key', sa.String(), nullable=False),
        sa.Column('fetched_at', cla.db.models.UTCDateTime(), nullable=False),
        sa.Column('levels', sa.JSON(), nullable=False),
        sa.Column('kc', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['rsn_key'], ['profile.rsn_key'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('rsn_key'),
    )
    for table, cols in PER_RSN.items():
        op.create_table(
            table,
            sa.Column('rsn_key', sa.String(), nullable=False),
            *cols,
            sa.ForeignKeyConstraint(['rsn_key'], ['profile.rsn_key'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('rsn_key', *[c.name for c in cols]),
        )
    op.create_table(
        'item_progress',
        sa.Column('rsn_key', sa.String(), nullable=False),
        sa.Column('activity_name', sa.String(), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('done', sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(['rsn_key'], ['profile.rsn_key'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('rsn_key', 'activity_name', 'item_id'),
    )
    op.create_table(
        'reference_blob',
        sa.Column('key', sa.String(), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.Column('source_at', cla.db.models.UTCDateTime(), nullable=True),
        sa.Column('fetched_at', cla.db.models.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint('key'),
    )


def downgrade() -> None:
    op.drop_table('reference_blob')
    op.drop_table('item_progress')
    for table in PER_RSN:
        op.drop_table(table)
    op.drop_table('player_stats')
    with op.batch_alter_table('player_log') as batch_op:
        batch_op.drop_column('dates')
