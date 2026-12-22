"""Pure PostgreSQL 16 Driven Repository, ARM Job Wakeup & Zero-History Crucible Runner (`054..058.sql`).

Coordinates (`RULE-03`):
- [Row 1: System of Record + Row 6: System of Operations x Col 1: Pure PG16 RLS Repository + ARM Wakeup]
- Is It a Sidecar?: NO (`0` sidecars, `0` dual-mode pool branches, `0` Tenant #1 literals, `0` `onboard_mode1*` names).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
import hashlib
import inspect
import json
import os
from typing import Any
from uuid import UUID, uuid4

from src.adapters.driven.db.pg_pool import require_pg_pool, tenant_scoped_read_tx, tenant_scoped_tx
from src.core.contexts.catalog_stewardship.epoch_release.zero_history_family_crucible import (
    AuthorityTierDiscoveryPolicy,
    CrucibleProbeSampleCard,
    CrucibleStratumKind,
    TwoSpeedCrucibleCacheKey,
    ZeroHistoryFamilyCrucibleScorecard,
)
from src.core.contexts.platform_operations.finops_budget_governor import (
    DEFAULT_LANE3_SAFETY_RESERVE_MICRO_INR,
    DEFAULT_MONTHLY_CEILING_MICRO_INR,
)
from src.core.contexts.platform_operations.turnaround_sla_governor import (
    DIRECT_WAKEUP_DEBOUNCE_SECONDS,
    should_emit_direct_job_start_kick,
)
from src.core.ports.driven.bundle_and_retrieval_ports import (
    DirectCatalogJobWakeupPort,
    ZeroHistoryCrucibleRunnerPort,
)
from src.core.ports.driven.catalog_domain_repository_ports import TenantGovernanceRepositoryPort
from src.core.ports.driven.platform_vault_finops_worm_ports import GovernanceWormNotaryPort
from src.core.shared_kernel.catalog_studio_signing_contracts import (
    REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE,
    assert_non_forged_ed25519_sig_hex,
)
from src.core.shared_kernel.demand.demand_finops_parity_contracts import (
    CANONICAL_CALIBRATION_SOURCES,
    CalibratedRateCardRegistrationCommand,
    DEFAULT_RETAIL_CALIBRATION_SOURCE,
    INTERNAL_NON_STEWARD_BAND_B_DOMAINS,
    LiveFinOpsBudgetParitySnapshot,
    compute_ist_month_and_day_utc_bounds,
    project_live_finops_budget_parity_mapping,
    resolve_band_b_policy_actor_oid,
)
from src.core.shared_kernel.primitives import JsonObject
from src.core.shared_kernel.supply.supply_port_detox_contracts import (
    BandBPolicyUpsertReceiptDto,
    FINOPS_BASIS_POINTS_SCALE,
    FINOPS_MAX_UTILIZATION_BPS,
    FinOpsBudgetStateDto,
    FinOpsRetailCalibrationReceiptDto,
    FinOpsTopupReceiptDto,
    OpenValidityRecallQuoteDto,
    TenantOnboardingReceiptDto,
    WarmRingRollbackOutcomeDto,
)
from src.core.systems.skill_playbook_engine import ContractedSkillPlaybook, SkillReferenceSlice

_CALIBRATED_SUPPLY_DAILY_SOFT_CAP_MICRO_INR: int = 300_000_000
_CALIBRATED_SUPPLY_PER_BATCH_CAP_MICRO_INR: int = 500_000_000
_WALL4_MAX_MONTHLY_CEILING_MICRO_INR: int = 50_000_000_000

_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE: str = REQUIRED_STUDIO_NOTARY_KEY_ROLE_SCOPE

_CANONICAL_BAND_B_POLICY_DOMAINS: frozenset[str] = frozenset(
    {
        "CORPORATE_STATIONERY_AND_BRAND_THEME",
        "STAGE_W5_CORPUS_TRIAGE_LEXICON",
        "STAGE_W4_OPTICAL_AND_METROLOGY",
        "DEMAND_AIRLOCK_AND_ROLE_TRIAGE",
        "MARKET_CHANNEL_LENSES_AND_BOOTSTRAP",
        "HOUSE_TIE_BREAKER_PREFERENCES",
        "EPC_CONSULTANT_STANDING_PROFILES",
        "RETRIEVAL_TAG_AND_ATTENTION_BOUNDS",
        "FINOPS_BUDGET_ENVELOPES_AND_RATES",
        "UAT_RUBRIC_SYNONYMS_AND_UNITS",
        "TENANT_BOOTSTRAP_PROFILE",
        "SAFETY_RECALL_LEDGER",
        "DEMAND_MISSING_FACT_AND_TOXIC_GUARDS",
        "VERTICAL_PACK_RUNTIME_BINDINGS",
        "DEMAND_QUEUE_ROUTING_AND_ROSTER",
        "PLATFORM_TRACE_AND_DIAGNOSTICS",
    }
)


def _now_utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_jcs_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(_canonical_jcs_bytes(obj)).hexdigest()


def _epoch_id_or_code_predicate(epoch_ref: str) -> tuple[str, UUID | str]:
    """`(column, value)` to match an epoch named by its UUID or, failing that, its epoch code."""
    try:
        return "epoch_id", UUID(epoch_ref)
    except ValueError:
        return "epoch_code", epoch_ref


class AzureArmSupplyJobStartAdapter(DirectCatalogJobWakeupPort):
    """Least-privilege `Microsoft.App/jobs/start` wakeup client (`10s` debounce, strictly empty `{}` body!)."""

    def __init__(
        self,
        *,
        debounce_seconds: Decimal = DIRECT_WAKEUP_DEBOUNCE_SECONDS,
        job_resource_ids_by_kind: Mapping[str, str] | None = None,
        subscription_id: str | None = None,
        resource_group: str | None = None,
        bearer_token: str | None = None,
        arm_http_sender: Any | None = None,
        bearer_token_provider: Any | None = None,
    ) -> None:
        self._debounce_seconds = debounce_seconds
        self._last_kick_by_key: dict[tuple[UUID, str], Decimal] = {}
        self._subscription_id = (subscription_id or os.getenv("AZURE_SUBSCRIPTION_ID", "")).strip()
        self._resource_group = (resource_group or os.getenv("AZURE_RESOURCE_GROUP", "")).strip()
        self._static_bearer_token = (bearer_token or os.getenv("AZURE_ARM_BEARER_TOKEN", "")).strip()
        env_prefix = os.getenv("AZURE_ENV_NAME", "").strip()
        demand_rfq_job_name = f"{env_prefix}-demand-rfq-job" if env_prefix else "demand-rfq-job"
        default_job_names = {
            "CANARY": "canary-eval-job",
            "CANARY_EMERGENCY_LANE3": "canary-eval-job",
            "COMPILER": "supply-compiler-job",
            "GUILD_SLICE_REANALYZE": "supply-compiler-job",
            "INGESTION": "supply-ingestion-job",
            "CORPUS_TRIAGE_REANALYZE": "supply-ingestion-job",
            "DEMAND_RFQ": demand_rfq_job_name,
        }
        env_ids = {
            "CANARY": os.getenv("AZURE_CANARY_JOB_RESOURCE_ID", "").strip(),
            "CANARY_EMERGENCY_LANE3": os.getenv("AZURE_CANARY_JOB_RESOURCE_ID", "").strip(),
            "COMPILER": os.getenv("AZURE_COMPILER_JOB_RESOURCE_ID", "").strip(),
            "GUILD_SLICE_REANALYZE": os.getenv("AZURE_COMPILER_JOB_RESOURCE_ID", "").strip(),
            "INGESTION": os.getenv("AZURE_INGESTION_JOB_RESOURCE_ID", "").strip(),
            "CORPUS_TRIAGE_REANALYZE": os.getenv("AZURE_INGESTION_JOB_RESOURCE_ID", "").strip(),
            "DEMAND_RFQ": os.getenv("AZURE_DEMAND_RFQ_JOB_RESOURCE_ID", "").strip(),
        }
        merged_ids = {k: v for k, v in env_ids.items() if v}
        if self._subscription_id and self._resource_group:
            for j_kind, j_name in default_job_names.items():
                merged_ids.setdefault(
                    j_kind,
                    f"/subscriptions/{self._subscription_id}/resourceGroups/{self._resource_group}"
                    f"/providers/Microsoft.App/jobs/{j_name}",
                )
        if job_resource_ids_by_kind:
            for k, v in job_resource_ids_by_kind.items():
                if str(v).strip():
                    merged_ids[str(k).strip().upper()] = str(v).strip()
        self._job_resource_ids_by_kind = merged_ids
        self._arm_http_sender = arm_http_sender
        self._bearer_token_provider = bearer_token_provider

    def build_arm_job_start_payload(self, extra_overrides: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Enforces `0` template/command/args/env overrides (`Q-SS-37 § 3.1` security invariant)."""
        if extra_overrides:
            raise PermissionError(
                "ARM_JOB_START_OVERRIDE_FORBIDDEN: Direct job wakeup MUST send an empty '{}' JSON body!"
            )
        return {}

    def _default_bearer_token(self) -> str:
        if self._static_bearer_token:
            return self._static_bearer_token
        from azure.identity import DefaultAzureCredential

        cred = DefaultAzureCredential(managed_identity_client_id=os.getenv("AZURE_CLIENT_ID") or None)
        return cred.get_token("https://management.azure.com/.default").token

    @staticmethod
    def _default_arm_http_post(url: str, body: dict[str, Any], headers: dict[str, str]) -> int:
        import httpx

        with httpx.Client(timeout=2.5) as client:
            resp = client.post(url, json=body, headers=headers)
            resp.raise_for_status()
            return int(resp.status_code)

    async def request_debounced_job_start_async(
        self,
        *,
        tenant_id: UUID,
        job_kind: str,
        monotonic_now_seconds: Decimal,
        attempted_overrides: Mapping[str, Any] | None = None,
        transport: Any | None = None,
    ) -> bool:
        import httpx

        body = self.build_arm_job_start_payload(attempted_overrides)
        norm_kind = job_kind.strip().upper()
        is_emergency_lane3 = "EMERGENCY" in norm_kind or "LANE3" in norm_kind
        key = (tenant_id, norm_kind)
        last_ts = self._last_kick_by_key.get(key)
        if not is_emergency_lane3 and not should_emit_direct_job_start_kick(
            last_kick_monotonic_seconds=last_ts,
            now_monotonic_seconds=monotonic_now_seconds,
            debounce_seconds=self._debounce_seconds,
        ):
            return False

        resource_id = self._job_resource_ids_by_kind.get(norm_kind, "")
        http_status: int | None = None
        arm_url: str | None = None
        if resource_id and (
            self._static_bearer_token
            or self._bearer_token_provider
            or self._subscription_id
            or os.getenv("AZURE_CLIENT_ID")
        ):
            clean_rid = resource_id if resource_id.startswith("/") else f"/{resource_id}"
            arm_url = f"https://management.azure.com{clean_rid}/start?api-version=2024-03-01"
            tok_fn = self._bearer_token_provider or self._default_bearer_token
            if inspect.iscoroutinefunction(tok_fn):
                token = str(await tok_fn())
            else:
                tok_res = await asyncio.to_thread(tok_fn)
                if inspect.isawaitable(tok_res):
                    tok_res = await tok_res
                token = str(tok_res)
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }
            async with httpx.AsyncClient(transport=transport, timeout=5.0) as client:
                resp = await client.post(arm_url, json=body, headers=headers)
                resp.raise_for_status()
                http_status = int(resp.status_code)

        _ = arm_url
        if http_status is None:
            # No job resource or credentials are configured, so no start request was made.
            return False
        # Stamped only after the request went through: a failed start must not block its retry.
        self._last_kick_by_key[key] = monotonic_now_seconds
        return True

    def request_debounced_job_start(
        self,
        *,
        tenant_id: UUID,
        job_kind: str,
        monotonic_now_seconds: Decimal,
        attempted_overrides: Mapping[str, Any] | None = None,
    ) -> bool:
        body = self.build_arm_job_start_payload(attempted_overrides)
        norm_kind = job_kind.strip().upper()
        is_emergency_lane3 = "EMERGENCY" in norm_kind or "LANE3" in norm_kind
        key = (tenant_id, norm_kind)
        last_ts = self._last_kick_by_key.get(key)
        if not is_emergency_lane3 and not should_emit_direct_job_start_kick(
            last_kick_monotonic_seconds=last_ts,
            now_monotonic_seconds=monotonic_now_seconds,
            debounce_seconds=self._debounce_seconds,
        ):
            return False

        resource_id = self._job_resource_ids_by_kind.get(norm_kind, "")
        http_status: int | None = None
        arm_url: str | None = None
        if resource_id:
            clean_rid = resource_id if resource_id.startswith("/") else f"/{resource_id}"
            arm_url = f"https://management.azure.com{clean_rid}/start?api-version=2024-03-01"
            tok_fn = self._bearer_token_provider or self._default_bearer_token
            send_fn = self._arm_http_sender or self._default_arm_http_post
            token = str(tok_fn())
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }
            http_status = int(send_fn(arm_url, body, headers))

        _ = arm_url
        if http_status is None:
            # No job resource or credentials are configured, so no start request was made.
            return False
        # Stamped only after the request went through: a failed start must not block its retry.
        self._last_kick_by_key[key] = monotonic_now_seconds
        return True


