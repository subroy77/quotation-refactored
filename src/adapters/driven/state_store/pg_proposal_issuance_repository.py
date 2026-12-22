"""Single-Mode PostgreSQL 16 Proposal Issuance & Portal Turnaround Fill Repository (`038`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 2: WORM Audit Vault x Col 1: PostgreSQL 16 `FORCE RLS` Adapter]
- Is It a Sidecar?: NO (persists release-gate-verified proposal renders and append-only WORM
  portal turnaround fill receipts over `migrations/038`).
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from typing import Any
from uuid import UUID
import zipfile

from src.adapters.driven.db.pg_pool import (
    tenant_scoped_read_tx,
    tenant_scoped_tx,
)
from src.core.ports.driven.demand_projection_dtos import OfferExportsPackPayload
from src.core.ports.driven.platform_vault_finops_worm_ports import CatalogBlobVaultPort
from src.core.ports.driven.proposal_release_ports import (
    PersistedProposalRenderRecord,
    ProposalIssuanceRepositoryPort,
)
from src.core.shared_kernel.proposal_release_contracts import (
    PreIssuanceReleaseGateReport,
    ProposalEnvelopeMode,
    TurnaroundFillReceipt,
)
from src.core.shared_kernel.worm_ledger import (
    MAX_DEMAND_WORM_CLAIM_URI_CHARS,
    canonicalize_jcs_bytes,
)

_WORM_OFFER_URI_RE = re.compile(
    r"\Ablob://demand-issued-worm-offers/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)
_SANITIZED_URI_RE = re.compile(
    r"\Ablob://demand-rfq-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)
_REDACTED_PROJECTION_URI_RE = re.compile(
    r"\Ablob://demand-rfq-sanitized/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/chiral_redacted/[0-9a-f]{16}-[0-9a-f]{64}\.(?:xlsx|xls|csv)\Z",
    re.ASCII,
)
_TURNAROUND_OUTPUT_WORM_URI_RE = re.compile(
    r"\Ablob://demand-issued-worm-offers/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/offers/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[A-Za-z0-9._-]{1,16}/turnarounds/[0-9a-f]{64}\.(?:xlsx|csv)\Z",
    re.ASCII,
)
_TURNAROUND_AUDIT_OVERFLOW_URI_RE = re.compile(
    r"\Ablob://demand-issued-worm-offers/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/offers/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[A-Za-z0-9._-]{1,16}/turnarounds/[0-9a-f]{64}\.json\.zst\Z",
    re.ASCII,
)
_MAX_INLINE_JSON_BYTES: int = 65_536


def _validate_tenant_scoped_uri(
    uri: str,
    tenant_id: UUID,
    pattern: re.Pattern[str],
    *,
    error_code: str = "INVALID_OR_CROSS_TENANT_WORM_URI",
) -> str:
    cleaned = uri.strip()
    if (
        len(cleaned) > MAX_DEMAND_WORM_CLAIM_URI_CHARS
        or ".." in cleaned
        or not pattern.fullmatch(cleaned)
        or cleaned.split("/", 4)[3] != str(tenant_id).lower()
    ):
        raise ValueError(error_code)
    return cleaned


def _row_to_persisted_render_record(row: tuple[Any, ...]) -> PersistedProposalRenderRecord:
    retain_raw = row[21]
    retain_str = retain_raw.isoformat() if hasattr(retain_raw, "isoformat") else (
        str(retain_raw) if retain_raw is not None else None
    )
    return PersistedProposalRenderRecord(
        render_id=UUID(str(row[0])),
        tenant_id=UUID(str(row[1])),
        quote_case_uuid=UUID(str(row[2])),
        snapshot_id=UUID(str(row[3])),
        revision_label=str(row[4]),
        quote_reference_no=str(row[5]),
        envelope_mode=ProposalEnvelopeMode(str(row[6])),
        channel_binding_code=str(row[7]),
        template_pack_sha256=str(row[8]).strip().lower(),
        render_status=str(row[9]),
        docx_worm_blob_uri=str(row[10]) if row[10] is not None else None,
        docx_sha256=str(row[11]).strip().lower() if row[11] is not None else None,
        pdf_worm_blob_uri=str(row[12]) if row[12] is not None else None,
        pdf_sha256=str(row[13]).strip().lower() if row[13] is not None else None,
        xlsx_worm_blob_uri=str(row[14]) if row[14] is not None else None,
        xlsx_sha256=str(row[15]).strip().lower() if row[15] is not None else None,
        qap_annexure_worm_uri=str(row[16]) if row[16] is not None else None,
        regret_schedule_worm_uri=str(row[17]) if row[17] is not None else None,
        check_c8_verified=bool(row[18]),
        wall1_zero_price_verified=bool(row[19]),
        release_gate_report_sha256=str(row[20]).strip().lower(),
        worm_retain_until_utc=retain_str,
        idempotency_key=str(row[22]).strip().lower(),
    )


_SELECT_RENDER_COLS = """
    render_id, tenant_id, quote_case_uuid, snapshot_id,
    revision_label, quote_reference_no, envelope_mode,
    channel_binding_code, trim(template_pack_sha256), render_status,
    docx_worm_blob_uri, trim(docx_sha256),
    pdf_worm_blob_uri, trim(pdf_sha256),
    xlsx_worm_blob_uri, trim(xlsx_sha256),
    qap_annexure_worm_uri, regret_schedule_worm_uri,
    check_c8_verified, wall1_zero_price_verified,
    trim(release_gate_report_sha256), worm_retain_until_utc,
    trim(idempotency_key)
