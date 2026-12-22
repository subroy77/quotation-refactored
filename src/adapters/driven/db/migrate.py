"""Checksum-Locked Raw PostgreSQL 16 SQL Migration Runner (`src/adapters/driven/db/migrate.py` — Q-S1P-27).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 7: Infrastructure Plumbing x Col 1: One-Shot Pre-Deploy CLI / ACA Init-Container]
- Is It a Sidecar?: NO (`0` standing runtime memory; executes strictly over `:5432` `DATABASE_DIRECT_MIGRATION_DSN`
  under `pg_advisory_lock(88421001)` before `workbench-gateway` or worker jobs accept traffic).

Core Invariants:
1. Direct `:5432` Port Enforcement: Hard-rejects PgBouncer `:6432` DSNs (`pg_advisory_lock` requires session affinity).
2. CRLF-Invariant `SHA-256` Tamper Seal: Canonicalizes `\r\n` / `\r` -> `\n` UTF-8 bytes before hashing so Windows
   git checkouts and Linux ACA containers compute identical `CHAR(64)` digests, halting on any single-character tamper.
3. Disjoint Reserved Slot Ranges (`001..049`): Enforces unique 3-digit prefix `^(\\d{3})_[a-z0-9_]+\\.sql$`.
4. ACID Single-File Transactions: Wraps each `.sql` file in `with conn.transaction():` unless lines 1..5 declare
   `-- migration: no-transaction` (`autocommit` escape hatch for Stage-3/4 `CREATE INDEX CONCURRENTLY`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_MIGRATIONS_DIR = REPO_ROOT / "migrations"
MIGRATION_ADVISORY_LOCK_KEY: int = 88421001

_MIGRATION_FILENAME_RE = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")
_NO_TX_DIRECTIVE = "-- migration: no-transaction"

BOOTSTRAP_LEDGER_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version_num     SMALLINT    PRIMARY KEY CHECK (version_num >= 1 AND version_num <= 999),
    filename        TEXT        NOT NULL UNIQUE,
    sql_sha256      CHAR(64)    NOT NULL,
    applied_at_utc  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    execution_ms    INTEGER     NOT NULL CHECK (execution_ms >= 0)
);
"""


class MigrationError(RuntimeError):
    """Base failure raised by `migrate.py`."""


class MigrationPortError(MigrationError):
    """Raised when `DATABASE_DIRECT_MIGRATION_DSN` is missing or points to PgBouncer `:6432`."""


class MigrationSlotCollisionError(MigrationError):
    """Raised when `migrations/` contains malformed filenames or duplicate numeric prefixes."""


class MigrationChecksumTamperedError(MigrationError):
    """Raised when an already-applied SQL file's canonical SHA-256 disagrees with `schema_migrations`."""


@dataclass(frozen=True, slots=True)
class MigrationFileSpec:
    version_num: int
    filename: str
    path: Path
    canonical_sql: str
    sql_sha256: str
    no_transaction: bool


@dataclass(frozen=True, slots=True)
class AppliedMigrationReceipt:
    version_num: int
    filename: str
    sql_sha256: str
    applied_at_utc: str
    execution_ms: int
    disk_sha256_matches: bool


def canonicalize_sql_and_sha256(raw_sql_text: str) -> tuple[str, str]:
    """Normalizes CRLF/CR line endings to LF so Windows and Linux compute identical SHA-256 digests."""
    normalized = raw_sql_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return normalized, digest


def detect_no_transaction_directive(canonical_sql: str) -> bool:
    """Returns True iff any of the first 5 lines starts with `-- migration: no-transaction`."""
    for line in canonical_sql.split("\n", 6)[:5]:
        if line.strip().lower() == _NO_TX_DIRECTIVE:
            return True
    return False


def count_executable_sql_statements(canonical_sql: str) -> int:
    """Counts top-level executable SQL statements, ignoring comments, strings, and `$$` dollar-quoted bodies (`AP-20`)."""
    n = len(canonical_sql)
    i = 0
    in_single = False
    dollar_tag: str | None = None
    buf: list[str] = []
    statements = 0
    while i < n:
        ch = canonical_sql[i]
        if dollar_tag is not None:
            if canonical_sql.startswith(dollar_tag, i):
                buf.append(dollar_tag)
                i += len(dollar_tag)
                dollar_tag = None
            else:
                buf.append(ch)
                i += 1
            continue
        if in_single:
            buf.append(ch)
            if ch == "'" and i + 1 < n and canonical_sql[i + 1] == "'":
                buf.append("'")
                i += 2
            elif ch == "'":
                in_single = False
                i += 1
            else:
                i += 1
            continue
        if ch == "-" and i + 1 < n and canonical_sql[i + 1] == "-":
            nl = canonical_sql.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and i + 1 < n and canonical_sql[i + 1] == "*":
            end_blk = canonical_sql.find("*/", i + 2)
            i = n if end_blk == -1 else end_blk + 2
            continue
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == "$":
            m = re.match(r"^\$[A-Za-z0-9_]*\$", canonical_sql[i:])
            if m is not None:
                dollar_tag = m.group(0)
                buf.append(dollar_tag)
                i += len(dollar_tag)
                continue
        if ch == ";":
            if "".join(buf).strip():
                statements += 1
            buf.clear()
            i += 1
            continue
        buf.append(ch)
        i += 1
    if "".join(buf).strip():
        statements += 1
    return statements


