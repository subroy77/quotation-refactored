"""Seeds a local development database with the tenant that local sign-in and the bundled cartridge use.

Run after migrations (docker-compose.yml does this in the `migrate` service):

    python -m src.bootstrap.local_dev_seed

It creates the tenant the bundled `cartridges/techtrol` data was built for and links it to the local
sign-in directory (`EPHEMERAL_OIDC_TENANT_TID`), so a local persona lands in that tenant. It goes
through `public.onboard_tenant_record`, like production onboarding, and is idempotent. It refuses to
run in a cloud environment.
"""

from __future__ import annotations

import os
import sys
from uuid import UUID

from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment

LOCAL_TENANT_ID = UUID("00000000-0000-5000-8000-544543485452")
LOCAL_TENANT_SLUG = "techtrol"
LOCAL_TENANT_DISPLAY_NAME = "Techtrol (local)"
# Same value as auth_entra_oidc.EPHEMERAL_OIDC_TENANT_TID; not imported to keep this free of web deps.
LOCAL_SIGN_IN_DIRECTORY_TID = UUID("00000000-0000-4000-8000-000000000001")


def seed_local_tenant(dsn: str) -> bool:
    """Returns True when the tenant row was created, False when it already existed."""
    import psycopg

    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            conn.execute(
                "SELECT set_config('app.current_tenant_id', %s, true)", (str(LOCAL_TENANT_ID),)
            )
            existed = conn.execute(
                "SELECT EXISTS (SELECT 1 FROM public.tenants WHERE tenant_id = %s)",
                (LOCAL_TENANT_ID,),
            ).fetchone()[0]
            conn.execute(
                "SELECT public.onboard_tenant_record(%s, %s, %s, %s)",
                (LOCAL_TENANT_ID, LOCAL_TENANT_SLUG, LOCAL_TENANT_DISPLAY_NAME, LOCAL_SIGN_IN_DIRECTORY_TID),
            )
    return not existed


def main() -> int:
    if evaluate_is_cloud_environment(os.environ):
        print("local_dev_seed: refusing to run in a cloud environment", file=sys.stderr)
        return 2
    dsn = (
        os.getenv("DATABASE_DIRECT_MIGRATION_DSN", "").strip()
        or os.getenv("DATABASE_POOL_DSN", "").strip()
    )
    if not dsn:
        print("local_dev_seed: set DATABASE_DIRECT_MIGRATION_DSN", file=sys.stderr)
        return 2
    created = seed_local_tenant(dsn)
    state = "created" if created else "already present"
    print(f"local_dev_seed: tenant {LOCAL_TENANT_SLUG} ({LOCAL_TENANT_ID}) {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