"""


class PgProposalIssuanceRepository(ProposalIssuanceRepositoryPort):
    """Single-mode PostgreSQL 16 repository over `migrations/038` proposal renders and WORM turnaround fills."""

    def __init__(self, pool: Any, *, blob_vault: CatalogBlobVaultPort | None = None) -> None:
        if pool is None:
            raise RuntimeError("PG_POOL_REQUIRED_SINGLE_MODE")
        self._pool = pool
        self._blob_vault = blob_vault

    async def upsert_rendered_proposal_record(
        self,
        record: PersistedProposalRenderRecord,
        gate_report: PreIssuanceReleaseGateReport,
    ) -> PersistedProposalRenderRecord:
        if record.tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PROPOSAL_ISSUANCE")
        if not gate_report.is_issuable:
            raise ValueError("RELEASE_GATE_FAILED_PROPOSAL_QUARANTINED")

        for optional_uri in (
            record.docx_worm_blob_uri,
            record.pdf_worm_blob_uri,
            record.xlsx_worm_blob_uri,
            record.qap_annexure_worm_uri,
            record.regret_schedule_worm_uri,
        ):
            if optional_uri is not None:
                _validate_tenant_scoped_uri(optional_uri, record.tenant_id, _WORM_OFFER_URI_RE)

        gate_summary_bytes = canonicalize_jcs_bytes(
            {
                "quote_case_uuid": str(gate_report.quote_case_uuid),
                "revision_label": gate_report.revision_label,
                "phase_label": gate_report.phase_label,
                "is_issuable": gate_report.is_issuable,
                "report_sha256": gate_report.report_sha256,
                "findings": [
                    {
                        "check_code": f.check_code.value,
                        "severity": f.severity.value,
                        "rule_id": f.rule_id,
                        "message": f.message,
                        "evidence_pointer": f.evidence_pointer,
                    }
                    for f in gate_report.findings
                ],
            }
        )
        if len(gate_summary_bytes) > _MAX_INLINE_JSON_BYTES:
            raise ValueError("RELEASE_GATE_SUMMARY_EXCEEDS_64KB")

        async with tenant_scoped_tx(self._pool, record.tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    INSERT INTO public.demand_rendered_proposals (
                        render_id, tenant_id, quote_case_uuid, snapshot_id,
                        revision_label, quote_reference_no, envelope_mode,
                        channel_binding_code, template_pack_sha256, render_status,
                        docx_worm_blob_uri, docx_sha256,
                        pdf_worm_blob_uri, pdf_sha256,
                        xlsx_worm_blob_uri, xlsx_sha256,
                        qap_annexure_worm_uri, regret_schedule_worm_uri,
                        check_c8_verified, wall1_zero_price_verified,
                        release_gate_report_sha256, release_gate_summary_json,
                        worm_retain_until_utc, idempotency_key
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s::jsonb,
                        %s::timestamptz, %s
                    )
                    ON CONFLICT (tenant_id, idempotency_key) DO UPDATE SET
                        render_status = EXCLUDED.render_status,
                        docx_worm_blob_uri = EXCLUDED.docx_worm_blob_uri,
                        docx_sha256 = EXCLUDED.docx_sha256,
                        pdf_worm_blob_uri = EXCLUDED.pdf_worm_blob_uri,
                        pdf_sha256 = EXCLUDED.pdf_sha256,
                        xlsx_worm_blob_uri = EXCLUDED.xlsx_worm_blob_uri,
                        xlsx_sha256 = EXCLUDED.xlsx_sha256,
                        qap_annexure_worm_uri = EXCLUDED.qap_annexure_worm_uri,
                        regret_schedule_worm_uri = EXCLUDED.regret_schedule_worm_uri,
                        check_c8_verified = EXCLUDED.check_c8_verified,
                        wall1_zero_price_verified = EXCLUDED.wall1_zero_price_verified,
                        release_gate_report_sha256 = EXCLUDED.release_gate_report_sha256,
                        release_gate_summary_json = EXCLUDED.release_gate_summary_json,
                        worm_retain_until_utc = EXCLUDED.worm_retain_until_utc,
                        updated_at_utc = NOW()
                    RETURNING {_SELECT_RENDER_COLS}
                    """,
                    (
                        str(record.render_id),
                        str(record.tenant_id),
                        str(record.quote_case_uuid),
                        str(record.snapshot_id),
                        record.revision_label,
                        record.quote_reference_no,
                        record.envelope_mode.value,
                        record.channel_binding_code,
                        record.template_pack_sha256.strip().lower(),
                        record.render_status,
                        record.docx_worm_blob_uri,
                        record.docx_sha256.strip().lower() if record.docx_sha256 else None,
                        record.pdf_worm_blob_uri,
                        record.pdf_sha256.strip().lower() if record.pdf_sha256 else None,
                        record.xlsx_worm_blob_uri,
                        record.xlsx_sha256.strip().lower() if record.xlsx_sha256 else None,
                        record.qap_annexure_worm_uri,
                        record.regret_schedule_worm_uri,
                        bool(record.check_c8_verified),
                        bool(record.wall1_zero_price_verified),
                        record.release_gate_report_sha256.strip().lower(),
                        gate_summary_bytes.decode("utf-8"),
                        record.worm_retain_until_utc,
                        record.idempotency_key.strip().lower(),
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("PROPOSAL_RENDER_UPSERT_EMPTY_ROW")
                return _row_to_persisted_render_record(row)

    async def record_portal_turnaround_fill(
        self,
        *,
        tenant_id: UUID,
        render_id: UUID,
        receipt: TurnaroundFillReceipt,
        output_worm_blob_uri: str,
        cell_audit_overflow_blob_uri: str | None,
    ) -> UUID:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_TURNAROUND_FILL")
        if not receipt.hidden_sheets_verified_intact:
            raise ValueError("TURNAROUND_HIDDEN_SHEETS_VERIFICATION_REQUIRED")
        if not receipt.wall1_zero_price_verified:
            raise ValueError("TURNAROUND_WALL1_ZERO_PRICE_VERIFICATION_REQUIRED")

        src_uri = _validate_tenant_scoped_uri(
            receipt.source_sanitized_blob_uri,
            tenant_id,
            _SANITIZED_URI_RE,
            error_code="INVALID_SOURCE_SANITIZED_BLOB_URI",
        )
        redacted_uri: str | None = None
        if receipt.redacted_projection_blob_uri is not None:
            redacted_uri = _validate_tenant_scoped_uri(
                receipt.redacted_projection_blob_uri,
                tenant_id,
                _REDACTED_PROJECTION_URI_RE,
                error_code="INVALID_REDACTED_PROJECTION_BLOB_URI",
            )
        out_uri = _validate_tenant_scoped_uri(
            output_worm_blob_uri,
            tenant_id,
            _TURNAROUND_OUTPUT_WORM_URI_RE,
            error_code="INVALID_OR_CROSS_TENANT_WORM_URI",
        )
        overflow_uri: str | None = None
        if cell_audit_overflow_blob_uri is not None:
            overflow_uri = _validate_tenant_scoped_uri(
                cell_audit_overflow_blob_uri,
                tenant_id,
                _TURNAROUND_AUDIT_OVERFLOW_URI_RE,
                error_code="INVALID_OR_CROSS_TENANT_WORM_URI",
            )

        audit_log_bytes = canonicalize_jcs_bytes(
            [list(entry) for entry in receipt.cell_audit_entries]
        )
        if len(audit_log_bytes) > _MAX_INLINE_JSON_BYTES:
            if overflow_uri is None:
                raise ValueError("CELL_AUDIT_LOG_EXCEEDS_64KB_WITHOUT_OVERFLOW_BLOB_URI")
            inline_audit_json = "[]"
        else:
            inline_audit_json = audit_log_bytes.decode("utf-8")

        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.demand_portal_turnaround_fills (
                        tenant_id, render_id, source_artifact_id, format_kind,
                        source_sanitized_blob_uri, redacted_projection_blob_uri,
                        output_worm_blob_uri, output_sha256,
                        filled_cells_count, preserved_formula_cells_count,
                        owasp_escaped_cells_count, hidden_sheets_verified_intact,
                        wall1_zero_price_verified, companion_notice_code,
                        cell_audit_log_json, cell_audit_overflow_blob_uri
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, TRUE,
                        TRUE, %s,
                        %s::jsonb, %s
                    )
                    RETURNING turnaround_fill_id
                    """,
                    (
                        str(tenant_id),
                        str(render_id),
                        str(receipt.source_artifact_id),
                        receipt.format_kind.value,
                        src_uri,
                        redacted_uri,
                        out_uri,
                        receipt.output_sha256.strip().lower(),
                        int(receipt.filled_cells_count),
                        int(receipt.preserved_formula_cells_count),
                        int(receipt.owasp_escaped_cells_count),
                        receipt.companion_notice_code,
                        inline_audit_json,
                        overflow_uri,
                    ),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("PORTAL_TURNAROUND_FILL_INSERT_FAILED")
                return UUID(str(row[0]))

    async def get_latest_rendered_proposal(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> PersistedProposalRenderRecord | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PROPOSAL_READ")
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    f"""
                    SELECT {_SELECT_RENDER_COLS}
                      FROM public.demand_rendered_proposals
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                return _row_to_persisted_render_record(row)

    @staticmethod
    def _split_blob_uri(uri: str) -> tuple[str, str]:
        cleaned = uri.strip()
        if cleaned.startswith("blob://"):
            rest = cleaned[len("blob://") :]
            container, _, key = rest.partition("/")
            if container and key:
                return container, key
        raise ValueError(f"INVALID_BLOB_URI:{uri}")

    async def load_rendered_exports_pack_ro_async(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
    ) -> OfferExportsPackPayload | None:
        if tenant_id is None:
            raise PermissionError("TENANT_ID_REQUIRED_FOR_PROPOSAL_READ")
        turnaround_rows: list[tuple[str, str, str]] = []
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT c.external_case_ref, r.lifecycle_stage, r.v_proposal
                      FROM public.demand_quote_cases AS c
                      JOIN public.demand_quote_revisions AS r
                        ON r.tenant_id = c.tenant_id
                       AND r.quote_case_uuid = c.quote_case_uuid
                     WHERE c.tenant_id = %s
                       AND c.quote_case_uuid = %s
                       AND r.revision_label = %s
                     LIMIT 1
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                rev_row = await cur.fetchone()
                if rev_row is None:
                    raise LookupError(f"QUOTE_REVISION_NOT_FOUND:{quote_case_uuid}:{revision_label}")
                ext_ref = str(rev_row[0])
                # Exports belong to an issued offer. The proposal version counter is carried into
                # forked revisions, so it does not show that this revision was issued; the frozen
                # snapshot row does.
                await cur.execute(
                    """
                    SELECT 1
                      FROM public.demand_frozen_quote_snapshots
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     LIMIT 1
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                if await cur.fetchone() is None:
                    raise PermissionError("OFFER_EXPORTS_REQUIRE_FROZEN_S8_SNAPSHOT")

                await cur.execute(
                    f"""
                    SELECT {_SELECT_RENDER_COLS}
                      FROM public.demand_rendered_proposals
                     WHERE tenant_id = %s
                       AND quote_case_uuid = %s
                       AND revision_label = %s
                     ORDER BY created_at_utc DESC
                     LIMIT 1
                    """,
                    (str(tenant_id), str(quote_case_uuid), revision_label),
                )
                render_raw = await cur.fetchone()
                if render_raw is None:
                    return None
                render_rec = _row_to_persisted_render_record(render_raw)

                await cur.execute(
                    """
                    SELECT format_kind, output_worm_blob_uri, trim(output_sha256)
                      FROM public.demand_portal_turnaround_fills
                     WHERE tenant_id = %s
                       AND render_id = %s
                     ORDER BY created_at_utc ASC
                    """,
                    (str(tenant_id), str(render_rec.render_id)),
                )
                for tf_row in await cur.fetchall():
                    turnaround_rows.append(
                        (str(tf_row[0]), str(tf_row[1]), str(tf_row[2]).strip().lower())
                    )

        # RO transaction is strictly closed above before any Blob Vault I/O (INV-4.3).
        blob_entries: list[tuple[str, str, str | None]] = []
        if render_rec.pdf_worm_blob_uri is not None:
            blob_entries.append(
                (f"{ext_ref}-{revision_label}-offer.pdf", render_rec.pdf_worm_blob_uri, render_rec.pdf_sha256)
            )
        if render_rec.docx_worm_blob_uri is not None:
            blob_entries.append(
                (f"{ext_ref}-{revision_label}-offer.docx", render_rec.docx_worm_blob_uri, render_rec.docx_sha256)
            )
        if render_rec.xlsx_worm_blob_uri is not None:
            blob_entries.append(
                (f"{ext_ref}-{revision_label}-schedule.xlsx", render_rec.xlsx_worm_blob_uri, render_rec.xlsx_sha256)
            )
        if render_rec.qap_annexure_worm_uri is not None:
            blob_entries.append(
                (f"{ext_ref}-{revision_label}-qap-annexure.pdf", render_rec.qap_annexure_worm_uri, None)
            )
        if render_rec.regret_schedule_worm_uri is not None:
            blob_entries.append(
                (f"{ext_ref}-{revision_label}-regret-schedule.pdf", render_rec.regret_schedule_worm_uri, None)
            )
        for idx, (fmt_kind, tf_uri, tf_sha) in enumerate(turnaround_rows, start=1):
            ext = "csv" if "CSV" in fmt_kind.upper() else "xlsx"
            blob_entries.append(
                (f"turnarounds/{idx:02d}-{fmt_kind.lower()}.{ext}", tf_uri, tf_sha)
            )

        fetched_files: list[tuple[str, bytes, str]] = []
        if self._blob_vault is not None:
            for arc_name, uri, expected_sha in blob_entries:
                container_name, blob_key = self._split_blob_uri(uri)
                raw_bytes = await self._blob_vault.get_claim_check_bytes(
                    container_name=container_name,
                    blob_name=blob_key,
                    tenant_id=tenant_id,
                )
                actual_sha = hashlib.sha256(raw_bytes).hexdigest()
                if expected_sha is not None and actual_sha != expected_sha.strip().lower():
                    raise ValueError(f"WORM_EXPORT_BLOB_SHA256_MISMATCH:{arc_name}")
                fetched_files.append((arc_name, raw_bytes, actual_sha))

        manifest_doc = {
            "channel_binding_code": render_rec.channel_binding_code,
            "envelope_mode": render_rec.envelope_mode.value,
            "files": [
                {"filename": arc_name, "sha256": sha_hex}
                for arc_name, _raw, sha_hex in fetched_files
            ],
            "quote_case_uuid": str(quote_case_uuid),
            "quote_reference_no": render_rec.quote_reference_no,
            "release_gate_report_sha256": render_rec.release_gate_report_sha256,
            "render_id": str(render_rec.render_id),
            "revision_label": revision_label,
            "snapshot_id": str(render_rec.snapshot_id),
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            manifest_info = zipfile.ZipInfo("manifest.json", date_time=(2026, 1, 1, 0, 0, 0))
            zf.writestr(
                manifest_info,
                json.dumps(manifest_doc, sort_keys=True, separators=(",", ":")),
            )
            for arc_name, raw_bytes, _sha_hex in fetched_files:
                f_info = zipfile.ZipInfo(arc_name, date_time=(2026, 1, 1, 0, 0, 0))
                zf.writestr(f_info, raw_bytes)
        zip_bytes = buf.getvalue()
        return OfferExportsPackPayload(
            quote_case_uuid=quote_case_uuid,
            revision_label=revision_label,
            zip_filename=f"{ext_ref}-{revision_label}-exports.zip",
            zip_bytes=zip_bytes,
            zip_sha256=hashlib.sha256(zip_bytes).hexdigest(),
        )


__all__ = ["PgProposalIssuanceRepository"]