def validate_direct_migration_dsn(dsn: str) -> str:
    """Verifies non-empty PostgreSQL DSN and rejects PgBouncer `:6432` transaction-pool port."""
    cleaned = dsn.strip()
    if not cleaned:
        raise MigrationPortError(
            "DATABASE_DIRECT_MIGRATION_DSN is empty; migrations require direct PostgreSQL :5432 connection."
        )
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("postgresql", "postgres"):
        raise MigrationPortError(f"Unsupported migration DSN scheme '{parsed.scheme}'; expected postgresql://.")
    if parsed.port == 6432:
        raise MigrationPortError(
            "FATAL_PORT_GUARD: DATABASE_DIRECT_MIGRATION_DSN points to port 6432 (PgBouncer transaction pool). "
            "Session-scoped pg_advisory_lock(88421001) and DDL require direct PostgreSQL port 5432!"
        )
    return cleaned


_DEFAULT_MIGRATIONS_CACHE: tuple[tuple[tuple[str, int, int], ...], tuple[MigrationFileSpec, ...]] | None = None


def discover_migration_specs(migrations_dir: Path | None = None) -> tuple[MigrationFileSpec, ...]:
    """Discovers, validates, and sorts `NNN_*.sql` migration files in ascending numeric order."""
    global _DEFAULT_MIGRATIONS_CACHE
    target_dir = migrations_dir or DEFAULT_MIGRATIONS_DIR
    if not target_dir.is_dir():
        return ()

    is_default_dir = migrations_dir is None
    dir_sig: tuple[tuple[str, int, int], ...] = ()
    if is_default_dir:
        sig_items: list[tuple[str, int, int]] = []
        with os.scandir(target_dir) as it:
            for de in it:
                if de.is_file() and not de.name.startswith(".") and de.name.lower().endswith(".sql"):
                    st = de.stat()
                    sig_items.append((de.name, st.st_mtime_ns, st.st_size))
        sig_items.sort()
        dir_sig = tuple(sig_items)
        if _DEFAULT_MIGRATIONS_CACHE is not None and _DEFAULT_MIGRATIONS_CACHE[0] == dir_sig:
            return _DEFAULT_MIGRATIONS_CACHE[1]

    by_version: dict[int, MigrationFileSpec] = {}
    for entry in sorted(target_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_file() or entry.name.startswith("."):
            continue
        if entry.suffix.lower() != ".sql":
            continue
        match = _MIGRATION_FILENAME_RE.match(entry.name)
        if match is None:
            raise MigrationSlotCollisionError(
                f"Invalid migration filename '{entry.name}': must match NNN_lowercase_slug.sql (e.g. 001_init.sql)."
            )
        ver = int(match.group(1))
        if ver in by_version:
            prev = by_version[ver].filename
            raise MigrationSlotCollisionError(
                f"Duplicate migration slot {ver:03d}: '{prev}' collides with '{entry.name}'!"
            )
        raw_text = entry.read_text(encoding="utf-8")
        canonical_sql, sha_hex = canonicalize_sql_and_sha256(raw_text)
        no_tx = detect_no_transaction_directive(canonical_sql)
        if no_tx and count_executable_sql_statements(canonical_sql) > 1:
            raise MigrationError(
                f"NO_TRANSACTION_MULTI_STATEMENT_FORBIDDEN: '{entry.name}' declares '-- migration: no-transaction' "
                "but contains more than 1 executable SQL statement; split into separate migration files!"
            )
        by_version[ver] = MigrationFileSpec(
            version_num=ver,
            filename=entry.name,
            path=entry,
            canonical_sql=canonical_sql,
            sql_sha256=sha_hex,
            no_transaction=no_tx,
        )

    result_tuple = tuple(by_version[k] for k in sorted(by_version))
    if is_default_dir:
        _DEFAULT_MIGRATIONS_CACHE = (dir_sig, result_tuple)
    return result_tuple


def run_pending_migrations(
    dsn_port_5432: str | None = None,
    *,
    migrations_dir: Path | None = None,
) -> list[AppliedMigrationReceipt]:
    """Acquires `pg_advisory_lock(88421001)` on `:5432`, verifies applied SHA-256s, and applies pending SQL."""
    resolved_dsn = validate_direct_migration_dsn(
        dsn_port_5432 if dsn_port_5432 is not None else os.getenv("DATABASE_DIRECT_MIGRATION_DSN", "")
    )
    specs = discover_migration_specs(migrations_dir)

    import psycopg

    with psycopg.connect(resolved_dsn, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_ADVISORY_LOCK_KEY,))
        try:
            conn.execute(BOOTSTRAP_LEDGER_DDL)
            rows = conn.execute(
                "SELECT version_num, filename, trim(sql_sha256), applied_at_utc, execution_ms "
                "FROM schema_migrations ORDER BY version_num ASC"
            ).fetchall()

            applied_by_ver: dict[int, tuple[str, str, datetime, int]] = {
                int(r[0]): (str(r[1]), str(r[2]), r[3], int(r[4])) for r in rows
            }

            # 1. Verify zero tampering across every already-applied migration on disk
            for spec in specs:
                if spec.version_num in applied_by_ver:
                    rec_file, rec_sha, _, _ = applied_by_ver[spec.version_num]
                    if rec_sha != spec.sql_sha256 or rec_file != spec.filename:
                        raise MigrationChecksumTamperedError(
                            f"MIGRATION_CHECKSUM_TAMPERED on slot {spec.version_num:03d}: "
                            f"ledger=({rec_file}, {rec_sha}) vs disk=({spec.filename}, {spec.sql_sha256})"
                        )

            # 2. Apply strictly pending migrations in ascending numeric order
            for spec in specs:
                if spec.version_num in applied_by_ver:
                    continue
                t0 = time.perf_counter()
                if spec.no_transaction:
                    conn.execute(spec.canonical_sql)
                    elapsed_ms = int(round((time.perf_counter() - t0) * 1000.0))
                    conn.execute(
                        "INSERT INTO schema_migrations (version_num, filename, sql_sha256, execution_ms) "
                        "VALUES (%s, %s, %s, %s)",
                        (spec.version_num, spec.filename, spec.sql_sha256, elapsed_ms),
                    )
                else:
                    with conn.transaction():
                        conn.execute(spec.canonical_sql)
                        elapsed_ms = int(round((time.perf_counter() - t0) * 1000.0))
                        conn.execute(
                            "INSERT INTO schema_migrations (version_num, filename, sql_sha256, execution_ms) "
                            "VALUES (%s, %s, %s, %s)",
                            (spec.version_num, spec.filename, spec.sql_sha256, elapsed_ms),
                        )

            # 2B. Verify pgvector 0.8 vector(1536) HNSW SIMD smoke check on :5432 (`Q-SS-35` / `#92`)
            has_vec_row = conn.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vector')"
            ).fetchone()
            if has_vec_row and bool(has_vec_row[0]):
                smoke = verify_pgvector_hnsw_simd_smoke(conn)
                if not smoke.get("hnsw_vector_1536_verified"):
                    raise MigrationError(
                        f"PGVECTOR_HNSW_SIMD_SMOKE_FAILED: vector(1536) HNSW cosine verification failed ({smoke})."
                    )

            # 3. Return complete post-run receipt list
            final_rows = conn.execute(
                "SELECT version_num, filename, trim(sql_sha256), applied_at_utc, execution_ms "
                "FROM schema_migrations ORDER BY version_num ASC"
            ).fetchall()
            disk_sha_map = {s.version_num: s.sql_sha256 for s in specs}
            return [
                AppliedMigrationReceipt(
                    version_num=int(r[0]),
                    filename=str(r[1]),
                    sql_sha256=str(r[2]),
                    applied_at_utc=r[3].isoformat() if hasattr(r[3], "isoformat") else str(r[3]),
                    execution_ms=int(r[4]),
                    disk_sha256_matches=(disk_sha_map.get(int(r[0])) == str(r[2])),
                )
                for r in final_rows
            ]
        finally:
            try:
                conn.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_ADVISORY_LOCK_KEY,))
            except Exception:
                pass