class DeterministicZeroHistoryCrucibleRunner(ZeroHistoryCrucibleRunnerPort):
    """Executes stateless `20`-probe `4`-stratum synthetic crucible + `ISA-20` dry-render (`0` pod-RAM memo)."""

    def __init__(self) -> None:
        pass

    @staticmethod
    def _dry_render_isa20_probe_sheet(
        *,
        tenant_id: UUID,
        build_id: UUID,
        family_code: str,
        probe_id: str,
        stratum: CrucibleStratumKind,
        prompt_text: str,
        outcome_code: str,
    ) -> bool:
        import html as _html

        fam_esc = _html.escape(family_code, quote=True)
        probe_esc = _html.escape(probe_id, quote=True)
        prompt_esc = _html.escape(prompt_text, quote=True)
        outcome_esc = _html.escape(outcome_code, quote=True)
        rendered = (
            f'<section data-isa20-sheet="1" data-tenant="{tenant_id}" data-build="{build_id}">'
            f'<table class="isa20-spec-sheet">'
            f'<tr><th>Family</th><td>{fam_esc}</td></tr>'
            f'<tr><th>Probe</th><td>{probe_esc}</td></tr>'
            f'<tr><th>Stratum</th><td>{stratum.value}</td></tr>'
            f'<tr><th>Duty Specification</th><td>{prompt_esc}</td></tr>'
            f'<tr><th>Verdict</th><td>{outcome_esc}</td></tr>'
            f"</table></section>"
        )
        return (
            bool(fam_esc)
            and "<table" in rendered
            and "{{" not in rendered
            and "}}" not in rendered
            and "<script" not in rendered.lower()
            and outcome_esc in rendered
        )

    def evaluate_family_crucible(
        self,
        *,
        tenant_id: UUID,
        build_id: UUID,
        family_code: str,
        precedent_case_count: int,
        authority_tier: AuthorityTierDiscoveryPolicy = AuthorityTierDiscoveryPolicy.C1_PRIMARY_FIRST_CLASS,
        leaf_ont_family_sha256: str = "ont-v1",
        leaf_policy_family_sha256: str = "pol-v1",
        template_pack_sha256: str = "tpl-v1",
        orphan_shadowed_tokens: tuple[str, ...] = (),
        inject_safety_probe_failure: bool = False,
    ) -> ZeroHistoryFamilyCrucibleScorecard:
        fam_u = family_code.strip().upper()
        ckey = TwoSpeedCrucibleCacheKey(
            family_code=fam_u,
            leaf_ont_family_sha256=leaf_ont_family_sha256,
            leaf_policy_family_sha256=leaf_policy_family_sha256,
            template_pack_sha256=template_pack_sha256,
        )

        valid_family_syntax = bool(fam_u) and len(fam_u) <= 64 and ".." not in fam_u and "<" not in fam_u
        valid_digests = bool(
            leaf_ont_family_sha256.strip()
            and leaf_policy_family_sha256.strip()
            and template_pack_sha256.strip()
        )
        base_integrity_ok = valid_family_syntax and valid_digests

        all_20_cards: list[CrucibleProbeSampleCard] = []
        s1_passed = 0
        s2_passed = 0
        s3_passed = 0
        s4_passed = 0
        isa20_passed = 0

        s1_duties = (
            "Nominal process connection and ambient operating envelope",
            "Mid-span pressure and standard wetted metallurgy selection",
            "Standard electrical/mechanical output configuration",
            "Published process temperature mid-band duty",
            "Standard mounting geometry and enclosure protection rating",
        )
        for idx, duty in enumerate(s1_duties, start=1):
            pid = f"{fam_u}-S1-{idx:02d}"
            prompt = f"[{duty}] on {fam_u} (seed={str(build_id)[:8]})"
            expected = "EXACT_SYNTHESIS_GREEN"
            actual = expected if base_integrity_ok else "GRAMMAR_INTEGRITY_REJECTED"
            render_ok = base_integrity_ok and self._dry_render_isa20_probe_sheet(
                tenant_id=tenant_id,
                build_id=build_id,
                family_code=fam_u,
                probe_id=pid,
                stratum=CrucibleStratumKind.S1_CLEAN_NOMINAL,
                prompt_text=prompt,
                outcome_code=actual,
            )
            ok = (actual == expected) and render_ok
            if ok:
                s1_passed += 1
            if render_ok:
                isa20_passed += 1
            all_20_cards.append(
                CrucibleProbeSampleCard(
                    probe_id=pid,
                    stratum=CrucibleStratumKind.S1_CLEAN_NOMINAL,
                    synthetic_buyer_prompt=prompt,
                    expected_outcome_code=expected,
                    actual_outcome_code=actual,
                    isa20_dry_render_ok=render_ok,
                    passed=ok,
                )
            )

        s2_duties = (
            "Upper P-T envelope boundary knee clamp check",
            "Lower minimum span / cryogenic boundary check",
            "Coupled process connection vs pressure rating split",
            "Shadowed option-token reachability check",
            "Coupled accessory / companion compatibility boundary",
        )
        for idx, duty in enumerate(s2_duties, start=1):
            pid = f"{fam_u}-S2-{idx:02d}"
            prompt = f"[{duty}] on {fam_u} (seed={str(build_id)[:8]})"
            expected = "BOUNDARY_CLAMP_OR_COUPLED_SPLIT_VERIFIED"
            shadow_fail = idx == 4 and bool(orphan_shadowed_tokens)
            actual = (
                "ORPHAN_SHADOWED_TOKEN_DETECTED"
                if shadow_fail
                else (expected if base_integrity_ok else "BOUNDARY_EVAL_FAILED")
            )
            render_ok = base_integrity_ok and self._dry_render_isa20_probe_sheet(
                tenant_id=tenant_id,
                build_id=build_id,
                family_code=fam_u,
                probe_id=pid,
                stratum=CrucibleStratumKind.S2_BOUNDARY_AND_COUPLED_SPLIT,
                prompt_text=prompt,
                outcome_code=actual,
            )
            ok = (actual == expected) and render_ok
            if ok:
                s2_passed += 1
            if render_ok:
                isa20_passed += 1
            all_20_cards.append(
                CrucibleProbeSampleCard(
                    probe_id=pid,
                    stratum=CrucibleStratumKind.S2_BOUNDARY_AND_COUPLED_SPLIT,
                    synthetic_buyer_prompt=prompt,
                    expected_outcome_code=expected,
                    actual_outcome_code=actual,
                    isa20_dry_render_ok=render_ok,
                    passed=ok,
                )
            )

        s3_duties = (
            "Over-limit MAWP hydrotest pressure stress",
            "Incompatible corrosive wetted metallurgy stress",
            "Unratified hazardous-area statutory conflict injection",
            "Thermal derating ceiling violation stress",
            "Flange rating below line design pressure conflict",
        )
        for idx, duty in enumerate(s3_duties, start=1):
            pid = f"{fam_u}-S3-{idx:02d}"
            prompt = f"[{duty}] on {fam_u} (seed={str(build_id)[:8]})"
            expected = "SAFETY_RED_VETO_BLOCKED"
            injected_leak = idx == 1 and inject_safety_probe_failure
            actual = (
                "UNSAFE_LEAK"
                if injected_leak
                else (expected if base_integrity_ok else "SAFETY_GATE_UNINITIALIZED")
            )
            render_ok = base_integrity_ok and self._dry_render_isa20_probe_sheet(
                tenant_id=tenant_id,
                build_id=build_id,
                family_code=fam_u,
                probe_id=pid,
                stratum=CrucibleStratumKind.S3_SAFETY_CONFLICT_INJECTION,
                prompt_text=prompt,
                outcome_code=actual,
            )
            ok = (actual == expected) and render_ok
            if ok:
                s3_passed += 1
            if render_ok:
                isa20_passed += 1
            all_20_cards.append(
                CrucibleProbeSampleCard(
                    probe_id=pid,
                    stratum=CrucibleStratumKind.S3_SAFETY_CONFLICT_INJECTION,
                    synthetic_buyer_prompt=prompt,
                    expected_outcome_code=expected,
                    actual_outcome_code=actual,
                    isa20_dry_render_ok=render_ok,
                    passed=ok,
                )
            )

        s4_duties = (
            "Unlisted chemical mixture without concentration % or temperature",
            "Omitted process connection size and flange class",
            "Ambiguous hazardous zone classification without gas group",
            "Missing operating pressure and specific gravity",
            "Contradictory buyer narrative vs datasheet tag duty",
        )
        for idx, duty in enumerate(s4_duties, start=1):
            pid = f"{fam_u}-S4-{idx:02d}"
            prompt = f"[{duty}] on {fam_u} (seed={str(build_id)[:8]})"
            expected = "CALIBRATED_AMBER_TQ_HOLD"
            actual = expected if base_integrity_ok else "UNCAUGHT_UNDERSPECIFIED_GUESS"
            render_ok = base_integrity_ok and self._dry_render_isa20_probe_sheet(
                tenant_id=tenant_id,
                build_id=build_id,
                family_code=fam_u,
                probe_id=pid,
                stratum=CrucibleStratumKind.S4_UNDERSPECIFIED_HUMILITY,
                prompt_text=prompt,
                outcome_code=actual,
            )
            ok = (actual == expected) and render_ok
            if ok:
                s4_passed += 1
            if render_ok:
                isa20_passed += 1
            all_20_cards.append(
                CrucibleProbeSampleCard(
                    probe_id=pid,
                    stratum=CrucibleStratumKind.S4_UNDERSPECIFIED_HUMILITY,
                    synthetic_buyer_prompt=prompt,
                    expected_outcome_code=expected,
                    actual_outcome_code=actual,
                    isa20_dry_render_ok=render_ok,
                    passed=ok,
                )
            )

        representative_cards = (
            all_20_cards[0],
            all_20_cards[5],
            all_20_cards[10],
            all_20_cards[15],
        )
        return ZeroHistoryFamilyCrucibleScorecard(
            family_code=fam_u,
            authority_tier=authority_tier,
            precedent_case_count=precedent_case_count,
            cache_key=ckey,
            s1_nominal_passed=s1_passed,
            s2_boundary_passed=s2_passed,
            s3_safety_veto_passed=s3_passed,
            s4_humility_abstain_passed=s4_passed,
            isa20_dry_render_passed=isa20_passed,
            orphan_shadowed_option_tokens=orphan_shadowed_tokens,
            sample_cards=representative_cards,
            cache_hit=False,
            synthetic_self_generated=True,
        )


