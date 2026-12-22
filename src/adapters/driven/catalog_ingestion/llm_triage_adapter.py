"""Driven Adapter B (`Fork F6 = Option A`, Dormant Until `AZ-3`): Zero-SDK Strict-JSON-Schema HTTP LLM Triage Engine (`Q-S1P-10`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence x Col 1: Pure `httpx` + `jsonschema` Adapter (`0` `openai` SDK, `0` Floats in Core)]
- Is It a Sidecar?: NO (activates only when `SUPPLY_TRIAGE_ADAPTER=llm_strict_http` + `AZURE_FOUNDRY_SUPPLY_ENDPOINT` / `AZURE_FOUNDRY_TRIAGE_ENDPOINT` are set).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import hashlib
import json
import os

from src.adapters.driven.catalog_ingestion.structural_triage_adapter import (
    StructuralDigestAndAnchorCorpusTriageAdapter,
)
from src.core.contexts.catalog_stewardship.ingestion.brand_watermark_policy import resolve_cover_title
from src.core.contexts.catalog_stewardship.ingestion.corpus_triage_policy import (
    ArtifactTriageDigestInput,
    AuthorityLevel,
    EvidenceBand,
    GenerativeSlotDensityScore,
    MarketScopeTag,
    PageTriageDigestSnippet,
    ProposedArtifactSlice,
    SixDomainAuthorityVector,
    SliceAuthorityRole,
    SliceTopology,
    SourceTriageProposal,
    TierAHintDelta,
    TriageOutcomeStatus,
    compute_and_enforce_triage_invariants,
    default_authority_vector_for_role,
    extract_generative_slot_density_from_pages,
)
from src.core.shared_kernel.runtime_environment import evaluate_is_cloud_environment
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.supply.supply_cover_noise_contracts import (
    CorpusCoverFrequencySnapshot,
    CoverAnchorCandidate,
    TenantCoverNoisePolicy,
)
from src.core.shared_kernel.telemetry_context import parse_or_mint_w3c_trace_ids
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes
from src.core.ports.driven.corpus_triage_ports import SupplyCorpusTriagePort


def _enforce_openai_strict_recursive(node: dict[str, object]) -> dict[str, object]:
    """Post-processes a JSON Schema dict into OpenAI `strict: true` closed-world form (`Q-S1P-10 L288-337`)."""
    out = dict(node)
    if out.get("type") == "object" or "properties" in out:
        props_raw = out.get("properties")
        props = dict(props_raw) if isinstance(props_raw, dict) else {}
        out["properties"] = {
            str(k): _enforce_openai_strict_recursive(v)
            for k, v in props.items()
            if isinstance(v, dict)
        }
        out["required"] = list(out["properties"].keys())
        out["additionalProperties"] = False
    if "items" in out and isinstance(out["items"], dict):
        out["items"] = _enforce_openai_strict_recursive(out["items"])
    if "$defs" in out and isinstance(out["$defs"], dict):
        out["$defs"] = {
            str(k): _enforce_openai_strict_recursive(v)
            for k, v in out["$defs"].items()
            if isinstance(v, dict)
        }
    return out


def compile_openai_strict_schema() -> tuple[dict[str, object], str]:
    """Boot-time compiler producing anchor-cited v2 `(WIRE_TRIAGE_SCHEMA, WIRE_SCHEMA_SHA256)` (`0` wire float/int conf!)."""
    auth_enum = [lvl.value for lvl in AuthorityLevel]
    role_enum = [r.value for r in SliceAuthorityRole]
    topo_enum = [t.value for t in SliceTopology]
    market_enum = [m.value for m in MarketScopeTag]
    band_enum = [b.value for b in EvidenceBand]

    raw_schema: dict[str, object] = {
        "type": "object",
        "properties": {
            "evidence_band": {"type": "string", "enum": band_enum},
            "has_lexical_typo_correction": {"type": "boolean"},
            "is_multi_family_compendium_split": {"type": "boolean"},
            "has_authority_conflict_with_existing": {"type": "boolean"},
            "detected_languages": {"type": "array", "items": {"type": "string"}},
            "triage_rationale_summary": {"type": "string"},
            "proposed_slices": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "properties": {
                        "target_family_code": {"type": "string", "minLength": 1},
                        "variant_partition_key": {"type": "string", "minLength": 1},
                        "slice_role": {"type": "string", "enum": role_enum},
                        "slice_topology": {"type": "string", "enum": topo_enum},
                        "unit_indices": {
                            "type": "array",
                            "minItems": 1,
                            "items": {"type": "integer", "minimum": 1},
                        },
                        "display_title": {"type": ["string", "null"]},
                        "title_anchor_id": {"type": ["string", "null"]},
                        "english_routing_phrases": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "family_selector_hint": {"type": ["string", "null"]},
                        "market_scope_tags": {
                            "type": "array",
                            "minItems": 1,
                            "items": {"type": "string", "enum": market_enum},
                        },
                        "authority_vector": {
                            "type": "object",
                            "properties": {
                                "t_grammar": {"type": "string", "enum": auth_enum},
                                "t_physics": {"type": "string", "enum": auth_enum},
                                "t_statutory": {"type": "string", "enum": auth_enum},
                                "t_accessories": {"type": "string", "enum": auth_enum},
                                "t_marketing": {"type": "string", "enum": auth_enum},
                                "t_enclosure": {"type": "string", "enum": auth_enum},
                            },
                        },
                        "cited_block_lexoranks": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "supersedes_artifact_id": {"type": ["string", "null"]},
                        "suggested_variant_partition_key": {"type": ["string", "null"]},
                        "rationale_summary": {"type": "string"},
                    },
                },
            },
        },
    }
    strict_schema = _enforce_openai_strict_recursive(raw_schema)
    schema_sha = hashlib.sha256(canonicalize_jcs_bytes(strict_schema)).hexdigest()
    return strict_schema, schema_sha


WIRE_TRIAGE_SCHEMA, WIRE_SCHEMA_SHA256 = compile_openai_strict_schema()
_WIRE_VALIDATOR_CACHE: object | None = None


def _get_wire_validator() -> object:
    global _WIRE_VALIDATOR_CACHE
    if _WIRE_VALIDATOR_CACHE is None:
        from jsonschema import Draft202012Validator

        _WIRE_VALIDATOR_CACHE = Draft202012Validator(WIRE_TRIAGE_SCHEMA)
    return _WIRE_VALIDATOR_CACHE


def _quarantined_llm_proposal(
    digest: ArtifactTriageDigestInput,
    *,
    reason_code: str,
    adapter_name: str,
    model_deployment_name: str | None = None,
    w3c_trace_id: str | None = None,
) -> SourceTriageProposal:
    total_units = max(1, int(digest.total_units))
    rationale = f"Quarantined by Stage W5 fail-safe ({reason_code}); manual Steward review required."
    fallback = ProposedArtifactSlice(
        target_family_code="UNCLASSIFIED_QUARANTINE",
        variant_partition_key="ROOT",
        slice_role=SliceAuthorityRole.C1_SUMMARY_COMPANION,
        slice_topology=SliceTopology.FULL_ARTIFACT,
        unit_indices=tuple(range(1, total_units + 1)),
        authority_vector=default_authority_vector_for_role(SliceAuthorityRole.C1_SUMMARY_COMPANION),
        density_score=GenerativeSlotDensityScore(False, 0, 0, 0, 0),
        rationale_summary=rationale,
    )
    return SourceTriageProposal(
        artifact_id=digest.artifact_id,
        original_filename=digest.original_filename,
        total_units=total_units,
        evidence_band=EvidenceBand.AMBIGUOUS_OR_CONFLICT,
        triage_confidence_bps=0,
        outcome_status=TriageOutcomeStatus.QUARANTINED_LLM_SCHEMA_OR_REFUSAL,
        proposed_slices=(fallback,),
        adapter_name=adapter_name,
        wire_schema_sha256=WIRE_SCHEMA_SHA256,
        clamp_reasons=(reason_code,),
        invariant_violations=(reason_code,),
        basis_family_epochs=dict(digest.basis_family_epochs),
        min_optical_conf_bps=digest.min_optical_conf_bps,
        triage_tier="TIER_B",
        model_deployment_name=model_deployment_name,
        triage_rationale_summary=rationale,
        w3c_trace_id=w3c_trace_id,
    )


def _build_tier_a_hint_delta(
    tier_a_hint: SourceTriageProposal | None,
    tier_b_band: str,
    tier_b_slices: list[ProposedArtifactSlice],
) -> TierAHintDelta | None:
    if tier_a_hint is None:
        return None
    tier_a_fams = tuple(sorted({sl.target_family_code.upper() for sl in tier_a_hint.proposed_slices}))
    tier_a_roles = tuple(sorted({sl.slice_role.value for sl in tier_a_hint.proposed_slices}))
    tier_b_fams = tuple(sorted({sl.target_family_code.upper() for sl in tier_b_slices}))
    tier_b_roles = tuple(sorted({sl.slice_role.value for sl in tier_b_slices}))
    diffs: list[str] = []
    if tier_a_hint.evidence_band.value != tier_b_band:
        diffs.append(f"band {tier_a_hint.evidence_band.value} -> {tier_b_band}")
    if tier_a_fams != tier_b_fams:
        diffs.append(f"families {','.join(tier_a_fams) or 'NONE'} -> {','.join(tier_b_fams) or 'NONE'}")
    if tier_a_roles != tier_b_roles:
        diffs.append(f"roles {','.join(tier_a_roles) or 'NONE'} -> {','.join(tier_b_roles) or 'NONE'}")
    summary = (
        f"Tier A ({tier_a_hint.triage_confidence_bps} bps): " + "; ".join(diffs)
        if diffs
        else f"Tier B agreed with Tier A ({tier_a_hint.triage_confidence_bps} bps, {tier_a_hint.evidence_band.value})."
    )
    return TierAHintDelta(
        tier_a_evidence_band=tier_a_hint.evidence_band.value,
        tier_a_confidence_bps=tier_a_hint.triage_confidence_bps,
        tier_a_family_codes=tier_a_fams,
        tier_a_slice_roles=tier_a_roles,
        tier_a_is_multi_family_split=tier_a_hint.is_multi_family_compendium_split,
        tier_a_has_typo_correction=tier_a_hint.has_lexical_typo_correction,
        delta_summary=summary[:320],
    )


_AZURE_COGNITIVE_SCOPE = "https://cognitiveservices.azure.com/.default"
_DEFAULT_MAX_PROMPT_PAGES = 40


class StrictJsonSchemaHttpLlmTriageAdapter(SupplyCorpusTriagePort):
    """Zero-`openai`-SDK Azure OpenAI `strict: true` HTTP triage engine with `k <= 2` bounded repair (`Q-S1P-10`).

    Supports Azure Managed Identity (`DefaultAzureCredential`, `0` static API keys in cloud) or injectable
    `bearer_token_provider` for deterministic offline testing, and passes the complete deduplicated per-tenant
    active family inventory (`0` arbitrary `[:60]` blindness!).
    """

    def __init__(
        self,
        *,
        endpoint_url: str,
        deployment_name: str,
        api_version: str = "2024-10-21",
        api_key: str | None = None,
        bearer_token: str | None = None,
        use_managed_identity: bool = False,
        managed_identity_client_id: str | None = None,
        bearer_token_provider: Callable[[], Awaitable[str]] | None = None,
        max_prompt_pages: int = _DEFAULT_MAX_PROMPT_PAGES,
        max_repair_attempts: int = 2,
        timeout_seconds: float = 45.0,
        http_transport: object | None = None,
    ) -> None:
        self._endpoint_url = endpoint_url.rstrip("/")
        self._deployment_name = deployment_name
        self._api_version = api_version
        self._api_key = api_key
        self._bearer_token = bearer_token
        self._use_managed_identity = use_managed_identity
        self._managed_identity_client_id = managed_identity_client_id
        self._bearer_token_provider = bearer_token_provider
        self._max_prompt_pages = max(4, int(max_prompt_pages))
        self._max_repair_attempts = max(0, min(2, int(max_repair_attempts)))
        self._timeout_seconds = timeout_seconds
        self._http_transport = http_transport
        self._credential: object | None = None

    async def close(self) -> None:
        if self._credential is not None:
            close_fn = getattr(self._credential, "close", None)
            if callable(close_fn):
                await close_fn()  # type: ignore[misc]
            self._credential = None

    @property
    def adapter_name(self) -> str:
        return "llm_strict_http"

    @property
    def uses_managed_identity(self) -> bool:
        return self._use_managed_identity

    def _build_request_url(self) -> str:
        return (
            f"{self._endpoint_url}/openai/deployments/{self._deployment_name}"
            f"/chat/completions?api-version={self._api_version}"
        )

    async def _resolve_auth_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._bearer_token_provider is not None:
            tok = await self._bearer_token_provider()
            headers["Authorization"] = f"Bearer {tok}"
            return headers
        if self._bearer_token:
            headers["Authorization"] = f"Bearer {self._bearer_token}"
            return headers
        if self._use_managed_identity:
            if self._credential is None:
                from azure.identity.aio import DefaultAzureCredential

                self._credential = DefaultAzureCredential(
                    managed_identity_client_id=self._managed_identity_client_id or None
                )
            access = await self._credential.get_token(_AZURE_COGNITIVE_SCOPE)  # type: ignore[attr-defined]
            headers["Authorization"] = f"Bearer {access.token}"
            return headers
        if self._api_key:
            headers["api-key"] = self._api_key
        return headers

    def _select_prompt_pages(
        self, digest: ArtifactTriageDigestInput
    ) -> tuple[tuple[PageTriageDigestSnippet, ...], bool]:
        """Structural-zone sampling (`Q-SS-47`): keeps page 1 cover, ordering/spec-table zones, & tail."""
        pages = digest.pages
        if len(pages) <= self._max_prompt_pages:
            return pages, False
        selected_indices: set[int] = set()
        if pages:
            selected_indices.add(0)
            selected_indices.add(len(pages) - 1)
            if len(pages) >= 2:
                selected_indices.add(len(pages) - 2)
        for idx, p in enumerate(pages):
            if p.ordering_box_count > 0 or p.spec_table_count > 0:
                selected_indices.add(idx)
        for idx in range(len(pages)):
            if len(selected_indices) >= self._max_prompt_pages:
                break
            selected_indices.add(idx)
        ordered = sorted(selected_indices)[: self._max_prompt_pages]
        return tuple(pages[i] for i in ordered), True

    def _build_user_digest_prompt(
        self,
        digest: ArtifactTriageDigestInput,
        *,
        precomputed_tier_a_hint: SourceTriageProposal | None = None,
    ) -> str:
        chosen_pages, pages_truncated = self._select_prompt_pages(digest)
        page_summaries = [
            {
                "unit_index": p.unit_index,
                "optical_conf_bps": p.optical_conf_bps,
                "ordering_box_count": p.ordering_box_count,
                "spec_table_count": p.spec_table_count,
                "headings": list(p.heading_lines[:6]),
                "excerpt": (p.full_text_excerpt or "")[:400],
                "anchors": [
                    {
                        "lexorank": a.block_lexorank,
                        "kind": a.anchor_kind,
                        "preview": (a.markdown_preview or "")[:180],
                    }
                    for a in p.anchors[:6]
                ],
            }
            for p in chosen_pages
        ]
        # Complete deduplicated per-tenant active inventory (0 arbitrary [:60] blindness!)
        seen_inventory: set[tuple[str, str, str, str]] = set()
        existing: list[dict[str, str]] = []
        for e in sorted(
            digest.existing_active_slices,
            key=lambda x: (x.target_family_code, x.variant_partition_key, x.slice_role.value, x.artifact_id),
        ):
            inv_k = (e.artifact_id, e.target_family_code, e.variant_partition_key, e.slice_role.value)
            if inv_k in seen_inventory:
                continue
            seen_inventory.add(inv_k)
            existing.append(
                {
                    "artifact_id": e.artifact_id,
                    "filename": e.original_filename,
                    "family": e.target_family_code,
                    "partition": e.variant_partition_key,
                    "role": e.slice_role.value,
                }
            )
        return json.dumps(
            {
                "artifact_id": digest.artifact_id,
                "original_filename": digest.original_filename,
                "total_units": digest.total_units,
                "pages_truncated": pages_truncated,
                "sampled_page_indices": [p.unit_index for p in chosen_pages],
                "pages": page_summaries,
                "existing_active_slices": existing,
                "structural_tier_a_advisory_hints": self._compute_tier_a_advisory_hints(
                    digest, precomputed_hint=precomputed_tier_a_hint
                ),
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _compute_tier_a_advisory_hints(
        digest: ArtifactTriageDigestInput,
        *,
        precomputed_hint: SourceTriageProposal | None = None,
    ) -> dict[str, object]:
        """`μ M6-FS4 #2` (`Law C-05`): Produces `₹0` `Tier A` structural hints without duplicate Tier-A execution."""
        try:
            hint = (
                precomputed_hint
                if precomputed_hint is not None
                else StructuralDigestAndAnchorCorpusTriageAdapter().propose_triage_sync(digest)
            )
            return {
                "tier_a_confidence_bps": hint.triage_confidence_bps,
                "tier_a_evidence_band": hint.evidence_band.value,
                "tier_a_is_multi_family_split": hint.is_multi_family_compendium_split,
                "tier_a_has_typo_correction": hint.has_lexical_typo_correction,
                "tier_a_candidate_slices": [
                    {
                        "target_family_code": sl.target_family_code,
                        "variant_partition_key": sl.variant_partition_key,
                        "slice_role": sl.slice_role.value,
                        "unit_indices": list(sl.unit_indices),
                    }
                    for sl in hint.proposed_slices
                ],
            }
        except Exception:
            return {"tier_a_available": False}

    async def propose_triage(
        self,
        digest: ArtifactTriageDigestInput,
        *,
        precomputed_tier_a_hint: SourceTriageProposal | None = None,
    ) -> SourceTriageProposal:
        traceparent, trace_id, _ = parse_or_mint_w3c_trace_ids(None)
        eff_tier_a = precomputed_tier_a_hint
        if eff_tier_a is None:
            try:
                eff_tier_a = StructuralDigestAndAnchorCorpusTriageAdapter().propose_triage_sync(digest)
            except Exception:
                eff_tier_a = None
        system_prompt = (
            "You are Stage W5 CorpusTriageAgent. Classify the source brochure into virtual page-set slices "
            "(1-indexed strictly increasing unit_indices within 1..total_units) using the closed JSON schema. "
            "Set CO_PRINTED_SHARED_PAGES selector hints >= 8 chars. Never invent confidence numbers."
        )
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": self._build_user_digest_prompt(
                    digest, precomputed_tier_a_hint=eff_tier_a
                ),
            },
        ]

        import httpx

        client_kwargs: dict[str, object] = {"timeout": self._timeout_seconds}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        wire_validator = _get_wire_validator()
        try:
            auth_headers = await self._resolve_auth_headers()
            auth_headers = {**auth_headers, "traceparent": traceparent}
        except Exception as auth_exc:
            return _quarantined_llm_proposal(
                digest,
                reason_code=f"LLM_AUTH_TOKEN_ERROR:{type(auth_exc).__name__}",
                adapter_name=self.adapter_name,
                model_deployment_name=self._deployment_name,
                w3c_trace_id=trace_id,
            )

        async with httpx.AsyncClient(**client_kwargs) as client:
            last_error_reason = "LLM_SCHEMA_VALIDATION_EXHAUSTED"
            for attempt in range(self._max_repair_attempts + 1):
                body = {
                    "messages": messages,
                    "temperature": 0,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "source_triage_proposal_v1",
                            "strict": True,
                            "schema": WIRE_TRIAGE_SCHEMA,
                        },
                    },
                }
                try:
                    resp = await client.post(
                        self._build_request_url(),
                        headers=auth_headers,
                        json=body,
                    )
                except httpx.HTTPError as exc:
                    return _quarantined_llm_proposal(
                        digest,
                        reason_code=f"LLM_HTTP_TRANSPORT_ERROR:{type(exc).__name__}",
                        adapter_name=self.adapter_name,
                        model_deployment_name=self._deployment_name,
                        w3c_trace_id=trace_id,
                    )

                if resp.status_code >= 400:
                    return _quarantined_llm_proposal(
                        digest,
                        reason_code=f"LLM_HTTP_STATUS_{resp.status_code}",
                        adapter_name=self.adapter_name,
                        model_deployment_name=self._deployment_name,
                        w3c_trace_id=trace_id,
                    )

                try:
                    envelope = resp.json()
                    choice = envelope["choices"][0]
                    finish_reason = str(choice.get("finish_reason") or "")
                    message = choice.get("message") or {}
                except (ValueError, KeyError, IndexError, TypeError):
                    return _quarantined_llm_proposal(
                        digest,
                        reason_code="LLM_MALFORMED_RESPONSE_ENVELOPE",
                        adapter_name=self.adapter_name,
                        model_deployment_name=self._deployment_name,
                        w3c_trace_id=trace_id,
                    )

                # Q-S1P-10 hard quarantine checks before JSON parse
                if finish_reason == "length":
                    return _quarantined_llm_proposal(
                        digest,
                        reason_code="LLM_FINISH_REASON_LENGTH_TRUNCATED",
                        adapter_name=self.adapter_name,
                        model_deployment_name=self._deployment_name,
                        w3c_trace_id=trace_id,
                    )
                refusal_txt = message.get("refusal")
                if refusal_txt:
                    return _quarantined_llm_proposal(
                        digest,
                        reason_code="LLM_POLICY_REFUSAL",
                        adapter_name=self.adapter_name,
                        model_deployment_name=self._deployment_name,
                        w3c_trace_id=trace_id,
                    )

                raw_content = str(message.get("content") or "").strip()
                try:
                    parsed = json.loads(raw_content)
                except ValueError as json_exc:
                    last_error_reason = f"LLM_INVALID_JSON:{json_exc}"
                    if attempt < self._max_repair_attempts:
                        messages.append({"role": "assistant", "content": raw_content})
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Schema repair {attempt + 1}: Output was invalid JSON ({json_exc}). Return valid JSON matching schema.",
                            }
                        )
                        continue
                    return _quarantined_llm_proposal(
                        digest,
                        reason_code="LLM_INVALID_JSON_AFTER_REPAIR",
                        adapter_name=self.adapter_name,
                        model_deployment_name=self._deployment_name,
                        w3c_trace_id=trace_id,
                    )

                schema_errors = sorted(wire_validator.iter_errors(parsed), key=lambda e: list(e.path))
                if schema_errors:
                    first_err = schema_errors[0]
                    err_path = ".".join(str(p) for p in first_err.path) or "<root>"
                    last_error_reason = f"LLM_SCHEMA_ERR:{err_path}:{first_err.message[:120]}"
                    if attempt < self._max_repair_attempts:
                        messages.append({"role": "assistant", "content": raw_content})
                        messages.append(
                            {
                                "role": "user",
                                "content": (
                                    f"Schema repair {attempt + 1}: JSON failed Draft-2020-12 validation at "
                                    f"'{err_path}': {first_err.message}. Fix and return strict JSON only."
                                ),
                            }
                        )
                        continue
                    return _quarantined_llm_proposal(
                        digest,
                        reason_code="LLM_SCHEMA_FAILED_AFTER_K2_REPAIR",
                        adapter_name=self.adapter_name,
                        model_deployment_name=self._deployment_name,
                        w3c_trace_id=trace_id,
                    )

                return self._hydrate_and_validate_proposal(
                    digest,
                    parsed,
                    precomputed_tier_a_hint=eff_tier_a,
                    model_deployment_name=str(envelope.get("model") or self._deployment_name),
                    w3c_trace_id=trace_id,
                )

        return _quarantined_llm_proposal(
            digest,
            reason_code=last_error_reason,
            adapter_name=self.adapter_name,
            model_deployment_name=self._deployment_name,
            w3c_trace_id=trace_id,
        )

    def _hydrate_and_validate_proposal(
        self,
        digest: ArtifactTriageDigestInput,
        parsed: dict[str, object],
        *,
        precomputed_tier_a_hint: SourceTriageProposal | None = None,
        model_deployment_name: str | None = None,
        w3c_trace_id: str | None = None,
    ) -> SourceTriageProposal:
        slices: list[ProposedArtifactSlice] = []
        raw_slices = parsed.get("proposed_slices")
        for raw_sl in (raw_slices if isinstance(raw_slices, list) else []):
            if not isinstance(raw_sl, dict):
                continue
            raw_u = raw_sl.get("unit_indices")
            u_tuple = tuple(int(u) for u in (raw_u if isinstance(raw_u, list) else []))
            density = extract_generative_slot_density_from_pages(digest.pages, unit_indices=u_tuple)
            raw_tags = raw_sl.get("market_scope_tags")
            tags = tuple(
                MarketScopeTag(str(t))
                for t in (raw_tags if isinstance(raw_tags, list) else ["GLOBAL_ALL"])
            )
            raw_auth = raw_sl.get("authority_vector")
            auth_map = raw_auth if isinstance(raw_auth, dict) else {}
            raw_ranks = raw_sl.get("cited_block_lexoranks")
            slices.append(
                ProposedArtifactSlice(
                    target_family_code=str(raw_sl["target_family_code"]).strip().upper(),
                    variant_partition_key=str(raw_sl["variant_partition_key"]).strip() or "ROOT",
                    slice_role=SliceAuthorityRole(str(raw_sl["slice_role"])),
                    slice_topology=SliceTopology(str(raw_sl["slice_topology"])),
                    unit_indices=u_tuple,
                    family_selector_hint=str(raw_sl["family_selector_hint"])
                    if raw_sl.get("family_selector_hint") is not None
                    else None,
                    market_scope_tags=tags,
                    authority_vector=SixDomainAuthorityVector.from_dict(auth_map),
                    density_score=density,
                    cited_block_lexoranks=tuple(
                        str(r) for r in (raw_ranks if isinstance(raw_ranks, list) else [])
                    ),
                    supersedes_artifact_id=str(raw_sl["supersedes_artifact_id"])
                    if raw_sl.get("supersedes_artifact_id") is not None
                    else None,
                    rationale_summary=str(raw_sl.get("rationale_summary", "")),
                    suggested_variant_partition_key=str(raw_sl["suggested_variant_partition_key"])
                    if raw_sl.get("suggested_variant_partition_key") is not None
                    else None,
                )
            )
        p1 = next((p for p in digest.pages if p.unit_index == 1), None)
        p1_cands: list[CoverAnchorCandidate] = []
        if p1 is not None:
            for idx_a, anc in enumerate(p1.anchors):
                p1_cands.append(
                    CoverAnchorCandidate(
                        anchor_id=anc.block_lexorank or f"p1-a{idx_a}",
                        page_number=1,
                        block_lexorank=anc.block_lexorank or f"{idx_a:04d}",
                        bbox_bps=NormalizedBBoxBps(1000, 1500 + idx_a * 400, 8500, 1850 + idx_a * 400),
                        raw_line_text=anc.markdown_preview,
                    )
                )
            for idx_h, h_line in enumerate(p1.heading_lines):
                p1_cands.append(
                    CoverAnchorCandidate(
                        anchor_id=f"p1-h{idx_h}",
                        page_number=1,
                        block_lexorank=f"000{idx_h}",
                        bbox_bps=NormalizedBBoxBps(1000, 1600 + idx_h * 350, 8500, 1900 + idx_h * 350),
                        raw_line_text=h_line,
                    )
                )
        cover_res = resolve_cover_title(
            page1_candidates=tuple(p1_cands),
            policy=TenantCoverNoisePolicy(brand_watermark_stop_phrases=()),
            corpus_freq=CorpusCoverFrequencySnapshot(total_distinct_family_artifacts=0, line_stats=()),
        )
        raw_rat = str(parsed.get("triage_rationale_summary") or "").strip()
        if not raw_rat and slices:
            raw_rat = " | ".join(sl.rationale_summary for sl in slices[:2] if sl.rationale_summary).strip()
        return compute_and_enforce_triage_invariants(
            artifact_id=digest.artifact_id,
            original_filename=digest.original_filename,
            total_units=digest.total_units,
            evidence_band=EvidenceBand(str(parsed["evidence_band"])),
            proposed_slices=slices,
            has_lexical_typo_correction=bool(parsed["has_lexical_typo_correction"]),
            is_multi_family_compendium_split=bool(parsed["is_multi_family_compendium_split"]),
            has_authority_conflict_with_existing=bool(parsed["has_authority_conflict_with_existing"]),
            valid_block_lexoranks=digest.valid_block_lexoranks,
            valid_existing_artifact_ids=digest.existing_artifact_ids,
            min_optical_conf_bps=digest.min_optical_conf_bps,
            basis_family_epochs=digest.basis_family_epochs,
            adapter_name=self.adapter_name,
            wire_schema_sha256=WIRE_SCHEMA_SHA256,
            page1_heading=cover_res.proposed_display_title,
            cover_title_clamped_to_amber=cover_res.clamped_to_amber,
            triage_tier="TIER_B",
            model_deployment_name=model_deployment_name or self._deployment_name,
            triage_rationale_summary=raw_rat[:600],
            tier_a_hint_delta=_build_tier_a_hint_delta(
                precomputed_tier_a_hint,
                str(parsed["evidence_band"]),
                slices,
            ),
            w3c_trace_id=w3c_trace_id,
        )


class CascadedStructuralToLlmCorpusTriageAdapter(SupplyCorpusTriagePort):
    """`μ M6-FS4 #2` (`Law C-05` Cascade): `Tier A` (`₹0` Structural) -> `Tier B` (`StrictJsonSchemaHttpLlmTriageAdapter`).

    Short-circuits clear `>= 9500 bps` single-family brochures at `₹0` (`0` LLM calls), while escalating
    `< 9500 bps` ambiguous / multi-family / unseen-tenant PDFs to `Tier B` with `Tier A` hints attached.
    """

    def __init__(
        self,
        *,
        tier_b_llm_adapter: StrictJsonSchemaHttpLlmTriageAdapter,
        tier_a_structural_adapter: StructuralDigestAndAnchorCorpusTriageAdapter | None = None,
        green_short_circuit_bps: int = 9500,
    ) -> None:
        self._tier_a = tier_a_structural_adapter or StructuralDigestAndAnchorCorpusTriageAdapter()
        self._tier_b = tier_b_llm_adapter
        self._green_floor_bps = max(9000, min(10_000, int(green_short_circuit_bps)))
        self._tier_a_short_circuit_count: int = 0
        self._tier_b_escalation_count: int = 0

    @property
    def adapter_name(self) -> str:
        return "cascaded_c05_structural_then_llm"

    @property
    def tier_a_short_circuit_count(self) -> int:
        return self._tier_a_short_circuit_count

    @property
    def tier_b_escalation_count(self) -> int:
        return self._tier_b_escalation_count

    async def propose_triage(
        self,
        digest: ArtifactTriageDigestInput,
    ) -> SourceTriageProposal:
        tier_a_prop = await self._tier_a.propose_triage(digest)
        if (
            tier_a_prop.outcome_status == TriageOutcomeStatus.PROPOSED_CLEAN
            and tier_a_prop.triage_confidence_bps >= self._green_floor_bps
            and not tier_a_prop.is_multi_family_compendium_split
            and not tier_a_prop.has_authority_conflict_with_existing
            and not tier_a_prop.has_lexical_typo_correction
        ):
            self._tier_a_short_circuit_count += 1
            return tier_a_prop
        self._tier_b_escalation_count += 1
        return await self._tier_b.propose_triage(digest, precomputed_tier_a_hint=tier_a_prop)


def build_runtime_corpus_triage_adapter(
    *,
    app_env: str | None = None,
    env_map: dict[str, str] | None = None,
) -> SupplyCorpusTriagePort:
    """Factory wiring complementary `Fork F6 = Option A` adapters over Foundry endpoints (`SLM-99`).

    Reads `AZURE_FOUNDRY_SUPPLY_ENDPOINT` (falling back to `AZURE_FOUNDRY_TRIAGE_ENDPOINT`), defaults deployment
    to `"dep-supply-batch-gpt41-mini-southindia"`, enforces `0` legacy Azure OpenAI env bypasses, and fails closed
    when cloud mode or LLM triage mode lacks an endpoint (`0` silent fallback to `StructuralTriageAdapter`).
    """
    lookup = env_map if env_map is not None else os.environ
    is_cloud = evaluate_is_cloud_environment(lookup, app_env_override=app_env)
    chosen = lookup.get("SUPPLY_TRIAGE_ADAPTER", "cascaded_c05" if is_cloud else "structural_local").strip().lower()
    if is_cloud or chosen in ("llm_strict_http", "cascaded_c05"):
        endpoint = (
            lookup.get("AZURE_FOUNDRY_SUPPLY_ENDPOINT", "").strip()
            or lookup.get("AZURE_FOUNDRY_TRIAGE_ENDPOINT", "").strip()
        )
        if not endpoint:
            raise RuntimeError(
                "MISSING_AZURE_FOUNDRY_SUPPLY_ENDPOINT: Refusing silent fallback to StructuralTriageAdapter."
            )
        deployment = (
            lookup.get("AZURE_FOUNDRY_SUPPLY_TRIAGE_DEPLOYMENT", "dep-supply-batch-gpt41-mini-southindia").strip()
            or "dep-supply-batch-gpt41-mini-southindia"
        )
        api_key = lookup.get("AZURE_FOUNDRY_TRIAGE_API_KEY", "").strip() or None
        if is_cloud and api_key:
            raise RuntimeError(
                "FATAL_SECURITY_FUSE: Static AZURE_FOUNDRY_TRIAGE_API_KEY is forbidden in cloud runtime; use Managed Identity."
            )
        mi_client_id = lookup.get("AZURE_CLIENT_ID", "").strip() or None
        api_version = lookup.get("AZURE_FOUNDRY_SUPPLY_API_VERSION", "2024-10-21").strip() or "2024-10-21"
        tier_b = StrictJsonSchemaHttpLlmTriageAdapter(
            endpoint_url=endpoint,
            deployment_name=deployment,
            api_version=api_version,
            api_key=api_key,
            use_managed_identity=is_cloud or (api_key is None),
            managed_identity_client_id=mi_client_id,
        )
        if chosen == "llm_strict_http":
            return tier_b
        return CascadedStructuralToLlmCorpusTriageAdapter(tier_b_llm_adapter=tier_b)
    return StructuralDigestAndAnchorCorpusTriageAdapter()