async def fetch_applied_migrations_async(
    pool: Any,
    *,
    migrations_dir: Path | None = None,
) -> list[AppliedMigrationReceipt]:
    """Read-only async status query over `:6432` runtime pool for Screen 4 `/api/v1/admin/migrations`."""
    specs = discover_migration_specs(migrations_dir)
    disk_sha_map = {s.version_num: s.sql_sha256 for s in specs}
    if pool is None:
        return [
            AppliedMigrationReceipt(
                version_num=s.version_num,
                filename=s.filename,
                sql_sha256=s.sql_sha256,
                applied_at_utc="UNAPPLIED_NO_DB_POOL",
                execution_ms=0,
                disk_sha256_matches=True,
            )
            for s in specs
        ]

    async with pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT to_regclass('public.schema_migrations') IS NOT NULL")
            exists_row = await cur.fetchone()
            if not exists_row or not exists_row[0]:
                return []
            await cur.execute(
                "SELECT version_num, filename, trim(sql_sha256), applied_at_utc, execution_ms "
                "FROM schema_migrations ORDER BY version_num ASC"
            )
            rows = await cur.fetchall()
            return [
                AppliedMigrationReceipt(
                    version_num=int(r[0]),
                    filename=str(r[1]),
                    sql_sha256=str(r[2]),
                    applied_at_utc=r[3].isoformat() if hasattr(r[3], "isoformat") else str(r[3]),
                    execution_ms=int(r[4]),
                    disk_sha256_matches=(disk_sha_map.get(int(r[0])) == str(r[2])),
                )
                for r in rows
            ]


