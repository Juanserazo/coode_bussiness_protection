"""add company onboarding and web control selection"""
import sqlalchemy as sa
from alembic import op


revision = '27e0807db615'
down_revision = '6289b8a7aff5'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'company_invitations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('redeemed_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('digest'),
    )
    op.create_index(op.f('ix_company_invitations_company_id'), 'company_invitations', ['company_id'], unique=False)
    op.create_table(
        'company_memberships',
        sa.Column('account_id', sa.Integer(), nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id']),
        sa.PrimaryKeyConstraint('account_id'),
    )
    op.create_index(op.f('ix_company_memberships_company_id'), 'company_memberships', ['company_id'], unique=False)
    op.create_table(
        'web_assets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('hostname', sa.String(length=230), nullable=False),
        sa.Column('proof', sa.String(length=64), nullable=False),
        sa.Column('authorized_at', sa.DateTime(), nullable=False),
        sa.Column('verified_at', sa.DateTime(), nullable=True),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('company_id', 'hostname', name='company_web_hostname'),
    )
    op.create_index(op.f('ix_web_assets_company_id'), 'web_assets', ['company_id'], unique=False)
    op.create_table(
        'web_control_selections',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('confirmed_by_id', sa.Integer(), nullable=False),
        sa.Column('controls', sa.JSON(), nullable=False),
        sa.Column('mode', sa.String(length=5), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['asset_id'], ['web_assets.id']),
        sa.ForeignKeyConstraint(['confirmed_by_id'], ['accounts.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_web_control_selections_asset_id'), 'web_control_selections', ['asset_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_web_control_selections_asset_id'), table_name='web_control_selections')
    op.drop_table('web_control_selections')
    op.drop_index(op.f('ix_web_assets_company_id'), table_name='web_assets')
    op.drop_table('web_assets')
    op.drop_index(op.f('ix_company_memberships_company_id'), table_name='company_memberships')
    op.drop_table('company_memberships')
    op.drop_index(op.f('ix_company_invitations_company_id'), table_name='company_invitations')
    op.drop_table('company_invitations')
