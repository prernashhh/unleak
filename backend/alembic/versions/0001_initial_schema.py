"""initial_schema

Revision ID: 35ce4f327ec7
Revises: 
Create Date: 2026-12-24 23:50:57.813590

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '35ce4f327ec7'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('workspaces',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('slug', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_workspaces')),
    sa.UniqueConstraint('slug', name=op.f('uq_workspaces_slug'))
    )
    op.create_table('api_keys',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('key_prefix', sa.String(length=16), nullable=False),
    sa.Column('key_hash', sa.String(length=255), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_api_keys_workspace_id_workspaces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_api_keys')),
    sa.UniqueConstraint('key_hash', name=op.f('uq_api_keys_key_hash'))
    )
    op.create_index('ix_api_keys_key_prefix', 'api_keys', ['key_prefix'], unique=False)
    op.create_index('ix_api_keys_workspace_id_is_active', 'api_keys', ['workspace_id', 'is_active'], unique=False)
    op.create_table('policies',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('is_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('priority', sa.Integer(), server_default=sa.text('100'), nullable=False),
    sa.Column('detect_pii', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('pii_action', sa.String(length=16), server_default=sa.text("'redact'"), nullable=False),
    sa.Column('detect_credentials', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('credential_action', sa.String(length=16), server_default=sa.text("'block'"), nullable=False),
    sa.Column('detect_injection', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('injection_threshold', sa.Double(), server_default=sa.text('0.75'), nullable=False),
    sa.Column('injection_action', sa.String(length=16), server_default=sa.text("'block'"), nullable=False),
    sa.Column('inspect_response', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('custom_patterns', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("credential_action IN ('block', 'redact')", name=op.f('ck_policies_credential_action_valid')),
    sa.CheckConstraint("injection_action IN ('allow', 'block')", name=op.f('ck_policies_injection_action_valid')),
    sa.CheckConstraint("pii_action IN ('allow', 'redact', 'block')", name=op.f('ck_policies_pii_action_valid')),
    sa.CheckConstraint('injection_threshold >= 0.0 AND injection_threshold <= 1.0', name=op.f('ck_policies_injection_threshold_range')),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_policies_workspace_id_workspaces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_policies')),
    sa.UniqueConstraint('workspace_id', 'name', name='uq_policies_workspace_name')
    )
    op.create_index('ix_policies_workspace_enabled_priority', 'policies', ['workspace_id', 'is_enabled', 'priority'], unique=False)
    op.create_table('provider_configs',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('provider_type', sa.String(length=32), nullable=False),
    sa.Column('default_model', sa.String(length=120), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("provider_type IN ('mock', 'groq')", name=op.f('ck_provider_configs_provider_type_valid')),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_provider_configs_workspace_id_workspaces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_provider_configs')),
    sa.UniqueConstraint('workspace_id', 'provider_type', name='uq_provider_configs_workspace_provider')
    )
    op.create_index('ix_provider_configs_workspace_id_is_active', 'provider_configs', ['workspace_id', 'is_active'], unique=False)
    op.create_index('uq_provider_configs_one_active_per_workspace', 'provider_configs', ['workspace_id'], unique=True, postgresql_where=sa.text('is_active = true'))
    op.create_table('security_events',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('api_key_id', sa.UUID(), nullable=True),
    sa.Column('policy_id', sa.UUID(), nullable=True),
    sa.Column('matched_policy_ids', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('source', sa.String(length=16), nullable=False),
    sa.Column('provider_type', sa.String(length=32), nullable=False),
    sa.Column('model', sa.String(length=120), nullable=False),
    sa.Column('decision', sa.String(length=16), nullable=False),
    sa.Column('prompt_char_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('response_char_count', sa.Integer(), nullable=True),
    sa.Column('injection_score', sa.Double(), nullable=True),
    sa.Column('failure_reason', sa.String(length=64), nullable=True),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.Column('stage_timings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('status_code', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("decision IN ('allow', 'redact', 'block', 'error')", name=op.f('ck_security_events_decision_valid')),
    sa.CheckConstraint("provider_type IN ('mock', 'groq')", name=op.f('ck_security_events_provider_type_valid')),
    sa.CheckConstraint("source IN ('gateway', 'playground')", name=op.f('ck_security_events_source_valid')),
    sa.CheckConstraint('injection_score IS NULL OR (injection_score >= 0.0 AND injection_score <= 1.0)', name=op.f('ck_security_events_injection_score_range')),
    sa.CheckConstraint('latency_ms >= 0', name=op.f('ck_security_events_latency_ms_non_negative')),
    sa.CheckConstraint('prompt_char_count >= 0', name=op.f('ck_security_events_prompt_char_count_non_negative')),
    sa.CheckConstraint('response_char_count IS NULL OR response_char_count >= 0', name=op.f('ck_security_events_response_char_count_non_negative')),
    sa.ForeignKeyConstraint(['api_key_id'], ['api_keys.id'], name=op.f('fk_security_events_api_key_id_api_keys'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['policy_id'], ['policies.id'], name=op.f('fk_security_events_policy_id_policies'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_security_events_workspace_id_workspaces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_security_events'))
    )
    op.create_index('ix_security_events_workspace_created_at', 'security_events', ['workspace_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_security_events_workspace_decision_created_at', 'security_events', ['workspace_id', 'decision', sa.literal_column('created_at DESC')], unique=False)
    op.create_table('detection_findings',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('event_id', sa.UUID(), nullable=False),
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('stage', sa.String(length=32), nullable=False),
    sa.Column('category', sa.String(length=64), nullable=False),
    sa.Column('severity', sa.String(length=16), nullable=False),
    sa.Column('action_taken', sa.String(length=16), nullable=False),
    sa.Column('confidence', sa.Double(), nullable=True),
    sa.Column('match_count', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action_taken IN ('flagged', 'redacted', 'blocked')", name=op.f('ck_detection_findings_action_taken_valid')),
    sa.CheckConstraint("severity IN ('low', 'medium', 'high', 'critical')", name=op.f('ck_detection_findings_severity_valid')),
    sa.CheckConstraint("stage IN ('request_pii', 'request_credential', 'request_injection', 'response_inspection')", name=op.f('ck_detection_findings_stage_valid')),
    sa.CheckConstraint('confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)', name=op.f('ck_detection_findings_confidence_range')),
    sa.CheckConstraint('match_count >= 1', name=op.f('ck_detection_findings_match_count_positive')),
    sa.ForeignKeyConstraint(['event_id'], ['security_events.id'], name=op.f('fk_detection_findings_event_id_security_events'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_detection_findings_workspace_id_workspaces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_detection_findings'))
    )
    op.create_index('ix_detection_findings_workspace_id_event_id', 'detection_findings', ['workspace_id', 'event_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_detection_findings_workspace_id_event_id', table_name='detection_findings')
    op.drop_table('detection_findings')
    op.drop_index('ix_security_events_workspace_decision_created_at', table_name='security_events')
    op.drop_index('ix_security_events_workspace_created_at', table_name='security_events')
    op.drop_table('security_events')
    op.drop_index('uq_provider_configs_one_active_per_workspace', table_name='provider_configs', postgresql_where=sa.text('is_active = true'))
    op.drop_index('ix_provider_configs_workspace_id_is_active', table_name='provider_configs')
    op.drop_table('provider_configs')
    op.drop_index('ix_policies_workspace_enabled_priority', table_name='policies')
    op.drop_table('policies')
    op.drop_index('ix_api_keys_workspace_id_is_active', table_name='api_keys')
    op.drop_index('ix_api_keys_key_prefix', table_name='api_keys')
    op.drop_table('api_keys')
    op.drop_table('workspaces')