def verify_pgvector_hnsw_simd_smoke(conn: Any) -> dict[str, Any]:
    """Executes a `< 15 ms` temporary-table `pgvector 0.8` `vector(1536) <=> vector(1536)` HNSW cosine smoke check (`Q-SS-35`)."""
    t0 = time.perf_counter()
    with conn.transaction():
        conn.execute("CREATE TEMP TABLE _qss35_hnsw_smoke (id INT PRIMARY KEY, v vector(1536)) ON COMMIT DROP;")
        conn.execute(
            "CREATE INDEX _idx_qss35_hnsw_smoke ON _qss35_hnsw_smoke USING hnsw (v vector_cosine_ops) WITH (m = 16, ef_construction = 64);"
        )
        zero_tail = ",".join(["0"] * 1534)
        conn.execute(
            f"INSERT INTO _qss35_hnsw_smoke (id, v) VALUES (1, '[1,0,{zero_tail}]'::vector(1536)), (2, '[0,1,{zero_tail}]'::vector(1536));"
        )
        row = conn.execute(
            f"SELECT id, (v <=> '[1,0,{zero_tail}]'::vector(1536)) AS dist FROM _qss35_hnsw_smoke ORDER BY v <=> '[1,0,{zero_tail}]'::vector(1536) ASC LIMIT 1;"
        ).fetchone()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "hnsw_vector_1536_verified": bool(row is not None and int(row[0]) == 1),
        "top_id": int(row[0]) if row is not None else None,
        "elapsed_ms": elapsed_ms,
    }


_EPOCH_SHA_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


def detach_warm_regime6_epoch_partition_concurrently(
    dsn_port_5432: str,
    cartridge_epoch_sha: str,
) -> dict[str, Any]:
    """Detaches overflow `> N=3` `Regime 6` epoch partitions via `:5432` `autocommit=True` `DETACH PARTITION CONCURRENTLY` (`Q-SS-31`)."""
    resolved_dsn = validate_direct_migration_dsn(dsn_port_5432)
    sha_norm = cartridge_epoch_sha.strip().lower()
    if _EPOCH_SHA_HEX_RE.match(sha_norm) is None:
        raise ValueError(f"Invalid cartridge_epoch_sha '{cartridge_epoch_sha}'; expected 64 lowercase hex chars.")

    suffix = sha_norm[:24]
    crc_part = f"cartridge_retrieval_chunks_p_{suffix}"
    cls_part = f"cartridge_lexical_synonyms_p_{suffix}"
    detached: list[str] = []

    import psycopg
    from psycopg import sql

    with psycopg.connect(resolved_dsn, autocommit=True) as conn:
        for parent_tbl, child_tbl in (
            ("cartridge_retrieval_chunks", crc_part),
            ("cartridge_lexical_synonyms", cls_part),
        ):
            attached_row = conn.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM pg_inherits
                     WHERE inhrelid = to_regclass(%s)
                       AND inhparent = to_regclass(%s)
                )
                """,
                (f"public.{child_tbl}", f"public.{parent_tbl}"),
            ).fetchone()
            if attached_row and bool(attached_row[0]):
                conn.execute(
                    sql.SQL("ALTER TABLE public.{} DETACH PARTITION public.{} CONCURRENTLY").format(
                        sql.Identifier(parent_tbl),
                        sql.Identifier(child_tbl),
                    )
                )
                detached.append(child_tbl)

    return {
        "cartridge_epoch_sha": sha_norm,
        "detached_partitions": tuple(detached),
    }


def main() -> None:
    receipts = run_pending_migrations()
    print(f"[Q-S1P-27 migrate.py] Verified & applied {len(receipts)} migration(s) cleanly.")
    for rec in receipts:
        print(f"  - {rec.version_num:03d} | {rec.filename} | sha256={rec.sql_sha256[:12]}... | {rec.execution_ms} ms")


if __name__ == "__main__":
    main()