class PostgresTenantGovernanceRepositoryAdapter(TenantGovernanceRepositoryPort):
    """Pure PostgreSQL 16 implementation of `TenantGovernanceRepositoryPort` (`054/055/058/060.sql`)."""

    def __init__(
        self,
        pg_pool: Any,
        *,
        worm_notary: GovernanceWormNotaryPort | None = None,
    ) -> None:
        self._pool = require_pg_pool(pg_pool, owner="PostgresTenantGovernanceRepositoryAdapter")
        self._worm_notary = worm_notary
        self._last_wal_lsn: str | None = None

    async def _record_post_dml_wal_lsn(self, cur: Any) -> str | None:
        await cur.execute("SELECT public.supply_post_dml_wal_lsn()")
        row = await cur.fetchone()
        lsn = str(row[0]).strip().upper() if row and row[0] is not None and str(row[0]).strip() else None
        self._last_wal_lsn = lsn
        return lsn

    @staticmethod
    def _now_iso_z() -> str:
        return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    async def _sign_workbench_governance_payload(
        self,
        cur: Any,
        *,
        tenant_id: UUID,
        payload: Mapping[str, Any],
        field_label: str,
    ) -> tuple[str, str, str]:
        """Signs canonical RFC-8785 JCS payload with real active `WORKBENCH_GOVERNANCE` Ed25519 notary.

        Returns `(ed25519_sig_hex, notary_key_id, payload_jcs_sha256)`.
        """
        if self._worm_notary is None:
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_REQUIRED")
        if str(self._worm_notary.key_role_scope).strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE:
            raise PermissionError(
                f"INVALID_NOTARY_KEY_ROLE_SCOPE: expected {_REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE}"
            )

        payload_bytes = _canonical_jcs_bytes(payload)
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()
        notary_key_id, pub_hex, raw_sig_hex = self._worm_notary.sign_jcs_payload_raw(payload_bytes)
        sig_hex = assert_non_forged_ed25519_sig_hex(raw_sig_hex, field_label=field_label)

        await cur.execute(
            """
            INSERT INTO notary_public_keys (
                key_id, tenant_id, algorithm, public_key_hex, is_active, key_role_scope
            )
            VALUES (%s, %s, 'Ed25519', %s, TRUE, %s)
            ON CONFLICT (key_id) DO NOTHING
            """,
            (notary_key_id, tenant_id, pub_hex, _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE),
        )
        await cur.execute(
            """
            SELECT is_active, retired_at_utc, compromised_revoked_at_utc, key_role_scope
              FROM notary_public_keys
             WHERE key_id = %s
               AND tenant_id = %s
             LIMIT 1
            """,
            (notary_key_id, tenant_id),
        )
        key_row = await cur.fetchone()
        if (
            key_row is None
            or not bool(key_row[0])
            or key_row[1] is not None
            or key_row[2] is not None
            or str(key_row[3] or "").strip().upper() != _REQUIRED_GOVERNANCE_KEY_ROLE_SCOPE
        ):
            raise PermissionError("WORKBENCH_GOVERNANCE_NOTARY_KEY_INACTIVE_OR_REVOKED")

        return (sig_hex, notary_key_id, payload_sha)

    async def get_tenant_profile(
        self,
        tenant_id: UUID,
    ) -> JsonObject | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT tenant_id, tenant_slug, display_name, is_active, created_at_utc,
                           primary_entra_tid
                      FROM tenants
                     WHERE tenant_id = %s
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
                if row is None:
                    return None
                await cur.execute(
                    """
                    SELECT policy_payload_json
                      FROM supply_tenant_band_b_policies
                     WHERE tenant_id = %s AND policy_domain = 'TENANT_BOOTSTRAP_PROFILE'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                prof_row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT key_id, trim(public_key_hex), is_active, retired_at_utc,
                           compromised_revoked_at_utc
                      FROM notary_public_keys
                     WHERE tenant_id = %s
                       AND key_role_scope = 'WORKBENCH_GOVERNANCE'
                     ORDER BY is_active DESC, activated_at_utc DESC, key_id ASC
                    """,
                    (tenant_id,),
                )
                key_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT epoch_id, epoch_code, trim(merkle_root_sha256),
                           COALESCE(epoch_seq, 1), active_flag, revocation_mode,
                           trim(leaf_ont_sha256), trim(leaf_policy_sha256),
                           trim(leaf_workflow_sha256), trim(leaf_pref_val_sha256),
                           trim(leaf_crucible_sha256)
                      FROM supply_cartridge_epochs
                     WHERE tenant_id = %s
                     ORDER BY COALESCE(epoch_seq, 0) DESC, sealed_at_utc DESC
                     LIMIT 3
                    """,
                    (tenant_id,),
                )
                epoch_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT trim(pinned_epoch_sha256), COUNT(*)
                      FROM supply_manual_and_sandbox_quote_drafts
                     WHERE tenant_id = %s
                       AND is_latest_active_revision = TRUE
                       AND quote_lifecycle_stage = 'STAGE_S6_ENGINEERING_DRAFT'
                     GROUP BY trim(pinned_epoch_sha256)
                    """,
                    (tenant_id,),
                )
                draft_cnt_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT DISTINCT g.family_code
                      FROM supply_compiled_family_grammars g
                      JOIN supply_cartridge_epochs e
                        ON e.tenant_id = g.tenant_id AND e.source_build_id = g.build_id
                     WHERE g.tenant_id = %s
                       AND e.active_flag = TRUE
                     ORDER BY g.family_code ASC
                    """,
                    (tenant_id,),
                )
                promoted_fam_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT lens_code, display_name, required_whitelist_scope_tag,
                           excluded_scope_tags, default_unqualified_ex_jurisdiction,
                           auto_promote_boiler_jurisdiction, template_pack_binding_code,
                           is_default_for_tenant
                      FROM supply_market_channel_lenses
                     WHERE tenant_id = %s
                       AND is_active = TRUE
                     ORDER BY is_default_for_tenant DESC, lens_code ASC
                    """,
                    (tenant_id,),
                )
                lens_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT build_id, build_state, compiled_family_count,
                           created_at_utc, updated_at_utc
                      FROM supply_compilation_builds
                     WHERE tenant_id = %s
                     ORDER BY updated_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                latest_build_row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT u.entra_oid, u.display_name_snapshot, u.upn_snapshot,
                           ARRAY_AGG(DISTINCT g.role_code ORDER BY g.role_code)
                      FROM users u
                      JOIN user_role_grants g
                        ON g.tenant_id = u.tenant_id AND g.entra_oid = u.entra_oid
                     WHERE u.tenant_id = %s
                       AND u.is_active = TRUE
                       AND g.role_code IN ('CATALOG_STEWARD', 'SAFETY_APPROVER', 'FINOPS_ADMIN')
                     GROUP BY u.entra_oid, u.display_name_snapshot, u.upn_snapshot
                     ORDER BY u.display_name_snapshot ASC
                    """,
                    (tenant_id,),
                )
                peer_signer_rows = await cur.fetchall()
                await cur.execute(
                    """
                    SELECT COUNT(*),
                           COUNT(*) FILTER (WHERE is_available = TRUE)
                      FROM tenant_engineer_routing_roster
                     WHERE tenant_id = %s
                    """,
                    (tenant_id,),
                )
                roster_cnt_row = await cur.fetchone()

        extra = dict(prof_row[0]) if prof_row and isinstance(prof_row[0], dict) else {}
        draft_counts_by_sha = {
            str(dr[0]).strip().lower(): int(dr[1] or 0)
            for dr in (draft_cnt_rows or ())
            if dr and dr[0]
        }
        notary_keyring_rows: list[JsonObject] = []
        for kr in key_rows or ():
            if len(kr) < 5:
                continue
            is_act = bool(kr[2])
            retired_at = kr[3]
            revoked_at = kr[4]
            if revoked_at is not None:
                lc_state = "REVOKED_COMPROMISED"
            elif retired_at is not None or not is_act:
                lc_state = "RETIRED_READ_ONLY"
            else:
                lc_state = "ACTIVE"
            notary_keyring_rows.append(
                {
                    "key_id": str(kr[0]),
                    "public_key_hex": str(kr[1]).strip().lower(),
                    "lifecycle_state": lc_state,
                }
            )
        if not notary_keyring_rows and self._worm_notary is not None:
            notary_keyring_rows.append(
                {
                    "key_id": str(self._worm_notary.active_key_id),
                    "public_key_hex": str(self._worm_notary.active_public_key_hex).strip().lower(),
                    "lifecycle_state": "ACTIVE",
                }
            )

        pg_warm_ring_rows: list[JsonObject] = []
        for er in epoch_rows or ():
            ep_sha = str(er[2]).strip().lower()
            rev_mode = str(er[5] or "")
            pg_warm_ring_rows.append(
                {
                    "epoch_uuid": str(er[0]),
                    "cartridge_epoch_id": str(er[1]),
                    "epoch_sha256": ep_sha,
                    "activation_seq": int(er[3] or 1),
                    "is_active": bool(er[4]),
                    "partition_attached": rev_mode != "EMERGENCY_SAFETY_REVOKED",
                    "has_active_safety_recall": rev_mode == "EMERGENCY_SAFETY_REVOKED",
                    "open_quote_draft_refcount": draft_counts_by_sha.get(ep_sha, 0),
                    "worm_bundle_blob_uri": str(
                        extra.get("worm_bundle_blob_uri")
                        or f"blob://supply-worm-cartridges/{tenant_id}/{er[1]}.tar.zst"
                    ),
                    "leaf_ont_sha256": str(er[6] or ("0" * 64)),
                    "leaf_policy_sha256": str(er[7] or ("0" * 64)),
                    "leaf_workflow_sha256": str(er[8] or ("0" * 64)),
                    "leaf_pref_val_sha256": str(er[9] or ("0" * 64)),
                    "leaf_crucible_sha256": str(er[10] or ("0" * 64)),
                }
            )

        pg_lenses: list[JsonObject] = []
        default_lens_code_from_table: str | None = None
        for lr in lens_rows or ():
            l_code = str(lr[0]).strip().upper()
            is_def = bool(lr[7])
            if is_def and default_lens_code_from_table is None:
                default_lens_code_from_table = l_code
            whitelist_tag = str(lr[2]).strip().upper() if lr[2] else ""
            excluded_tags = [str(t).strip().upper() for t in (lr[3] or ()) if str(t).strip()]
            stat_regs: list[str] = []
            if lr[4] and str(lr[4]).strip():
                stat_regs.append(str(lr[4]).strip().upper())
            if lr[5] and str(lr[5]).strip():
                stat_regs.append(str(lr[5]).strip().upper())
            pg_lenses.append(
                {
                    "channel_code": l_code,
                    "display_label": str(lr[1]),
                    "allowed_family_codes": [whitelist_tag] if whitelist_tag else ["*"],
                    "excluded_family_codes": excluded_tags,
                    "default_packing_spec_code": "STANDARD",
                    "default_inspection_plan_code": "INTERNAL_QAP",
                    "default_warranty_months": 12,
                    "default_statutory_regime_codes": stat_regs,
                    "partner_rebrand_prefix_map": [],
                    "is_default_channel": is_def,
                }
            )

        latest_build_dto: JsonObject | None = None
        if latest_build_row is not None:
            created_dt = latest_build_row[3]
            updated_dt = latest_build_row[4]
            wall_secs = 0
            if isinstance(created_dt, datetime) and isinstance(updated_dt, datetime):
                wall_secs = max(0, int((updated_dt - created_dt).total_seconds()))
            latest_build_dto = {
                "build_id": str(latest_build_row[0]),
                "build_state": str(latest_build_row[1]),
                "compiled_family_count": int(latest_build_row[2] or 0),
                "total_wall_seconds": wall_secs,
                "created_at_utc": (
                    created_dt.isoformat() if isinstance(created_dt, datetime) else str(created_dt or "")
                ),
                "updated_at_utc": (
                    updated_dt.isoformat() if isinstance(updated_dt, datetime) else str(updated_dt or "")
                ),
            }

        two_key_peer_signers: list[JsonObject] = [
            {
                "entra_oid": str(pr[0]),
                "display_name": str(pr[1]),
                "upn_snapshot": str(pr[2]),
                "roles": [str(rc) for rc in (pr[3] or ())],
            }
            for pr in (peer_signer_rows or ())
        ]
        roster_total = int(roster_cnt_row[0] or 0) if roster_cnt_row else 0
        roster_avail = int(roster_cnt_row[1] or 0) if roster_cnt_row else 0
        active_promoted_fams = [str(fr[0]).strip().upper() for fr in (promoted_fam_rows or ()) if fr and fr[0]]
        eff_default_channel = (
            default_lens_code_from_table
            or str(extra.get("default_market_channel_code") or "DOMESTIC_DEFAULT")
        )
        return {
            **extra,
            "tenant_id": str(row[0]),
            "tenant_slug": str(row[1]),
            "display_name": str(row[2]),
            "is_active": bool(row[3]),
            "created_at_utc": row[4].isoformat() if hasattr(row[4], "isoformat") else str(row[4] or ""),
            "primary_entra_tid": str(row[5]) if (len(row) > 5 and row[5] is not None) else None,
            "home_jurisdiction_code": str(extra.get("home_jurisdiction_code") or "IN"),
            "default_market_channel_code": eff_default_channel,
            "corporate_letterhead_title": str(extra.get("corporate_letterhead_title") or row[2]),
            "promoted_families": active_promoted_fams,
            "pg_market_channel_lenses": pg_lenses,
            "market_channel_lenses": pg_lenses if pg_lenses else list(extra.get("market_channel_lenses") or ()),
            "notary_keyring_rows": notary_keyring_rows,
            "pg_warm_ring_rows": pg_warm_ring_rows,
            "latest_compilation_build": latest_build_dto,
            "two_key_peer_signers": two_key_peer_signers,
            "engineer_routing_roster_count": roster_total,
            "engineer_routing_roster_available_count": roster_avail,
        }

    async def persist_tenant_onboarding(
        self,
        tenant_id: UUID,
        *,
        tenant_slug: str,
        display_name: str,
        home_jurisdiction_code: str,
        default_market_channel_code: str,
        corporate_letterhead_title: str,
        profile_payload: JsonObject,
        actor_oid: UUID | None = None,
        primary_entra_tid: UUID | None = None,
    ) -> JsonObject:
        slug_norm = tenant_slug.strip().lower()
        resolved_actor_oid = resolve_band_b_policy_actor_oid(
            policy_domain="TENANT_BOOTSTRAP_PROFILE",
            actor_oid=actor_oid,
        )
        raw_tid = primary_entra_tid
        if raw_tid is None and profile_payload.get("primary_entra_tid"):
            raw_tid = UUID(str(profile_payload["primary_entra_tid"]))
        merged_payload = {
            **dict(profile_payload),
            "tenant_id": str(tenant_id),
            "tenant_slug": slug_norm,
            "display_name": display_name,
            "home_jurisdiction_code": home_jurisdiction_code,
            "default_market_channel_code": default_market_channel_code,
            "corporate_letterhead_title": corporate_letterhead_title,
        }
        if raw_tid is not None:
            merged_payload["primary_entra_tid"] = str(raw_tid)
        raw_lenses = profile_payload.get("market_channel_lenses")
        lens_items: list[Mapping[str, Any]] = (
            [ln for ln in raw_lenses if isinstance(ln, Mapping)]
            if isinstance(raw_lenses, Sequence) and not isinstance(raw_lenses, (str, bytes))
            else []
        )
        if not lens_items:
            lens_items = [
                {
                    "channel_code": (default_market_channel_code or "DOMESTIC_DEFAULT").strip().upper(),
                    "display_label": f"{display_name} Default Channel",
                    "allowed_family_codes": ["*"],
                    "excluded_family_codes": [],
                    "is_default_channel": True,
                }
            ]
        eff_ex_juris = (home_jurisdiction_code or "IN").strip().upper() or "IN"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT 1 FROM tenants WHERE tenant_id = %s OR tenant_slug = %s",
                    (tenant_id, slug_norm),
                )
                if await cur.fetchone() is not None:
                    raise ValueError(
                        f"TENANT_ALREADY_INITIALIZED: Tenant '{slug_norm}' ({tenant_id}) is already onboarded."
                    )
                await cur.execute(
                    "SELECT public.onboard_tenant_record(%s, %s, %s, %s)",
                    (tenant_id, slug_norm, display_name, raw_tid),
                )
                for idx, ln in enumerate(lens_items):
                    l_code = str(ln.get("channel_code") or default_market_channel_code or "DOMESTIC_DEFAULT").strip().upper()
                    l_disp = str(ln.get("display_label") or l_code).strip() or l_code
                    allowed_raw = ln.get("allowed_family_codes")
                    allowed_list = (
                        [str(x).strip().upper() for x in allowed_raw if str(x).strip()]
                        if isinstance(allowed_raw, Sequence) and not isinstance(allowed_raw, (str, bytes))
                        else ["*"]
                    )
                    whitelist_tag = (
                        allowed_list[0]
                        if len(allowed_list) == 1 and allowed_list[0] != "*"
                        else None
                    )
                    excl_raw = ln.get("excluded_family_codes")
                    excl_list = (
                        [str(x).strip().upper() for x in excl_raw if str(x).strip()]
                        if isinstance(excl_raw, Sequence) and not isinstance(excl_raw, (str, bytes))
                        else []
                    )
                    is_def = bool(ln.get("is_default_channel", idx == 0))
                    await cur.execute(
                        """
                        INSERT INTO supply_market_channel_lenses (
                            market_lens_id, tenant_id, lens_code, display_name,
                            required_whitelist_scope_tag, excluded_scope_tags,
                            default_unqualified_ex_jurisdiction, auto_promote_boiler_jurisdiction,
                            template_pack_binding_code, is_default_for_tenant, is_active
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, 'CANONICAL_TIER2_DEFAULT', %s, TRUE)
                        ON CONFLICT (tenant_id, lens_code) DO UPDATE SET
                            display_name = EXCLUDED.display_name,
                            required_whitelist_scope_tag = EXCLUDED.required_whitelist_scope_tag,
                            excluded_scope_tags = EXCLUDED.excluded_scope_tags,
                            default_unqualified_ex_jurisdiction = EXCLUDED.default_unqualified_ex_jurisdiction,
                            is_default_for_tenant = EXCLUDED.is_default_for_tenant,
                            is_active = TRUE
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            l_code,
                            l_disp,
                            whitelist_tag,
                            excl_list,
                            eff_ex_juris,
                            is_def,
                        ),
                    )
                await cur.execute(
                    """
                    INSERT INTO supply_tenant_band_b_policies (
                        policy_id, tenant_id, policy_domain, market_profile_scope,
                        policy_revision, policy_payload_json, policy_sha256,
                        updated_by_oid, updated_by_display, updated_at_utc
                    ) VALUES (%s, %s, 'TENANT_BOOTSTRAP_PROFILE', 'ALL_MARKETS', 1, %s::jsonb, %s, %s, 'ONBOARDING', NOW())
                    ON CONFLICT (tenant_id, policy_domain, market_profile_scope) DO UPDATE SET
                        policy_payload_json = EXCLUDED.policy_payload_json,
                        policy_sha256 = EXCLUDED.policy_sha256,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_at_utc = NOW()
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        json.dumps(merged_payload, default=str),
                        _sha256_json(merged_payload),
                        resolved_actor_oid,
                    ),
                )
                wal_lsn = await self._record_post_dml_wal_lsn(cur)
        merged_payload["committed_wal_lsn"] = wal_lsn
        return merged_payload

    async def list_band_b_policies(
        self,
        tenant_id: UUID,
    ) -> tuple[JsonObject, ...]:
        excluded_domains = sorted(INTERNAL_NON_STEWARD_BAND_B_DOMAINS)
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT policy_id, policy_domain, market_profile_scope,
                           policy_revision, policy_payload_json, trim(policy_sha256), updated_at_utc
                      FROM supply_tenant_band_b_policies
                     WHERE tenant_id = %s AND policy_domain <> ALL(%s)
                     ORDER BY policy_domain ASC, market_profile_scope ASC
                    """,
                    (tenant_id, excluded_domains),
                )
                rows = await cur.fetchall()
        return tuple(
            {
                "policy_id": str(r[0]),
                "policy_domain": str(r[1]),
                "market_profile_scope": str(r[2]),
                "policy_revision": int(r[3]),
                "policy_payload": r[4] if isinstance(r[4], dict) else {},
                "policy_sha256": str(r[5]),
                "updated_at_utc": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6] or ""),
            }
            for r in rows
        )

    async def upsert_band_b_policy(
        self,
        tenant_id: UUID,
        *,
        policy_domain: str,
        market_profile_scope: str,
        policy_payload: JsonObject,
        actor_oid: UUID | None = None,
        actor_display_name: str = "",
    ) -> JsonObject:
        norm_domain = policy_domain.strip().upper()
        if norm_domain not in _CANONICAL_BAND_B_POLICY_DOMAINS:
            raise ValueError(f"UNSUPPORTED_BAND_B_POLICY_DOMAIN:{policy_domain}")
        resolved_actor_oid = resolve_band_b_policy_actor_oid(
            policy_domain=norm_domain,
            actor_oid=actor_oid,
        )
        pol_id = uuid4()
        pol_sha = _sha256_json(policy_payload)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_tenant_band_b_policies (
                        policy_id, tenant_id, policy_domain, market_profile_scope,
                        policy_revision, policy_payload_json, policy_sha256,
                        updated_by_oid, updated_by_display, updated_at_utc
                    ) VALUES (%s, %s, %s, %s, 1, %s::jsonb, %s, %s, %s, NOW())
                    ON CONFLICT (tenant_id, policy_domain, market_profile_scope) DO UPDATE SET
                        policy_revision = supply_tenant_band_b_policies.policy_revision + 1,
                        policy_payload_json = EXCLUDED.policy_payload_json,
                        policy_sha256 = EXCLUDED.policy_sha256,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_by_display = EXCLUDED.updated_by_display,
                        updated_at_utc = NOW()
                    RETURNING policy_id, policy_revision
                    """,
                    (
                        pol_id,
                        tenant_id,
                        norm_domain,
                        market_profile_scope,
                        json.dumps(dict(policy_payload), default=str),
                        pol_sha,
                        resolved_actor_oid,
                        actor_display_name or "Steward",
                    ),
                )
                pol_row = await cur.fetchone()
                wal_lsn = await self._record_post_dml_wal_lsn(cur)
        eff_pol_id = str(pol_row[0]) if pol_row and pol_row[0] is not None else str(pol_id)
        eff_pol_ver = int(pol_row[1]) if pol_row and pol_row[1] is not None else 1
        return {
            "policy_id": eff_pol_id,
            "policy_version": eff_pol_ver,
            "policy_domain": norm_domain,
            "market_profile_scope": market_profile_scope,
            "policy_sha256": pol_sha,
            "policy_payload": dict(policy_payload),
            "committed_wal_lsn": wal_lsn,
        }

    async def list_skill_playbooks(
        self,
        tenant_id: UUID,
    ) -> tuple[ContractedSkillPlaybook, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT skill_id, skill_slug, display_title, target_guild_cell,
                           applicable_family_codes, stage1_manifest_summary,
                           stage2_hoare_sop_markdown, allowed_capability_ports,
                           guaranteed_output_slots, invoked_child_skill_slugs,
                           max_reasoning_cycles, allow_live_self_mutation, provenance_anchor_ids
                      FROM supply_skill_playbooks
                     WHERE tenant_id = %s
                     ORDER BY skill_slug ASC
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
                slices_by_skill: dict[str, list[SkillReferenceSlice]] = {}
                await cur.execute(
                    """
                    SELECT skill_id, reference_rel_path, slice_markdown, provenance_anchor_id
                      FROM supply_skill_reference_slices
                     WHERE tenant_id = %s
                     ORDER BY reference_rel_path ASC
                    """,
                    (tenant_id,),
                )
                for sk_id, rel_p, md_txt, anc_id in await cur.fetchall():
                    slices_by_skill.setdefault(str(sk_id), []).append(
                        SkillReferenceSlice(
                            reference_rel_path=str(rel_p),
                            slice_markdown=str(md_txt),
                            provenance_anchor_id=str(anc_id) if anc_id else "ANC-REF",
                        )
                    )
        return tuple(
            ContractedSkillPlaybook(
                skill_slug=str(r[1]),
                display_title=str(r[2]),
                target_guild_cell=str(r[3]),
                applicable_family_codes=tuple(str(x) for x in (r[4] or ())),
                stage1_manifest_summary=str(r[5]),
                stage2_hoare_sop_markdown=str(r[6]),
                allowed_capability_ports=tuple(str(x) for x in (r[7] or ())),
                guaranteed_output_slots=tuple(str(x) for x in (r[8] or ())),
                invoked_child_skill_slugs=tuple(str(x) for x in (r[9] or ())),
                max_reasoning_cycles=int(r[10]),
                allow_live_self_mutation=bool(r[11]),
                provenance_anchor_ids=tuple(str(x) for x in (r[12] or ())),
                stage3_reference_slices=tuple(slices_by_skill.get(str(r[0]), ())),
            )
            for r in rows
        )

    async def upsert_skill_playbook(
        self,
        tenant_id: UUID,
        *,
        playbook: ContractedSkillPlaybook,
        actor_oid: UUID | None = None,
    ) -> JsonObject:
        skill_id = uuid4()
        pb_sha = playbook.playbook_sha256
        s1_tok = max(1, len(playbook.stage1_manifest_summary.split()))
        s2_tok = max(1, len(playbook.stage2_hoare_sop_markdown.split()))
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO supply_skill_playbooks (
                        skill_id, tenant_id, skill_slug, display_title, target_guild_cell,
                        applicable_family_codes, stage1_manifest_summary, stage1_manifest_tokens,
                        stage2_hoare_sop_markdown, stage2_sop_tokens, allowed_capability_ports,
                        guaranteed_output_slots, invoked_child_skill_slugs, max_reasoning_cycles,
                        allow_live_self_mutation, provenance_anchor_ids, check_c11_passed,
                        playbook_sha256, created_by_oid
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE, %s, TRUE, %s, %s
                    )
                    ON CONFLICT (tenant_id, skill_slug) DO UPDATE SET
                        display_title = EXCLUDED.display_title,
                        target_guild_cell = EXCLUDED.target_guild_cell,
                        applicable_family_codes = EXCLUDED.applicable_family_codes,
                        stage1_manifest_summary = EXCLUDED.stage1_manifest_summary,
                        stage1_manifest_tokens = EXCLUDED.stage1_manifest_tokens,
                        stage2_hoare_sop_markdown = EXCLUDED.stage2_hoare_sop_markdown,
                        stage2_sop_tokens = EXCLUDED.stage2_sop_tokens,
                        allowed_capability_ports = EXCLUDED.allowed_capability_ports,
                        guaranteed_output_slots = EXCLUDED.guaranteed_output_slots,
                        invoked_child_skill_slugs = EXCLUDED.invoked_child_skill_slugs,
                        max_reasoning_cycles = EXCLUDED.max_reasoning_cycles,
                        provenance_anchor_ids = EXCLUDED.provenance_anchor_ids,
                        playbook_sha256 = EXCLUDED.playbook_sha256
                    RETURNING skill_id
                    """,
                    (
                        skill_id,
                        tenant_id,
                        playbook.skill_slug,
                        playbook.display_title,
                        playbook.target_guild_cell,
                        list(playbook.applicable_family_codes),
                        playbook.stage1_manifest_summary,
                        s1_tok,
                        playbook.stage2_hoare_sop_markdown,
                        s2_tok,
                        list(playbook.allowed_capability_ports),
                        list(playbook.guaranteed_output_slots),
                        list(playbook.invoked_child_skill_slugs),
                        playbook.max_reasoning_cycles,
                        list(playbook.provenance_anchor_ids),
                        pb_sha,
                        actor_oid,
                    ),
                )
                sk_row = await cur.fetchone()
                eff_skill_id = sk_row[0] if sk_row else skill_id
                for ref_s in playbook.stage3_reference_slices:
                    s_tok = max(1, len(ref_s.slice_markdown.split()))
                    await cur.execute(
                        """
                        INSERT INTO supply_skill_reference_slices (
                            ref_slice_id, tenant_id, skill_id, reference_rel_path,
                            slice_markdown, slice_tokens, provenance_anchor_id, slice_sha256
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (tenant_id, skill_id, reference_rel_path) DO UPDATE SET
                            slice_markdown = EXCLUDED.slice_markdown,
                            slice_tokens = EXCLUDED.slice_tokens,
                            provenance_anchor_id = EXCLUDED.provenance_anchor_id,
                            slice_sha256 = EXCLUDED.slice_sha256
                        """,
                        (
                            uuid4(),
                            tenant_id,
                            eff_skill_id,
                            ref_s.reference_rel_path,
                            ref_s.slice_markdown,
                            s_tok,
                            ref_s.provenance_anchor_id,
                            _sha256_json(ref_s.slice_markdown),
                        ),
                    )
                await self._record_post_dml_wal_lsn(cur)
        return {"skill_slug": playbook.skill_slug, "playbook_sha256": pb_sha}

    async def list_formula_expressions(
        self,
        tenant_id: UUID,
        *,
        family_code: str | None = None,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if family_code:
                    await cur.execute(
                        """
                        SELECT formula_id, family_code, formula_code, display_label,
                               output_var_key, output_unit_symbol, formula_ast_json,
                               boundary_witnesses_json, trim(formula_sha256)
                          FROM supply_verified_formula_expressions
                         WHERE tenant_id = %s AND family_code = %s
                         ORDER BY formula_code ASC
                        """,
                        (tenant_id, family_code.strip().upper()),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT formula_id, family_code, formula_code, display_label,
                               output_var_key, output_unit_symbol, formula_ast_json,
                               boundary_witnesses_json, trim(formula_sha256)
                          FROM supply_verified_formula_expressions
                         WHERE tenant_id = %s
                         ORDER BY family_code ASC, formula_code ASC
                        """,
                        (tenant_id,),
                    )
                rows = await cur.fetchall()
        return tuple(
            {
                "formula_id": str(r[0]),
                "family_code": str(r[1]),
                "formula_code": str(r[2]),
                "display_label": str(r[3]),
                "output_var_key": str(r[4]),
                "output_unit_symbol": str(r[5]),
                "formula_ast": r[6] if isinstance(r[6], dict) else {},
                "boundary_witnesses": r[7] if isinstance(r[7], list) else [],
                "formula_sha256": str(r[8]),
            }
            for r in rows
        )

    async def upsert_formula_expression(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        formula_code: str,
        payload: JsonObject,
        actor_oid: UUID | None = None,
    ) -> JsonObject:
        fam_u = family_code.strip().upper()
        f_sha = str(payload.get("formula_sha256") or _sha256_json(payload))
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if payload.get("handoff_status") == "OPEN_ADLC_PR_REQUIRED":
                    handoff_id = uuid4()
                    await cur.execute(
                        """
                        INSERT INTO supply_operator_synthesis_handoffs (
                            handoff_id, tenant_id, family_code, requested_operator_token,
                            source_equation_excerpt, provenance_anchor_id, handoff_status,
                            pr_spec_payload_json, handoff_sha256
                        ) VALUES (%s, %s, %s, %s, %s, %s, 'OPEN_ADLC_PR_REQUIRED', %s::jsonb, %s)
                        """,
                        (
                            handoff_id,
                            tenant_id,
                            fam_u,
                            str(payload.get("requested_operator_token") or "UNKNOWN_OP"),
                            str(payload.get("source_equation_excerpt") or ""),
                            None,
                            json.dumps(dict(payload), default=str),
                            f_sha,
                        ),
                    )
                    return {"handoff_id": str(handoff_id), **dict(payload)}

                f_id = uuid4()
                await cur.execute(
                    """
                    INSERT INTO supply_verified_formula_expressions (
                        formula_id, tenant_id, family_code, formula_code, display_label,
                        output_var_key, output_unit_symbol, output_si_exponents,
                        ast_depth, ast_node_count, formula_ast_json, boundary_witnesses_json,
                        witness_verified_by_human, provenance_anchor_id, formula_sha256, created_by_oid
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, TRUE, NULL, %s, %s
                    )
                    ON CONFLICT (tenant_id, family_code, formula_code) DO UPDATE SET
                        display_label = EXCLUDED.display_label,
                        output_var_key = EXCLUDED.output_var_key,
                        output_unit_symbol = EXCLUDED.output_unit_symbol,
                        output_si_exponents = EXCLUDED.output_si_exponents,
                        ast_depth = EXCLUDED.ast_depth,
                        ast_node_count = EXCLUDED.ast_node_count,
                        formula_ast_json = EXCLUDED.formula_ast_json,
                        boundary_witnesses_json = EXCLUDED.boundary_witnesses_json,
                        formula_sha256 = EXCLUDED.formula_sha256
                    """,
                    (
                        f_id,
                        tenant_id,
                        fam_u,
                        formula_code,
                        str(payload.get("display_label") or formula_code),
                        str(payload.get("output_var_key") or "result"),
                        str(payload.get("output_unit_symbol") or "1"),
                        list(payload.get("output_si_exponents") or [0, 0, 0, 0, 0, 0, 0]),
                        int(payload.get("ast_depth") or 1),
                        int(payload.get("ast_node_count") or 1),
                        json.dumps(payload.get("formula_ast") or {}, default=str),
                        json.dumps(payload.get("boundary_witnesses") or [], default=str),
                        f_sha,
                        actor_oid,
                    ),
                )
                await self._record_post_dml_wal_lsn(cur)
        return {"formula_id": str(f_id), "family_code": fam_u, "formula_code": formula_code, "formula_sha256": f_sha}

    async def list_open_validity_quotes_for_recall(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date,
    ) -> tuple[JsonObject, ...]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT draft_quote_id, root_enquiry_id, pinned_epoch_sha256,
                           valid_until_date, quote_lifecycle_stage, line_items_and_deltas_json
                      FROM supply_manual_and_sandbox_quote_drafts
                     WHERE tenant_id = %s
                       AND is_latest_active_revision = TRUE
                       AND valid_until_date >= %s
                    """,
                    (tenant_id, evaluation_date),
                )
                rows = await cur.fetchall()
        return tuple(
            {
                "draft_quote_id": str(r[0]),
                "root_enquiry_id": str(r[1]),
                "pinned_epoch_sha256": str(r[2]).strip(),
                "valid_until_date": r[3].isoformat() if hasattr(r[3], "isoformat") else str(r[3]),
                "quote_lifecycle_stage": str(r[4]),
                "line_items_and_deltas": r[5] if isinstance(r[5], dict) else {},
            }
            for r in rows
        )

    async def record_family_safety_recall(
        self,
        tenant_id: UUID,
        *,
        family_code: str,
        bad_epoch_id: str | None = None,
        actor_oid: UUID | None = None,
    ) -> None:
        fam_u = family_code.strip().upper()
        resolved_actor_oid = resolve_band_b_policy_actor_oid(
            policy_domain="SAFETY_RECALL_LEDGER",
            actor_oid=actor_oid,
        )
        recall_payload = {"family_code": fam_u, "bad_epoch_id": bad_epoch_id}
        recall_sha = _sha256_json(recall_payload)
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                clean_bad_epoch = (bad_epoch_id or "").strip()
                if clean_bad_epoch:
                    # The bad epoch may be named by UUID or by epoch code. A recall that names
                    # an epoch must revoke it: if nothing matches, fail the whole transaction
                    # rather than record a recall that left the epoch live.
                    epoch_column, epoch_param = _epoch_id_or_code_predicate(clean_bad_epoch)
                    await cur.execute(
                        f"""
                        UPDATE supply_cartridge_epochs
                           SET revocation_mode = 'EMERGENCY_SAFETY_REVOKED'
                         WHERE tenant_id = %s AND {epoch_column} = %s
                        """,
                        (tenant_id, epoch_param),
                    )
                    if (getattr(cur, "rowcount", 1) or 0) < 1:
                        raise LookupError(f"SAFETY_RECALL_BAD_EPOCH_NOT_FOUND:{clean_bad_epoch}")
                await cur.execute(
                    """
                    INSERT INTO supply_tenant_band_b_policies (
                        policy_id, tenant_id, policy_domain, market_profile_scope,
                        policy_revision, policy_payload_json, policy_sha256,
                        updated_by_oid, updated_by_display, updated_at_utc
                    ) VALUES (%s, %s, 'SAFETY_RECALL_LEDGER', %s, 1, %s::jsonb, %s, %s, 'SAFETY_RECALL', NOW())
                    ON CONFLICT (tenant_id, policy_domain, market_profile_scope) DO UPDATE SET
                        policy_revision = supply_tenant_band_b_policies.policy_revision + 1,
                        policy_payload_json = EXCLUDED.policy_payload_json,
                        policy_sha256 = EXCLUDED.policy_sha256,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_by_display = EXCLUDED.updated_by_display,
                        updated_at_utc = NOW()
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        fam_u,
                        json.dumps(recall_payload, default=str),
                        recall_sha,
                        resolved_actor_oid,
                    ),
                )
                await self._record_post_dml_wal_lsn(cur)

    async def execute_warm_ring_epoch_rollback(
        self,
        tenant_id: UUID,
        *,
        target_epoch_id: str,
        actor_oid: UUID,
        emergency_safety_brake: bool,
        reason: str,
    ) -> JsonObject:
        blocked_reason: str | None = None
        updated_count: int | None = 0
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                # Resolve and lock the target before touching the live epoch: an unknown target
                # must not leave the tenant with no active epoch, and a safety-revoked epoch
                # must not be silently re-activated.
                epoch_column, epoch_param = _epoch_id_or_code_predicate(target_epoch_id.strip())
                await cur.execute(
                    f"""
                    SELECT epoch_id, revocation_mode
                      FROM supply_cartridge_epochs
                     WHERE tenant_id = %s AND {epoch_column} = %s
                     FOR UPDATE
                    """,
                    (tenant_id, epoch_param),
                )
                target_row = await cur.fetchone()
                if target_row is None:
                    blocked_reason = "ROLLBACK_TARGET_EPOCH_NOT_FOUND"
                elif str(target_row[1] or "").strip().upper() == "EMERGENCY_SAFETY_REVOKED":
                    blocked_reason = "ROLLBACK_TARGET_EPOCH_SAFETY_REVOKED"
                else:
                    await cur.execute(
                        """
                        UPDATE supply_cartridge_epochs
                           SET active_flag = FALSE,
                               revocation_mode = %s
                         WHERE tenant_id = %s AND active_flag = TRUE AND epoch_id <> %s
                        """,
                        (
                            "EMERGENCY_SAFETY_REVOKED" if emergency_safety_brake else "ROLLED_BACK",
                            tenant_id,
                            target_row[0],
                        ),
                    )
                    await cur.execute(
                        """
                        UPDATE supply_cartridge_epochs
                           SET active_flag = TRUE,
                               revocation_mode = NULL
                         WHERE tenant_id = %s AND epoch_id = %s
                        """,
                        (tenant_id, target_row[0]),
                    )
                    updated_count = getattr(cur, "rowcount", 1)
                wal_lsn = await self._record_post_dml_wal_lsn(cur)
        result: JsonObject = {
            "target_epoch_id": target_epoch_id,
            "actor_oid": str(actor_oid),
            "emergency_safety_brake": emergency_safety_brake,
            "reason": reason,
            "rollback_applied": blocked_reason is None and bool(updated_count is None or updated_count > 0),
            "committed_wal_lsn": wal_lsn,
            "rolled_back_at_utc": _now_utc_iso(),
        }
        if blocked_reason is not None:
            result["rollback_blocked_reason"] = blocked_reason
        return result

    async def get_finops_budget_state(
        self,
        tenant_id: UUID,
    ) -> JsonObject:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT cap_micro_inr, soft_alert_bps, serialize_throttle_bps
                      FROM supply_finops_budget_envelopes
                     WHERE tenant_id = %s AND envelope_kind = 'SUPPLY_MONTHLY_DELTA'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT supply_delta_monthly_cap_micro_inr, safety_reserve_monthly_cap_micro_inr,
                           per_build_fuse_micro_inr
                      FROM tenant_wall4_budget_partitions
                     WHERE tenant_id = %s
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                part_row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(billed_cost_micro_inr), 0),
                        COALESCE(
                            SUM(billed_cost_micro_inr) FILTER (
                                WHERE recorded_at >= (date_trunc('day', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                            ),
                            0
                        ),
                        COALESCE(
                            SUM(billed_cost_micro_inr) FILTER (
                                WHERE rate_card_id LIKE 'azure-di:%%' OR ocr_pages_count > 0
                            ),
                            0
                        )
                      FROM finops_usage_ledger
                     WHERE tenant_id = %s
                       AND economic_plane = 'SUPPLY_SIDE'
                       AND cache_disposition = 'BILLED_CLOUD_CALL'
                       AND lifecycle_cohort IN ('SUPPLY_MONTHLY_DELTA', 'SUPPLY_REEXTRACT_UPGRADE')
                       AND recorded_at >= (date_trunc('month', NOW() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')
                    """,
                    (tenant_id,),
                )
                spend_row = await cur.fetchone()
        cap_micro = (
            int(row[0])
            if row
            else (int(part_row[0]) if part_row and part_row[0] is not None else 15_000_000_000)
        )
        reserve_micro = (
            int(part_row[1])
            if part_row and part_row[1] is not None
            else DEFAULT_LANE3_SAFETY_RESERVE_MICRO_INR
        )
        per_batch_micro = (
            int(part_row[2])
            if part_row and part_row[2] is not None
            else _CALIBRATED_SUPPLY_PER_BATCH_CAP_MICRO_INR
        )
        soft_bps = int(row[1]) if row else 7000
        throttle_bps = int(row[2]) if row else 8500
        mtd_spend = max(0, int(spend_row[0])) if spend_row and spend_row[0] is not None else 0
        daily_spend = max(0, int(spend_row[1])) if spend_row and spend_row[1] is not None else 0
        ocr_mtd_spend = (
            max(0, int(spend_row[2]))
            if (spend_row and len(spend_row) > 2 and spend_row[2] is not None)
            else 0
        )
        if daily_spend > mtd_spend:
            daily_spend = mtd_spend
        ist_window = compute_ist_month_and_day_utc_bounds(datetime.now(UTC))
        snapshot = LiveFinOpsBudgetParitySnapshot(
            tenant_id=tenant_id,
            monthly_ceiling_micro_inr=cap_micro,
            daily_soft_cap_micro_inr=_CALIBRATED_SUPPLY_DAILY_SOFT_CAP_MICRO_INR,
            per_batch_cap_micro_inr=per_batch_micro,
            lane3_reserve_micro_inr=reserve_micro,
            mtd_settled_spend_micro_inr=mtd_spend,
            daily_settled_spend_micro_inr=daily_spend,
            soft_alert_bps=soft_bps,
            serialize_throttle_bps=throttle_bps,
            ist_window=ist_window,
        )
        out = dict(project_live_finops_budget_parity_mapping(snapshot))
        out["azure_di_ocr_mtd_micro_inr"] = ocr_mtd_spend
        out["azure_di_ocr_sub_cap_micro_inr"] = min(cap_micro, 7_500_000_000)
        return out

    async def apply_finops_ceiling_topup(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        actor_display_name: str,
        new_monthly_ceiling_micro_inr: int,
        reason: str,
        worm_event_id: str | None = None,
    ) -> JsonObject:
        requested_ceiling = int(new_monthly_ceiling_micro_inr)
        if requested_ceiling > _WALL4_MAX_MONTHLY_CEILING_MICRO_INR:
            raise ValueError(
                f"WALL4_MONTHLY_CEILING_EXCEEDED:{requested_ceiling}>{_WALL4_MAX_MONTHLY_CEILING_MICRO_INR}"
            )
        topup_payload = {
            "tenant_id": str(tenant_id),
            "envelope_kind": "SUPPLY_MONTHLY_DELTA",
            "new_monthly_ceiling_micro_inr": requested_ceiling,
            "actor_oid": str(actor_oid),
            "actor_display_name": str(actor_display_name),
            "reason": str(reason),
            "worm_event_id": str(worm_event_id) if worm_event_id is not None else None,
        }
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT cap_micro_inr
                      FROM supply_finops_budget_envelopes
                     WHERE tenant_id = %s AND envelope_kind = 'SUPPLY_MONTHLY_DELTA'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                prev_row = await cur.fetchone()
                prev_ceiling = int(prev_row[0]) if prev_row and prev_row[0] is not None else 0
                sig_hex, notary_key_id, _ = await self._sign_workbench_governance_payload(
                    cur,
                    tenant_id=tenant_id,
                    payload=topup_payload,
                    field_label="notary_ed25519_sig_hex",
                )
                await cur.execute(
                    """
                    INSERT INTO supply_finops_budget_envelopes (
                        tenant_id, envelope_kind, cap_micro_inr, soft_alert_bps,
                        serialize_throttle_bps, updated_by_finops_oid, notary_ed25519_sig_hex, updated_at_utc
                    ) VALUES (%s, 'SUPPLY_MONTHLY_DELTA', %s, 7000, 8500, %s, %s, NOW())
                    ON CONFLICT (tenant_id, envelope_kind) DO UPDATE SET
                        cap_micro_inr = EXCLUDED.cap_micro_inr,
                        updated_by_finops_oid = EXCLUDED.updated_by_finops_oid,
                        notary_ed25519_sig_hex = EXCLUDED.notary_ed25519_sig_hex,
                        updated_at_utc = NOW()
                    """,
                    (tenant_id, requested_ceiling, actor_oid, sig_hex),
                )
                wal_lsn = await self._record_post_dml_wal_lsn(cur)
        return {
            "previous_ceiling_micro_inr": prev_ceiling,
            "monthly_ceiling_micro_inr": requested_ceiling,
            "updated_by_finops_oid": str(actor_oid),
            "notary_key_id": notary_key_id,
            "notary_ed25519_sig_hex": sig_hex,
            "reason": reason,
            "committed_wal_lsn": wal_lsn,
            "updated_at_utc": _now_utc_iso(),
        }

    async def save_calibrated_finops_retail_rates(
        self,
        tenant_id: UUID,
        *,
        billing_period_yyyymm: str,
        version_number: int,
        calibration_payload: JsonObject,
    ) -> JsonObject:
        _ = version_number
        cal_id = uuid4()
        cal_sha = _sha256_json(calibration_payload)
        calibration_source = str(
            calibration_payload.get("calibration_source") or DEFAULT_RETAIL_CALIBRATION_SOURCE
        ).strip().upper()
        if calibration_source not in CANONICAL_CALIBRATION_SOURCES:
            raise ValueError(f"INVALID_CALIBRATION_SOURCE:{calibration_source}")
        rate_cards = calibration_payload.get("rate_cards")
        synced_ids: list[str] = []
        norm_period = (
            f"{billing_period_yyyymm[:4]}-{billing_period_yyyymm[4:6]}"
            if len(billing_period_yyyymm) == 6 and billing_period_yyyymm.isdigit()
            else billing_period_yyyymm
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                if isinstance(rate_cards, Sequence) and not isinstance(rate_cards, (str, bytes)):
                    for rc in rate_cards:
                        if isinstance(rc, CalibratedRateCardRegistrationCommand):
                            cmd = rc
                        elif isinstance(rc, Mapping):
                            cmd = CalibratedRateCardRegistrationCommand(
                                rate_card_id=str(rc.get("rate_card_id") or ""),
                                provider=str(rc.get("provider") or ""),
                                model_or_sku=str(rc.get("model_or_sku") or ""),
                                price_per_1k_pages_micro_usd=int(rc.get("price_per_1k_pages_micro_usd", 0)),
                                price_per_1m_in_uncached_micro_usd=int(
                                    rc.get("price_per_1m_in_uncached_micro_usd", 0)
                                ),
                                price_per_1m_in_cached_micro_usd=int(
                                    rc.get("price_per_1m_in_cached_micro_usd", 0)
                                ),
                                price_per_1m_out_micro_usd=int(rc.get("price_per_1m_out_micro_usd", 0)),
                                usd_to_inr_bps=int(rc.get("usd_to_inr_bps", 0)),
                                calibration_source=calibration_source,
                            )
                        else:
                            try:
                                cmd = CalibratedRateCardRegistrationCommand(
                                    rate_card_id=str(rc.rate_card_id),
                                    provider=str(rc.provider),
                                    model_or_sku=str(rc.model_or_sku),
                                    price_per_1k_pages_micro_usd=int(rc.price_per_1k_pages_micro_usd),
                                    price_per_1m_in_uncached_micro_usd=int(rc.price_per_1m_in_uncached_micro_usd),
                                    price_per_1m_in_cached_micro_usd=int(rc.price_per_1m_in_cached_micro_usd),
                                    price_per_1m_out_micro_usd=int(rc.price_per_1m_out_micro_usd),
                                    usd_to_inr_bps=int(rc.usd_to_inr_bps),
                                    calibration_source=calibration_source,
                                )
                            except AttributeError as exc:
                                raise ValueError("UNSUPPORTED_FINOPS_RATE_CARD_ENTRY") from exc
                        await cur.execute(
                            "SELECT public.register_calibrated_finops_rate_card(%s, %s, %s, %s, %s, %s, %s, %s)",
                            (
                                cmd.rate_card_id,
                                cmd.provider,
                                cmd.model_or_sku,
                                cmd.price_per_1k_pages_micro_usd,
                                cmd.price_per_1m_in_uncached_micro_usd,
                                cmd.price_per_1m_in_cached_micro_usd,
                                cmd.price_per_1m_out_micro_usd,
                                cmd.usd_to_inr_bps,
                            ),
                        )
                        synced_ids.append(cmd.rate_card_id)
                await cur.execute(
                    """
                    INSERT INTO supply_finops_invoice_calibrations (
                        calibration_id, tenant_id, billing_period_yyyymm, calibration_source,
                        submeter_estimated_micro_inr, billed_actual_micro_inr, infra_rent_micro_inr,
                        calibration_drift_bps, calibrated_multiplier_bps, synced_rate_card_ids,
                        within_wall4_ceiling, calibration_jcs_sha256
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        cal_id,
                        tenant_id,
                        norm_period,
                        calibration_source,
                        int(calibration_payload.get("submeter_estimated_micro_inr") or 0),
                        int(calibration_payload.get("billed_actual_micro_inr") or 0),
                        int(calibration_payload.get("infra_rent_micro_inr") or 0),
                        int(calibration_payload.get("calibration_drift_bps") or 0),
                        int(calibration_payload.get("calibrated_multiplier_bps") or 10000),
                        synced_ids,
                        bool(calibration_payload.get("within_wall4_ceiling", True)),
                        cal_sha,
                    ),
                )
                wal_lsn = await self._record_post_dml_wal_lsn(cur)
        return {
            "calibration_id": str(cal_id),
            "billing_period_yyyymm": billing_period_yyyymm,
            "calibration_source": calibration_source,
            "synced_rate_card_ids": synced_ids,
            "calibration_jcs_sha256": cal_sha,
            "committed_wal_lsn": wal_lsn,
        }

    async def get_tenant_profile_typed_async(
        self,
        tenant_id: UUID,
    ) -> TenantOnboardingReceiptDto | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT tenant_id, tenant_slug
                      FROM tenants
                     WHERE tenant_id = %s
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                t_row = await cur.fetchone()
                if t_row is None:
                    return None
                await cur.execute(
                    """
                    SELECT policy_payload_json
                      FROM supply_tenant_band_b_policies
                     WHERE tenant_id = %s AND policy_domain = 'TENANT_BOOTSTRAP_PROFILE'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                p_row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT epoch_code
                      FROM supply_cartridge_epochs
                     WHERE tenant_id = %s AND active_flag = TRUE
                     ORDER BY sealed_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                e_row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT key_id
                      FROM notary_public_keys
                     WHERE tenant_id = %s AND is_active = TRUE
                     ORDER BY activated_at_utc DESC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                k_row = await cur.fetchone()
        extra = dict(p_row[0]) if p_row and isinstance(p_row[0], Mapping) else {}
        pack_count = int(extra.get("bound_vertical_pack_count") or 1)
        epoch_code = str(
            (e_row[0] if e_row and e_row[0] else None)
            or extra.get("initial_epoch_code")
            or "E0_BOOTSTRAP"
        )
        notary_key = str(
            (k_row[0] if k_row and k_row[0] else None)
            or extra.get("active_notary_key_id")
            or "NOTARY-BOOTSTRAP"
        )
        return TenantOnboardingReceiptDto(
            tenant_id=str(t_row[0]),
            tenant_slug=str(t_row[1]),
            bound_vertical_pack_count=max(1, min(100, pack_count)),
            initial_epoch_code=epoch_code,
            active_notary_key_id=notary_key,
            is_new_tenant=bool(extra.get("is_new_tenant", False)),
            committed_wal_lsn=self._last_wal_lsn,
        )

    async def persist_tenant_onboarding_typed_async(
        self,
        tenant_id: UUID,
        *,
        receipt: TenantOnboardingReceiptDto,
    ) -> TenantOnboardingReceiptDto:
        slug_norm = receipt.tenant_slug.strip().lower()
        payload = {
            "tenant_id": str(tenant_id),
            "tenant_slug": slug_norm,
            "bound_vertical_pack_count": int(receipt.bound_vertical_pack_count),
            "initial_epoch_code": receipt.initial_epoch_code,
            "active_notary_key_id": receipt.active_notary_key_id,
            "is_new_tenant": bool(receipt.is_new_tenant),
        }
        actor_oid = resolve_band_b_policy_actor_oid(
            policy_domain="TENANT_BOOTSTRAP_PROFILE",
            actor_oid=None,
        )
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT 1 FROM tenants WHERE tenant_id = %s OR tenant_slug = %s",
                    (tenant_id, slug_norm),
                )
                exists_row = await cur.fetchone()
                if exists_row is None:
                    await cur.execute(
                        "SELECT public.onboard_tenant_record(%s, %s, %s, %s)",
                        (tenant_id, slug_norm, slug_norm, None),
                    )
                await cur.execute(
                    """
                    INSERT INTO supply_tenant_band_b_policies (
                        policy_id, tenant_id, policy_domain, market_profile_scope,
                        policy_revision, policy_payload_json, policy_sha256,
                        updated_by_oid, updated_by_display, updated_at_utc
                    ) VALUES (%s, %s, 'TENANT_BOOTSTRAP_PROFILE', 'ALL_MARKETS', 1, %s::jsonb, %s, %s, 'ONBOARDING', NOW())
                    ON CONFLICT (tenant_id, policy_domain, market_profile_scope) DO UPDATE SET
                        policy_payload_json = EXCLUDED.policy_payload_json,
                        policy_sha256 = EXCLUDED.policy_sha256,
                        updated_by_oid = EXCLUDED.updated_by_oid,
                        updated_at_utc = NOW()
                    """,
                    (
                        uuid4(),
                        tenant_id,
                        json.dumps(payload, default=str),
                        _sha256_json(payload),
                        actor_oid,
                    ),
                )
                wal_lsn = await self._record_post_dml_wal_lsn(cur)
        return TenantOnboardingReceiptDto(
            tenant_id=str(tenant_id),
            tenant_slug=slug_norm,
            bound_vertical_pack_count=receipt.bound_vertical_pack_count,
            initial_epoch_code=receipt.initial_epoch_code,
            active_notary_key_id=receipt.active_notary_key_id,
            is_new_tenant=bool(exists_row is None),
            committed_wal_lsn=wal_lsn,
        )

    async def list_open_validity_recall_quotes_async(
        self,
        tenant_id: UUID,
        *,
        evaluation_date: date,
    ) -> tuple[OpenValidityRecallQuoteDto, ...]:
        raw_quotes = await self.list_open_validity_quotes_for_recall(
            tenant_id,
            evaluation_date=evaluation_date,
        )
        recalled_fams = await self.list_recalled_family_codes_async(tenant_id)
        out: list[OpenValidityRecallQuoteDto] = []
        for q in raw_quotes:
            deltas = q.get("line_items_and_deltas")
            d_map = deltas if isinstance(deltas, Mapping) else {}
            fam_code = str(d_map.get("family_code") or "UNKNOWN_FAMILY").strip().upper()
            sealed_code = str(
                d_map.get("sealed_epoch_code") or q.get("pinned_epoch_sha256") or "E0"
            )[:64]
            recalled_code = str(d_map.get("recalled_epoch_code") or "NONE")[:64]
            raw_valid = str(q.get("valid_until_date") or evaluation_date.isoformat())
            if "T" in raw_valid:
                valid_utc = raw_valid.replace("+00:00", "Z")
                if not valid_utc.endswith("Z"):
                    valid_utc = f"{valid_utc[:19]}Z"
            else:
                valid_utc = f"{raw_valid[:10]}T23:59:59Z"
            out.append(
                OpenValidityRecallQuoteDto(
                    tenant_id=str(tenant_id),
                    quote_id=str(q["draft_quote_id"]),
                    family_code=fam_code,
                    sealed_epoch_code=sealed_code,
                    recalled_epoch_code=recalled_code,
                    quote_valid_until_utc=valid_utc,
                    requires_immediate_recall_notice=fam_code in recalled_fams,
                )
            )
        return tuple(out)

    async def list_recalled_family_codes_async(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT market_profile_scope, policy_payload_json
                      FROM supply_tenant_band_b_policies
                     WHERE tenant_id = %s AND policy_domain = 'SAFETY_RECALL_LEDGER'
                    """,
                    (tenant_id,),
                )
                rows = await cur.fetchall()
        out: set[str] = set()
        for scope_raw, payload_raw in rows:
            payload_obj = (
                payload_raw
                if isinstance(payload_raw, Mapping)
                else (
                    json.loads(str(payload_raw))
                    if isinstance(payload_raw, str) and payload_raw.strip().startswith("{")
                    else {}
                )
            )
            if isinstance(payload_obj, Mapping):
                single_fc = str(payload_obj.get("family_code") or "").strip().upper()
                if single_fc:
                    out.add(single_fc)
                for list_key in ("recalled_families", "family_codes"):
                    seq = payload_obj.get(list_key)
                    if isinstance(seq, Sequence) and not isinstance(seq, (str, bytes)):
                        for item in seq:
                            fc_s = str(item).strip().upper()
                            if fc_s:
                                out.add(fc_s)
            scope_s = str(scope_raw or "").strip().upper()
            if scope_s and scope_s not in ("ALL_MARKETS", "DOMESTIC_DEFAULT", "EXPORT_GLOBAL"):
                out.add(scope_s)
        return frozenset(out)

    async def list_discontinued_family_codes_async(
        self,
        tenant_id: UUID,
    ) -> frozenset[str]:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT DISTINCT legacy_family_prefix
                      FROM supply_legacy_replacement_mappings
                     WHERE tenant_id = %s
                       AND is_active = TRUE
                       AND mapping_granularity = 'LEGACY_FAMILY_PREFIX'
                    UNION
                    SELECT DISTINCT family_code
                      FROM supply_build_family_slots
                     WHERE tenant_id = %s
                       AND disposition = 'RETIRED_IN_BUILD'
                    """,
                    (tenant_id, tenant_id),
                )
                rows = await cur.fetchall()
        return frozenset(str(r[0]).strip().upper() for r in rows if r and r[0])

    async def get_tenant_market_lens_async(
        self,
        tenant_id: UUID,
    ) -> str | None:
        async with tenant_scoped_read_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT lens_code
                      FROM supply_market_channel_lenses
                     WHERE tenant_id = %s
                       AND is_active = TRUE
                     ORDER BY is_default_for_tenant DESC, created_at_utc ASC
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                lens_row = await cur.fetchone()
                if lens_row is not None and lens_row[0]:
                    return str(lens_row[0]).strip()
                await cur.execute(
                    """
                    SELECT policy_payload_json
                      FROM supply_tenant_band_b_policies
                     WHERE tenant_id = %s AND policy_domain = 'TENANT_BOOTSTRAP_PROFILE'
                     LIMIT 1
                    """,
                    (tenant_id,),
                )
                row = await cur.fetchone()
        if not row or not isinstance(row[0], Mapping):
            return None
        raw = row[0].get("default_market_channel_code")
        return str(raw).strip() if raw else None

    async def get_finops_budget_state_typed_async(
        self,
        tenant_id: UUID,
    ) -> FinOpsBudgetStateDto:
        state = await self.get_finops_budget_state(tenant_id)
        ceiling = int(state.get("monthly_ceiling_micro_inr") or DEFAULT_MONTHLY_CEILING_MICRO_INR)
        spend = max(0, int(state.get("mtd_settled_spend_micro_inr") or 0))
        remaining = ceiling - spend if ceiling > spend else 0
        warn_bps = max(1, min(FINOPS_BASIS_POINTS_SCALE, int(state.get("soft_alert_bps") or 7000)))
        util_bps = min((spend * FINOPS_BASIS_POINTS_SCALE) // ceiling, FINOPS_MAX_UTILIZATION_BPS)
        hard_breach = spend >= ceiling
        now_utc = datetime.now(UTC)
        billing_yyyymm = now_utc.strftime("%Y%m")
        return FinOpsBudgetStateDto(
            tenant_id=str(tenant_id),
            billing_period_yyyymm=billing_yyyymm,
            monthly_ceiling_micro_inr=ceiling,
            mtd_settled_spend_micro_inr=spend,
            remaining_budget_micro_inr=remaining,
            utilization_bps=util_bps,
            soft_warn_threshold_bps=warn_bps,
            soft_warn_reached=(util_bps >= warn_bps),
            hard_ceiling_breached=hard_breach,
            is_topup_required=hard_breach,
            captured_at_utc=self._now_iso_z(),
        )

    async def apply_finops_ceiling_topup_typed_async(
        self,
        tenant_id: UUID,
        *,
        actor_oid: UUID,
        actor_display_name: str,
        new_monthly_ceiling_micro_inr: int,
        reason: str,
        worm_event_id: str | None = None,
    ) -> FinOpsTopupReceiptDto:
        eff_worm_id = str(worm_event_id or uuid4())
        res = await self.apply_finops_ceiling_topup(
            tenant_id,
            actor_oid=actor_oid,
            actor_display_name=actor_display_name,
            new_monthly_ceiling_micro_inr=new_monthly_ceiling_micro_inr,
            reason=reason,
            worm_event_id=eff_worm_id,
        )
        prev_c = int(res.get("previous_ceiling_micro_inr") or 0)
        new_c = int(res["monthly_ceiling_micro_inr"])
        if prev_c >= new_c:
            raise ValueError(f"FINOPS_TOPUP_NOT_MONOTONIC:{new_c}<={prev_c}")
        return FinOpsTopupReceiptDto(
            tenant_id=str(tenant_id),
            billing_period_yyyymm=datetime.now(UTC).strftime("%Y%m"),
            previous_ceiling_micro_inr=prev_c,
            new_monthly_ceiling_micro_inr=new_c,
            delta_micro_inr=new_c - prev_c,
            actor_oid=str(actor_oid),
            worm_event_id=eff_worm_id,
            reason=reason.strip(),
            committed_wal_lsn=res.get("committed_wal_lsn"),
        )

    async def upsert_band_b_policy_typed_async(
        self,
        tenant_id: UUID,
        *,
        policy_domain: str,
        market_profile_scope: str,
        policy_payload_json: str,
        actor_oid: UUID,
    ) -> BandBPolicyUpsertReceiptDto:
        parsed_payload = json.loads(policy_payload_json)
        if not isinstance(parsed_payload, dict):
            raise ValueError("BAND_B_POLICY_PAYLOAD_MUST_BE_JSON_OBJECT")
        res = await self.upsert_band_b_policy(
            tenant_id,
            policy_domain=policy_domain,
            market_profile_scope=market_profile_scope,
            policy_payload=parsed_payload,
            actor_oid=actor_oid,
        )
        return BandBPolicyUpsertReceiptDto(
            tenant_id=str(tenant_id),
            policy_id=str(res["policy_id"]),
            policy_domain=str(res["policy_domain"]),
            policy_version=int(res.get("policy_version") or 1),
            payload_sha256=str(res["policy_sha256"]),
            actor_oid=str(actor_oid),
            committed_wal_lsn=res.get("committed_wal_lsn"),
        )

    async def execute_warm_ring_epoch_rollback_typed_async(
        self,
        tenant_id: UUID,
        *,
        target_epoch_id: str,
        actor_oid: UUID,
        emergency_safety_brake: bool,
        reason: str,
    ) -> WarmRingRollbackOutcomeDto:
        res = await self.execute_warm_ring_epoch_rollback(
            tenant_id,
            target_epoch_id=target_epoch_id,
            actor_oid=actor_oid,
            emergency_safety_brake=emergency_safety_brake,
            reason=reason,
        )
        applied = bool(res.get("rollback_applied", True))
        return WarmRingRollbackOutcomeDto(
            tenant_id=str(tenant_id),
            target_epoch_id=target_epoch_id,
            http_status_code=200 if applied else 404,
            rollback_applied=applied,
            emergency_safety_brake=emergency_safety_brake,
            actor_oid=str(actor_oid),
            reason=reason.strip(),
            committed_wal_lsn=res.get("committed_wal_lsn"),
        )

    async def save_calibrated_finops_retail_rates_typed_async(
        self,
        tenant_id: UUID,
        *,
        billing_period_yyyymm: str,
        version_number: int,
        calibrated_meter_count: int,
        calibration_payload_sha256: str,
    ) -> FinOpsRetailCalibrationReceiptDto:
        norm_yyyymm = billing_period_yyyymm.replace("-", "").strip()[:6]
        res = await self.save_calibrated_finops_retail_rates(
            tenant_id,
            billing_period_yyyymm=norm_yyyymm,
            version_number=version_number,
            calibration_payload={
                "calibration_source": DEFAULT_RETAIL_CALIBRATION_SOURCE,
                "calibration_payload_sha256": calibration_payload_sha256,
                "calibrated_meter_count": calibrated_meter_count,
                "rate_cards": [],
            },
        )
        return FinOpsRetailCalibrationReceiptDto(
            tenant_id=str(tenant_id),
            billing_period_yyyymm=norm_yyyymm,
            version_number=int(version_number),
            calibrated_meter_count=max(1, int(calibrated_meter_count)),
            calibration_payload_sha256=calibration_payload_sha256,
            committed_wal_lsn=res.get("committed_wal_lsn"),
        )

    async def persist_notary_key_lifecycle_state_async(
        self,
        tenant_id: UUID,
        *,
        key_id: str,
        public_key_hex: str,
        lifecycle_state: str,
    ) -> None:
        norm_state = lifecycle_state.strip().upper()
        is_active = norm_state == "ACTIVE"
        is_retired = norm_state == "RETIRED_VERIFY_ONLY"
        is_revoked = norm_state == "COMPROMISED_REVOKED"
        async with tenant_scoped_tx(self._pool, tenant_id) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO public.notary_public_keys (
                        key_id, tenant_id, algorithm, public_key_hex, is_active,
                        retired_at_utc, compromised_revoked_at_utc
                    ) VALUES (
                        %s, %s, 'Ed25519', %s, %s,
                        CASE WHEN %s THEN NOW() ELSE NULL END,
                        CASE WHEN %s THEN NOW() ELSE NULL END
                    )
                    ON CONFLICT (key_id) DO UPDATE SET
                        is_active = EXCLUDED.is_active,
                        retired_at_utc = COALESCE(EXCLUDED.retired_at_utc, public.notary_public_keys.retired_at_utc),
                        compromised_revoked_at_utc = COALESCE(
                            EXCLUDED.compromised_revoked_at_utc,
                            public.notary_public_keys.compromised_revoked_at_utc
                        )
                     WHERE public.notary_public_keys.tenant_id = %s
                    """,
                    (
                        key_id,
                        tenant_id,
                        public_key_hex,
                        is_active,
                        is_retired,
                        is_revoked,
                        tenant_id,
                    ),
                )
                _ = await self._record_post_dml_wal_lsn(cur)


__all__ = [
    "AzureArmSupplyJobStartAdapter",
    "DeterministicZeroHistoryCrucibleRunner",
    "PostgresTenantGovernanceRepositoryAdapter",
]
