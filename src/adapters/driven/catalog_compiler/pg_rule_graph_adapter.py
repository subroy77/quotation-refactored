"""PostgreSQL 16 Recursive CTE & In-Memory `CPQRuleGraphPort` Adapters (`Q-SS-09` / `CA-10.2` / `RULE-08`).

Coordinates (`RULE-03`):
- [Row 2 + Row 5 x Col 1: Native PostgreSQL 16 `WITH RECURSIVE` CTEs (`Rs. 0` Extra Container)]
- Is It a Sidecar?: NO (`0` extra cloud containers in Stage 1-2; optional `FalkorDB` sidecar plugs in
  behind the identical `CPQRuleGraphPort` in Stage 3-4 when graph scale warrants it).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import json
from typing import Any, Sequence
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import (
    require_pg_pool,
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.adapters.driven.security.pg_worm_notary_adapter import PostgresWormGovernanceNotaryAdapter
from src.core.contexts.catalog_stewardship.safety_engineering.statutory_cert_evaluator import StatutoryCertificateRecord
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.ports.driven.rule_graph_ports import (
    CPQRuleGraphPort,
    CertificateBlastRadiusReport,
    CertificateExpiryBannerItem,
    CertificateExpiryBannerSummary,
)
from src.core.shared_kernel.worm_ledger import (
    WormGovernanceEventType,
    WormGovernancePinInput,
)


def _classify_banner_item(
    *,
    cert_id: str,
    cert_number: str,
    jurisdiction_code: str,
    issuing_notified_body: str,
    valid_until: date | None,
    lifecycle_status: str,
    covered_families: Sequence[str],
    evaluation_date_utc: date,
) -> CertificateExpiryBannerItem:
    days_rem = (valid_until - evaluation_date_utc).days if valid_until is not None else None
    if lifecycle_status != "ACTIVE" or (days_rem is not None and days_rem < 0):
        band = "RED_EXPIRED_OR_REVOKED"
    elif days_rem is not None and days_rem <= 30:
        band = "URGENT_30D_AMBER"
    elif days_rem is not None and days_rem <= 60:
        band = "WARNING_60D_AMBER"
    else:
        band = "ACTIVE_CLEAR_GREEN"
    return CertificateExpiryBannerItem(
        cert_id=cert_id,
        cert_number=cert_number,
        jurisdiction_code=jurisdiction_code,
        issuing_notified_body=issuing_notified_body,
        valid_until_date=valid_until.isoformat() if valid_until is not None else None,
        lifecycle_status=lifecycle_status,
        days_remaining=days_rem,
        alert_band=band,
        covered_families=tuple(covered_families),
    )


def _summarize_banner_items(
    items: Sequence[CertificateExpiryBannerItem],
    evaluation_date_utc: date,
) -> CertificateExpiryBannerSummary:
    red_cnt = sum(1 for i in items if i.alert_band == "RED_EXPIRED_OR_REVOKED")
    urg_cnt = sum(1 for i in items if i.alert_band == "URGENT_30D_AMBER")
    warn_cnt = sum(1 for i in items if i.alert_band == "WARNING_60D_AMBER")
    ok_cnt = sum(1 for i in items if i.alert_band == "ACTIVE_CLEAR_GREEN")
    ordered = sorted(
        items,
        key=lambda x: (
            0 if x.alert_band == "RED_EXPIRED_OR_REVOKED" else (1 if x.alert_band == "URGENT_30D_AMBER" else (2 if x.alert_band == "WARNING_60D_AMBER" else 3)),
            x.days_remaining if x.days_remaining is not None else 999999,
            x.cert_number,
        ),
    )
    return CertificateExpiryBannerSummary(
        evaluation_date_utc=evaluation_date_utc.isoformat(),
        expired_or_revoked_red_count=red_cnt,
        expiring_30d_urgent_count=urg_cnt,
        expiring_60d_amber_count=warn_cnt,
        active_clear_green_count=ok_cnt,
        items=tuple(ordered),
    )


class PostgresRecursiveCteRuleGraphAdapter(CPQRuleGraphPort):
    """Production PostgreSQL 16 `WITH RECURSIVE` `CPQRuleGraphPort` adapter (`010.sql` + `015.sql`)."""

    def __init__(
        self,
        pool: Any,
        *,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pool, owner="PostgresRecursiveCteRuleGraphAdapter")
        self._worm_notary = worm_notary
        self._last_wal_lsn: str | None = None

    async def traverse_subsumption_closure(
        self,
        tenant_id: UUID,
        *,
        start_node_id: str,
        edge_predicate: str,
        max_hops: int = 6,
    ) -> tuple[str, ...]:
        root = start_node_id.strip().upper()
        pred = edge_predicate.strip().upper()
        clamped_hops = max(1, min(12, int(max_hops)))
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    WITH RECURSIVE closure(node_id, depth, path) AS (
                        SELECT %s::text, 0, ARRAY[%s::text]
                        UNION ALL
                        SELECT e.target_node_id, c.depth + 1, c.path || e.target_node_id
                          FROM closure c
                          JOIN supply_statutory_kg_edges e
                            ON e.tenant_id = %s
                           AND e.source_node_id = c.node_id
                           AND e.edge_predicate = %s
                         WHERE c.depth < %s
                           AND NOT (e.target_node_id = ANY(c.path))
                    )
                    SELECT DISTINCT node_id FROM closure
                    """,
                    (root, root, tenant_id, pred, clamped_hops),
                )
                rows = await cur.fetchall()
        found = [str(r[0]) for r in rows]
        return tuple(found) if found else (root,)

    async def resolve_ibr_or_upgrade_cousins(
        self,
        tenant_id: UUID,
        *,
        root_family_code: str,
        build_id: UUID | None = None,
    ) -> tuple[str, ...]:
        fam_up = root_family_code.strip().upper()
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if build_id is not None:
                    eff_bid = build_id
                else:
                    await cur.execute(
                        """
                        SELECT build_id
                          FROM supply_compilation_builds
                         WHERE tenant_id = %s AND build_state = 'DRAFT_ROLLING'
                         LIMIT 1
                        """,
                        (tenant_id,),
                    )
                    b_row = await cur.fetchone()
                    if b_row is None:
                        return ()
                    eff_bid = UUID(str(b_row[0]))
                await cur.execute(
                    """
                    WITH RECURSIVE cousins(fam, depth, path) AS (
                        SELECT e.to_family_code, 1, ARRAY[%s::text, e.to_family_code]
                          FROM supply_family_dependency_edges e
                         WHERE e.tenant_id = %s
                           AND e.build_id = %s
                           AND e.from_family_code = %s
                           AND e.dependency_kind IN ('IBR_BOILER_COUSIN', 'COUSIN_OR_SHARED_NORM_DEPENDENCY', 'STATUTORY_COUSIN')
                        UNION ALL
                        SELECT e2.to_family_code, c.depth + 1, c.path || e2.to_family_code
                          FROM cousins c
                          JOIN supply_family_dependency_edges e2
                            ON e2.tenant_id = %s
                           AND e2.build_id = %s
                           AND e2.from_family_code = c.fam
                           AND e2.dependency_kind IN ('IBR_BOILER_COUSIN', 'COUSIN_OR_SHARED_NORM_DEPENDENCY', 'STATUTORY_COUSIN')
                         WHERE c.depth < 4
                           AND NOT (e2.to_family_code = ANY(c.path))
                    )
                    SELECT DISTINCT fam FROM cousins ORDER BY fam ASC
                    """,
                    (fam_up, tenant_id, eff_bid, fam_up, tenant_id, eff_bid),
                )
                return tuple(str(r[0]) for r in await cur.fetchall())

    async def compute_certificate_blast_radius(
        self,
        tenant_id: UUID,
        *,
        cert_id: UUID,
    ) -> CertificateBlastRadiusReport:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT covered_families
                      FROM supply_statutory_cert_artifacts
                     WHERE tenant_id = %s AND cert_id = %s
                    """,
                    (tenant_id, cert_id),
                )
                c_row = await cur.fetchone()
                covered = set(str(x) for x in (c_row[0] or ())) if c_row else set()

                await cur.execute(
                    """
                    SELECT family_code
                      FROM supply_statutory_grant_hyperedges
                     WHERE tenant_id = %s AND cert_id = %s
                    """,
                    (tenant_id, cert_id),
                )
                g_rows = await cur.fetchall()
                for gr in g_rows:
                    covered.add(str(gr[0]))
        return CertificateBlastRadiusReport(
            cert_id=str(cert_id),
            impacted_families=tuple(sorted(covered)),
            impacted_grant_count=max(len(g_rows), len(covered)),
        )

    async def query_expiring_certificates_banner(
        self,
        tenant_id: UUID,
        *,
        evaluation_date_utc: date,
    ) -> CertificateExpiryBannerSummary:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT cert_id, cert_number, jurisdiction_code, issuing_notified_body,
                           valid_until_date, lifecycle_status, covered_families
                      FROM supply_statutory_cert_artifacts
                     WHERE tenant_id = %s
                     ORDER BY valid_until_date ASC NULLS LAST, cert_number ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        items = [
            _classify_banner_item(
                cert_id=str(r[0]),
                cert_number=str(r[1]),
                jurisdiction_code=str(r[2]),
                issuing_notified_body=str(r[3]),
                valid_until=r[4],
                lifecycle_status=str(r[5]),
                covered_families=tuple(str(f) for f in (r[6] or ())),
                evaluation_date_utc=evaluation_date_utc,
            )
            for r in rows
        ]
        return _summarize_banner_items(items, evaluation_date_utc)

    async def upsert_statutory_certificate_async(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        certificate: StatutoryCertificateRecord,
    ) -> StatutoryCertificateRecord:
        if self._worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        cert_uuid = UUID(str(certificate.cert_id)) if len(str(certificate.cert_id)) == 36 else uuid4()
        worm_event_id = uuid4()
        payload_dict = {
            "tenant_id": str(tenant_id),
            "cert_id": str(cert_uuid),
            "actor_oid": str(actor_oid),
            **certificate.to_dict(),
        }
        payload_bytes = json.dumps(
            payload_dict,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        cert_evt_type = (
            WormGovernanceEventType.STATUTORY_CERT_REVOKED
            if certificate.lifecycle_status != "ACTIVE"
            else WormGovernanceEventType.STATUTORY_CERT_RATIFIED
        )
        pin_input = WormGovernancePinInput(
            event_id=worm_event_id,
            tenant_id=tenant_id,
            event_type=cert_evt_type,
            file_sha256=payload_sha,
            entra_tid=tenant_id,
            entra_oid=actor_oid,
            actor_display_snapshot=str(actor_oid),
            roles_exercised=("SAFETY_APPROVER",),
            token_uti=f"cert-upsert:{cert_uuid}:{worm_event_id}",
            auth_mode="ENTRA_OIDC_V2",
            reason_code="STATUTORY_CERT_UPSERT",
            decision_payload=payload_dict,
        )
        pre_pin_receipt = (
            None
            if isinstance(self._worm_notary, PostgresWormGovernanceNotaryAdapter)
            else await self._worm_notary.append_signed_governance_pin(pin_input)
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                pin_receipt = (
                    await self._worm_notary.append_signed_governance_pin_in_cur(cur, pin_input)
                    if isinstance(self._worm_notary, PostgresWormGovernanceNotaryAdapter)
                    else pre_pin_receipt
                )
                assert pin_receipt is not None
                await cur.execute(
                    """
                    INSERT INTO supply_statutory_kg_nodes (
                        tenant_id, kg_node_id, node_kind, display_label
                    )
                    VALUES (%s, %s, 'JURISDICTION_REGIME', %s)
                    ON CONFLICT (tenant_id, kg_node_id) DO NOTHING
                    """,
                    (tenant_id, certificate.jurisdiction_code, certificate.jurisdiction_code),
                )
                await cur.execute(
                    """
                    INSERT INTO supply_statutory_cert_artifacts (
                        cert_id, tenant_id, cert_number, jurisdiction_code,
                        issuing_notified_body, valid_from_date, valid_until_date,
                        lifecycle_status, covered_families, scope_summary,
                        approved_by_entra_oid, worm_governance_event_id, ed25519_notary_sig
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (tenant_id, jurisdiction_code, cert_number) DO UPDATE SET
                        issuing_notified_body    = EXCLUDED.issuing_notified_body,
                        valid_from_date          = EXCLUDED.valid_from_date,
                        valid_until_date         = EXCLUDED.valid_until_date,
                        lifecycle_status         = EXCLUDED.lifecycle_status,
                        covered_families         = EXCLUDED.covered_families,
                        scope_summary            = EXCLUDED.scope_summary,
                        approved_by_entra_oid    = EXCLUDED.approved_by_entra_oid,
                        worm_governance_event_id = EXCLUDED.worm_governance_event_id,
                        ed25519_notary_sig       = EXCLUDED.ed25519_notary_sig,
                        updated_at_utc           = NOW()
                    RETURNING cert_id
                    """,
                    (
                        cert_uuid,
                        tenant_id,
                        certificate.cert_number,
                        certificate.jurisdiction_code,
                        certificate.issuing_notified_body,
                        certificate.valid_from_date,
                        certificate.valid_until_date,
                        certificate.lifecycle_status,
                        list(certificate.covered_families),
                        f"{certificate.jurisdiction_code} {certificate.cert_number}",
                        actor_oid,
                        worm_event_id,
                        pin_receipt.notary_ed25519_sig_hex,
                    ),
                )
                # An existing certificate keeps its own id on update; the id generated above is
                # only used for a new row.
                stored_cert_row = await cur.fetchone()
                stored_cert_id = (
                    UUID(str(stored_cert_row[0])) if stored_cert_row and stored_cert_row[0] else cert_uuid
                )
                cert_event_payload = dict(certificate.to_dict())
                cert_event_payload["cert_id"] = str(stored_cert_id)
                target_fam = certificate.covered_families[0] if certificate.covered_families else "*"
                await cur.execute(
                    """
                    INSERT INTO supply_transactional_outbox (
                        event_id, tenant_id, event_type, event_idempotency_key,
                        target_family_code, family_epoch, payload_json
                    )
                    VALUES (%s, %s, 'STATUTORY_CERT_CHANGED', %s, %s, 1, %s::jsonb)
                    ON CONFLICT (tenant_id, event_idempotency_key) DO NOTHING
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        # Keyed by this upsert's ledger event, so every recorded change emits
                        # one event. Keyed by status alone, a later change with the same status
                        # (new expiry date, new covered families) was dropped as a duplicate.
                        hashlib.sha256(f"{tenant_id}|{stored_cert_id}|{worm_event_id}".encode("utf-8")).hexdigest(),
                        target_fam,
                        json.dumps(cert_event_payload, sort_keys=True, default=str),
                    ),
                )
                await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
                lsn_row = await cur.fetchone()
                self._last_wal_lsn = str(lsn_row[0]) if (lsn_row and lsn_row[0] is not None) else None
        return certificate
