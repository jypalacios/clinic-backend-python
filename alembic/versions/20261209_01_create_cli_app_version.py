# migrations/versions/xxxx_create_cli_app_version.py
from alembic import op



revision = "20261209_01"
down_revision = "20261204_02"
branch_labels = None
depends_on = None




def upgrade():

    #op.execute("LOCK TABLE public.cli_app_version IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        create table if not exists public.cli_app_version (
            id bigserial primary key,
            version varchar(30) not null,
            commit_sha varchar(40),
            environment varchar(20) not null,
            deployed_by varchar(100),
            deployed_at timestamptz not null default now()
        )
    """)
    
    op.execute("""
        create unique index if not exists ux_cli_app_version_env_version
        on public.cli_app_version (environment, version)
    """)

    # -- crea view --
    op.execute("""
        create or replace view public.vw_cli_app_version as 
        select id, version, commit_sha, environment, deployed_by, deployed_at
        from public.cli_app_version    
    """)
    

def downgrade():
    op.execute("drop view if exists public.vw_cli_app_version")
    op.execute("drop table if exists public.cli_app_version")