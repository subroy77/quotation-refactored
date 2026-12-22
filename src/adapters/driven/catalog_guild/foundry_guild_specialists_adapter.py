"""Azure AI Foundry Driven Adapters for Live Neuro-Symbolic Guild Specialists S1..S4 (`Q-SS-14..21`, `SLM-116`).

Coordinates (`RULE-03`):
- [Row 2: System of Intelligence + Row 5: System of Compliance x Col 1/5: `httpx` + `jsonschema` Adapter over Azure AI Foundry (`southindia`, `25%` Supply Batch Pool)]
- Is It a Sidecar?: NO (`0` external OpenAI SDK, `0` synthetic stubs, `0` legacy Azure OpenAI env bypasses, `0` shared memory between Agents 2A/3/4 and Clean-Room Agent 5 Critic).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
import base64
from decimal import Decimal
import hashlib
import json
import os
from uuid import UUID

import httpx

from src.core.contexts.catalog_stewardship.guild_extraction.guild_orchestration import (
    CandidateSafetyClaimWithCoordinate,
    MAX_AGENT4_CEGAR_TURNS,
)
from src.core.contexts.catalog_stewardship.guild_extraction.safety_consensus_critic import (
    BlindCropCriticReading,
    BlindEscapeClauseAuditReading,
    CounterfactualSafetyProbe,
)
from src.core.contexts.catalog_stewardship.guild_extraction.vision_perception import (
    EscalatedVisionRegionTask,
    MAX_LOUPE_SUBCROP_TURNS,
    VisualCadAndWiringObservationIR,
    VisualCadDimensionOrLoopEdge,
    VisualOrderingAndTableTopologyIR,
    VisualSlotBoxEdge,
    VisualTableCellGroup,
)
from src.core.contexts.catalog_stewardship.ontology_and_morphology.cross_pdf_grafting import (
    CrossSliceAttachmentPolicy,
    CrossSliceJoinEdge,
    CrossSliceLinkMode,
    CrossSliceLinkStatus,
    GraftPhysicsBoundaryKind,
)
from src.core.contexts.catalog_stewardship.safety_engineering.brochure_constraint_drg import (
    CompanionCardinalityLawSpec,
    DecimalIntervalBucket,
    DecimalThresholdBucketSpec,
    FamilyBrochureConstraintBundle,
    LinearDimensionalGuardSpec,
    verify_family_drg_checks_c4_and_c8,
)
from src.core.contexts.catalog_stewardship.safety_engineering.cad_fabrication_formulas import (
    AffineSpanDerivationSpec,
    CoupledThermowellStackupSpec,
    DiscreteModulePadTilerSpec,
    GlassPadModuleEntry,
    LongitudinalTopologyKind,
    MultiSectionSplitSpec,
    verify_cad_fabrication_ast_c3_c8,
)
from src.core.contexts.catalog_stewardship.safety_engineering.open_world_escape_drg import (
    EscapeEscalationTier,
    EscapeRuleMetadata,
)
from src.core.contexts.platform_operations.model_routing_policy import (
    ModelSlotBindingSpec,
    PayloadSensitivityClass,
    PlaneQuotaPool,
    SupplyModelSlot,
    select_agent4_compiler_slot,
    verify_orthogonal_extractor_and_critic_bindings,
)
from src.core.ports.driven.guild_specialist_ports import (
    CatalogModelSlotRouterPort,
    CatalogSafetyCriticPort,
    CatalogVisionSpecialistPort,
    GrammarSynthesizerAgentPort,
    SymbolicConstraintCompilerPort,
    UnifiedSliceCompilationOutput,
)
from src.core.shared_kernel.primitives import (
    JsonObject,
    SlotEpistemicModality,
    TrafficLightAttention,
)
from src.core.shared_kernel.supply.supply_guild_contracts import SynthesizedSliceGrammarBundle
from src.core.shared_kernel.supply.supply_variability_contracts import (
    CoPrintDiscriminatorAxis,
    CoPrintedFamilyDiscriminator,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes
from src.core.systems.decision_table_engine import (
    DecisionHitPolicy,
    DeclarativeDecisionRule,
    DeclarativeDecisionTableAST,
)

_DEFAULT_FOUNDRY_API_VERSION: str = "2024-10-21"
_COGNITIVE_SERVICES_SCOPE: str = "https://cognitiveservices.azure.com/.default"


def _enforce_strict_json_schema(node: dict[str, object]) -> dict[str, object]:
    out = dict(node)
    if out.get("type") == "object" or "properties" in out:
        props_raw = out.get("properties")
        props = dict(props_raw) if isinstance(props_raw, dict) else {}
        out["properties"] = {
            str(k): _enforce_strict_json_schema(v)
            for k, v in props.items()
            if isinstance(v, dict)
        }
        out["required"] = list(out["properties"].keys())
        out["additionalProperties"] = False
    if "items" in out and isinstance(out["items"], dict):
        out["items"] = _enforce_strict_json_schema(out["items"])
    if "$defs" in out and isinstance(out["$defs"], dict):
        out["$defs"] = {
            str(k): _enforce_strict_json_schema(v)
            for k, v in out["$defs"].items()
            if isinstance(v, dict)
        }
    return out


_AGENT_2A_SCHEMA: dict[str, object] = _enforce_strict_json_schema(
    {
        "type": "object",
        "properties": {
            "printed_root_prefixes": {"type": "array", "items": {"type": "string"}},
            "slot_box_edges": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "branch_prefix": {"type": "string"},
                        "slot_position": {"type": "integer"},
                        "box_header_label": {"type": "string"},
                        "is_fixed_char_width": {"type": "boolean"},
                        "delimiter_literal": {"type": "string"},
                        "option_tokens": {"type": "array", "items": {"type": "string"}},
                        "footnote_clauses": {"type": "array", "items": {"type": "string"}},
                        "observed_family_headers": {"type": "array", "items": {"type": "string"}},
                        "cited_som_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "merged_table_cells": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "table_title": {"type": "string"},
                        "column_header_path": {"type": "array", "items": {"type": "string"}},
                        "row_key_tokens": {"type": "array", "items": {"type": "string"}},
                        "cell_literal": {"type": "string"},
                        "footnote_clauses": {"type": "array", "items": {"type": "string"}},
                        "observed_family_headers": {"type": "array", "items": {"type": "string"}},
                        "cited_som_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "has_illegible_glyph_ambiguity": {"type": "boolean"},
            "ambiguity_notes": {"type": "array", "items": {"type": "string"}},
        },
    }
)

_AGENT_2B_SCHEMA: dict[str, object] = _enforce_strict_json_schema(
    {
        "type": "object",
        "properties": {
            "observations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "observation_kind": {"type": "string"},
                        "lhs_symbol": {"type": "string"},
                        "relation_operator": {"type": "string"},
                        "rhs_expression_tokens": {"type": "array", "items": {"type": "string"}},
                        "unit_literal": {"type": ["string", "null"]},
                        "mounting_or_zone_note": {"type": ["string", "null"]},
                        "observed_family_headers": {"type": "array", "items": {"type": "string"}},
                        "cited_som_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "has_illegible_glyph_ambiguity": {"type": "boolean"},
            "ambiguity_notes": {"type": "array", "items": {"type": "string"}},
        },
    }
)

_AGENT_3_SCHEMA: dict[str, object] = _enforce_strict_json_schema(
    {
        "type": "object",
        "properties": {
            "target_family_code": {"type": "string"},
            "variant_partition_key": {"type": "string"},
            "morphology_archetype_code": {"type": "string"},
            "grammar_ast": {
                "type": "object",
                "properties": {
                    "root_prefixes": {"type": "array", "items": {"type": "string"}},
                    "slot_sequence": {"type": "array", "items": {"type": "string"}},
                    "delimiters": {"type": "array", "items": {"type": "string"}},
                    "notes": {"type": "array", "items": {"type": "string"}},
                },
            },
            "slot_domains": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "slot_name": {"type": "string"},
                        "tokens": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "dependency_edges": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "source_slot": {"type": "string"},
                        "source_token": {"type": "string"},
                        "target_slot": {"type": "string"},
                        "relation": {"type": "string"},
                    },
                },
            },
            "co_print_discriminator": {
                "type": ["object", "null"],
                "properties": {
                    "discriminator_anchor_id": {"type": "string"},
                    "page_number": {"type": "integer"},
                    "axis": {"type": "string"},
                    "include_tokens": {"type": "array", "items": {"type": "string"}},
                    "exclude_tokens": {"type": "array", "items": {"type": "string"}},
                },
            },
            "source_anchor_ids": {"type": "array", "items": {"type": "string"}},
            "cross_slice_joins": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "edge_id": {"type": "string"},
                        "host_family_code": {"type": "string"},
                        "target_family_code": {"type": "string"},
                        "link_mode": {"type": "string"},
                        "attachment_policy": {"type": "string"},
                        "physics_boundary_kind": {"type": "string"},
                        "mount_slot_lexorank": {"type": ["string", "null"]},
                        "composite_delimiter": {"type": "string"},
                        "min_instances": {"type": "integer"},
                        "max_instances": {"type": "integer"},
                        "compatibility_drg_model_code": {"type": ["string", "null"]},
                        "host_variant_partition_key": {"type": "string"},
                        "target_variant_partition_key": {"type": "string"},
                    },
                },
            },
        },
    }
)

_DRG_TABLE_SCHEMA: dict[str, object] = {
    "type": ["object", "null"],
    "properties": {
        "table_id": {"type": "string"},
        "hit_policy": {"type": "string"},
        "input_axes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "axis_name": {"type": "string"},
                    "allowed_tokens": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "rules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "rule_id": {"type": "string"},
                    "condition_vector": {"type": "array", "items": {"type": "string"}},
                    "output_modality": {"type": "string"},
                    "output_attention": {"type": "string"},
                    "action_code": {"type": "string"},
                    "rationale": {"type": "string"},
                    "rule_lexorank": {"type": "string"},
                    "extra_outputs": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "key": {"type": "string"},
                                "value": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
    },
}

_AGENT_4_SCHEMA: dict[str, object] = _enforce_strict_json_schema(
    {
        "type": "object",
        "properties": {
            "slot_domains": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "slot_name": {"type": "string"},
                        "tokens": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "fact_bucketers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "fact_column_key": {"type": "string"},
                        "source_var_key": {"type": "string"},
                        "unit_symbol": {"type": "string"},
                        "missing_token": {"type": "string"},
                        "anchor_id": {"type": "string"},
                        "buckets": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "min_inclusive": {"type": ["string", "null"]},
                                    "max_inclusive": {"type": ["string", "null"]},
                                    "min_strict": {"type": "boolean"},
                                    "max_strict": {"type": "boolean"},
                                    "bucket_token": {"type": "string"},
                                },
                            },
                        },
                    },
                },
            },
            "linear_guards": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "guard_code": {"type": "string"},
                        "unit_symbol": {"type": "string"},
                        "terms": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "var_key": {"type": "string"},
                                    "coefficient": {"type": "string"},
                                },
                            },
                        },
                        "constant_offset": {"type": "string"},
                        "violation_message": {"type": "string"},
                        "blame_slot_ids": {"type": "array", "items": {"type": "string"}},
                        "anchor_id": {"type": "string"},
                    },
                },
            },
            "companion_laws": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "law_code": {"type": "string"},
                        "companion_family_codes": {"type": "array", "items": {"type": "string"}},
                        "primary_count_var": {"type": "string"},
                        "min_companion_channels_mult": {"type": "integer"},
                        "earth_ref_extra_rods_non_metallic": {"type": "integer"},
                        "anchor_id": {"type": "string"},
                    },
                },
            },
            "veto_drg": _DRG_TABLE_SCHEMA,
            "clamp_drg": _DRG_TABLE_SCHEMA,
            "obligation_drg": _DRG_TABLE_SCHEMA,
            "escape_drg": _DRG_TABLE_SCHEMA,
            "rule_blame_by_code": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "rule_code": {"type": "string"},
                        "slot_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "escape_metadata": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "rule_code": {"type": "string"},
                        "target_slot_id": {"type": "string"},
                        "escalation_tier": {"type": "string"},
                        "eligible_substrate_slot_id": {"type": ["string", "null"]},
                        "eligible_substrate_tokens": {"type": "array", "items": {"type": "string"}},
                        "mandatory_review_reason": {"type": "string"},
                        "factory_checklist_prompts": {"type": "array", "items": {"type": "string"}},
                        "brochure_anchor_id": {"type": "string"},
                    },
                },
            },
            "unparseable_clauses": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "anchor_id": {"type": "string"},
                        "rule_code": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                },
            },
            "affine_span_spec": {
                "type": ["object", "null"],
                "properties": {
                    "topology_kind": {"type": "string"},
                    "deadband_total_mm": {"type": "string"},
                    "top_deadband_mm": {"type": "string"},
                    "bottom_deadband_mm": {"type": "string"},
                    "bottom_clearance_mm": {"type": "string"},
                    "min_active_span_mm": {"type": "string"},
                    "step_quantum_mm": {"type": "string"},
                    "included_base_length_mm": {"type": "string"},
                },
            },
            "tw_stackup_spec": {
                "type": ["object", "null"],
                "properties": {
                    "min_process_immersion_mm": {"type": "string"},
                    "default_tip_thickness_mm": {"type": "string"},
                    "spring_preload_min_mm": {"type": "string"},
                    "spring_preload_max_mm": {"type": "string"},
                    "target_spring_preload_mm": {"type": "string"},
                },
            },
            "split_spec": {
                "type": ["object", "null"],
                "properties": {
                    "max_single_section_mm": {"type": "string"},
                    "split_coupler_kind": {"type": "string"},
                    "keeps_clamp_on_tx_continuous": {"type": "boolean"},
                },
            },
            "pad_tiler_spec": {
                "type": ["object", "null"],
                "properties": {
                    "catalog_group_code": {"type": "string"},
                    "modules": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "size_code": {"type": "string"},
                                "module_lexorank": {"type": "string"},
                                "glass_length_mm": {"type": "string"},
                                "visible_window_mm": {"type": "string"},
                            },
                        },
                    },
                    "max_sections_per_gauge": {"type": "integer"},
                    "inter_pad_web_mm": {"type": "string"},
                    "valve_offset_by_token_mm": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "token": {"type": "string"},
                                "offset_mm": {"type": "string"},
                            },
                        },
                    },
                    "default_valve_offset_mm": {"type": "string"},
                    "max_nipple_extension_each_mm": {"type": "string"},
                    "staggered_overlap_mm": {"type": "string"},
                },
            },
            "safety_claims_with_coords": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "claim_id": {"type": "string"},
                        "safety_domain": {"type": "string"},
                        "target_ast_path": {"type": "string"},
                        "extracted_value_repr": {"type": "string"},
                        "extracted_unit_or_basis": {"type": "string"},
                        "unit_index": {"type": "integer"},
                        "row_header_anchor_id": {"type": ["string", "null"]},
                        "col_header_anchor_id": {"type": ["string", "null"]},
                        "target_cell_anchor_id": {"type": "string"},
                        "linked_footnote_anchor_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "plugin_geometry_specs": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "spec_key": {"type": "string"},
                        "spec_json": {"type": "string"},
                    },
                },
            },
        },
    }
)

_AGENT_5A_SCHEMA: dict[str, object] = _enforce_strict_json_schema(
    {
        "type": "object",
        "properties": {
            "is_aperture_legible": {"type": "boolean"},
            "printed_value_literal": {"type": "string"},
            "printed_unit_literal": {"type": "string"},
            "basis_or_zone_tag": {"type": "string"},
            "discrete_enum_token": {"type": ["string", "null"]},
        },
    }
)

_AGENT_5B_SCHEMA: dict[str, object] = _enforce_strict_json_schema(
    {
        "type": "object",
        "properties": {
            "probes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "footnote_anchor_id": {"type": "string"},
                        "probe_description": {"type": "string"},
                        "slot_assignments": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "slot_name": {"type": "string"},
                                    "token": {"type": "string"},
                                },
                            },
                        },
                        "process_temp_c": {"type": ["string", "null"]},
                        "process_pressure_bar_g": {"type": ["string", "null"]},
                        "process_sg": {"type": ["string", "null"]},
                        "service_regime_tag": {"type": ["string", "null"]},
                        "expected_admissible": {"type": "boolean"},
                    },
                },
            },
        },
    }
)

_AGENT_5C_SCHEMA: dict[str, object] = _enforce_strict_json_schema(
    {
        "type": "object",
        "properties": {
            "printed_clause_text": {"type": "string"},
            "has_printed_open_invitation": {"type": "boolean"},
            "forbids_tier_c3_oem_widening": {"type": "boolean"},
            "requires_metallic_or_high_grade_substrate": {"type": "boolean"},
        },
    }
)


class _FoundryJsonChatInvoker:
    """Shared Azure AI Foundry JSON-Schema chat transport (`0` SDKs, `0` silent stubs)."""

    def __init__(
        self,
        *,
        endpoint_url: str | None = None,
        api_key: str | None = None,
        api_version: str = _DEFAULT_FOUNDRY_API_VERSION,
        bearer_token_provider: Callable[[], Awaitable[str]] | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: int = 60,
    ) -> None:
        raw_ep = endpoint_url
        if raw_ep is None:
            raw_ep = (
                os.environ.get("AZURE_FOUNDRY_SUPPLY_ENDPOINT", "").strip()
                or os.environ.get("AZURE_FOUNDRY_TRIAGE_ENDPOINT", "").strip()
            )
        self._endpoint_url = (raw_ep or "").strip().rstrip("/")
        self._api_key = (api_key if api_key is not None else os.environ.get("AZURE_FOUNDRY_API_KEY", "")).strip()
        self._api_version = api_version.strip() or _DEFAULT_FOUNDRY_API_VERSION
        self._bearer_token_provider = bearer_token_provider
        self._http_transport = http_transport
        self._timeout_seconds = int(timeout_seconds)
        self._aad_credential: object | None = None

    async def close(self) -> None:
        cred = self._aad_credential
        self._aad_credential = None
        if cred is not None:
            close_fn = getattr(cred, "close", None)
            if callable(close_fn):
                res = close_fn()
                if res is not None and hasattr(res, "__await__"):
                    await res

    def _build_url(self, binding: ModelSlotBindingSpec) -> str:
        if not self._endpoint_url:
            raise RuntimeError(
                "FOUNDRY_SPECIALIST_ENDPOINT_UNCONFIGURED: set AZURE_FOUNDRY_SUPPLY_ENDPOINT "
                "or inject endpoint_url."
            )
        base = self._endpoint_url
        if "deployments/" in base and "chat/completions" in base:
            return base
        return f"{base}/openai/deployments/{binding.deployment_name}/chat/completions?api-version={self._api_version}"

    async def _auth_headers(self, w3c_traceparent: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if w3c_traceparent:
            headers["traceparent"] = w3c_traceparent
        if self._bearer_token_provider is not None:
            token = await self._bearer_token_provider()
            headers["Authorization"] = f"Bearer {token.strip()}"
            return headers
        if self._api_key:
            headers["api-key"] = self._api_key
            return headers
        from azure.identity.aio import DefaultAzureCredential

        if self._aad_credential is None:
            self._aad_credential = DefaultAzureCredential()
        get_tok = getattr(self._aad_credential, "get_token")
        tok = await get_tok(_COGNITIVE_SERVICES_SCOPE)
        headers["Authorization"] = f"Bearer {tok.token}"
        return headers

    async def invoke_strict_json(
        self,
        *,
        binding: ModelSlotBindingSpec,
        schema_name: str,
        schema: dict[str, object],
        messages: Sequence[Mapping[str, object]],
        w3c_traceparent: str | None = None,
    ) -> dict[str, object]:
        client_kwargs: dict[str, object] = {"timeout": self._timeout_seconds}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport
        headers = await self._auth_headers(w3c_traceparent)
        url = self._build_url(binding)
        payload: dict[str, object] = {
            "messages": list(messages),
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"FOUNDRY_SPECIALIST_HTTP_{resp.status_code}:{resp.text[:240]}")
        envelope = resp.json()
        choice = envelope["choices"][0]
        if str(choice.get("finish_reason") or "") == "length":
            raise RuntimeError("FOUNDRY_SPECIALIST_FINISH_LENGTH_TRUNCATED")
        message = choice.get("message") or {}
        if message.get("refusal"):
            raise RuntimeError(f"FOUNDRY_SPECIALIST_POLICY_REFUSAL:{str(message.get('refusal'))[:160]}")
        raw = str(message.get("content") or "").strip()
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise RuntimeError("FOUNDRY_SPECIALIST_NON_OBJECT_JSON")
        return parsed


def _req_tenant(tenant_id: UUID | None, default_tenant_id: UUID | None) -> UUID:
    resolved = tenant_id or default_tenant_id
    if resolved is None:
        raise ValueError("TENANT_ID_REQUIRED_FOR_FOUNDRY_SPECIALIST")
    return resolved


def _as_str_tuple(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    return tuple(str(x) for x in raw)


def _as_opt_str(raw: object) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip()
    return s if s else None


def _as_decimal(raw: object, default: str = "0") -> Decimal:
    return Decimal(str(raw if raw is not None else default))


def _as_opt_decimal(raw: object) -> Decimal | None:
    if raw is None:
        return None
    s = str(raw).strip()
    return Decimal(s) if s else None


def _as_opt_uuid(raw: object) -> UUID | None:
    if raw is None:
        return None
    s = str(raw).strip()
    return UUID(s) if s else None


class AzureFoundryVisionSpecialistAdapter(CatalogVisionSpecialistPort):
    """Live Pass-2B Specialist Agents 2A & 2B over `SLOT_2_FRONTIER_VISION_PRIMARY` (`25%` pool)."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        default_tenant_id: UUID | None = None,
        invoker: _FoundryJsonChatInvoker | None = None,
        crop_png_provider: Callable[[EscalatedVisionRegionTask, bool], Awaitable[bytes | None]] | None = None,
    ) -> None:
        self._router = model_router
        self._default_tenant_id = default_tenant_id
        self._invoker = invoker or _FoundryJsonChatInvoker()
        self._crop_png_provider = crop_png_provider

    async def close(self) -> None:
        await self._invoker.close()

    async def _build_user_content(
        self,
        task: EscalatedVisionRegionTask,
        *,
        is_loupe: bool,
    ) -> list[dict[str, object]]:
        summary = {
            "unit_index": task.unit_index,
            "unit_sha256": task.unit_sha256,
            "specialist_role": task.specialist_role.value,
            "trigger_kind": task.trigger_kind.value,
            "padded_crop_bbox_bps": {
                "x0_bps": task.padded_crop_bbox_bps.x0_bps,
                "y0_bps": task.padded_crop_bbox_bps.y0_bps,
                "x1_bps": task.padded_crop_bbox_bps.x1_bps,
                "y1_bps": task.padded_crop_bbox_bps.y1_bps,
            },
            "som_stakes": [s.to_dict() for s in task.som_stakes],
            "coupled_footnotes": [
                {
                    "anchor_id": str(fn.anchor_id),
                    "block_lexorank": fn.block_lexorank,
                    "text_preview": fn.text_preview,
                }
                for fn in task.coupled_footnote_blocks
            ],
            "loupe_2x_pass": is_loupe,
        }
        parts: list[dict[str, object]] = [
            {"type": "text", "text": json.dumps(summary, ensure_ascii=False, sort_keys=True)}
        ]
        if self._crop_png_provider is not None:
            png_bytes = await self._crop_png_provider(task, is_loupe)
            if png_bytes:
                b64 = base64.b64encode(png_bytes).decode("ascii")
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"},
                    }
                )
        return parts

    async def run_agent_2a_ordering_and_table(
        self,
        task: EscalatedVisionRegionTask,
        *,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[VisualOrderingAndTableTopologyIR | None, int]:
        tid = _req_tenant(tenant_id, self._default_tenant_id)
        binding = await self._router.resolve_verified_slot_binding(
            tid,
            slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        turns_used = 0
        parsed: dict[str, object] = {}
        max_attempts = 1 + (MAX_LOUPE_SUBCROP_TURNS if self._crop_png_provider is not None else 0)
        for attempt in range(max_attempts):
            is_loupe = attempt > 0
            if is_loupe:
                turns_used += 1
            content = await self._build_user_content(task, is_loupe=is_loupe)
            parsed = await self._invoker.invoke_strict_json(
                binding=binding,
                schema_name="agent_2a_ordering_and_table_ir_v1",
                schema=_AGENT_2A_SCHEMA,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are Agent 2A Ordering & Table Topology Specialist. Cite only visible tokens and "
                            "som_id values from the supplied crop/stakes. Flag has_illegible_glyph_ambiguity=true "
                            "if any glyph requires a 2x loupe inspection."
                        ),
                    },
                    {"role": "user", "content": content},
                ],
                w3c_traceparent=w3c_traceparent,
            )
            if not bool(parsed.get("has_illegible_glyph_ambiguity", False)):
                break

        edges = tuple(
            VisualSlotBoxEdge(
                branch_prefix=str(e["branch_prefix"]),
                slot_position=int(e["slot_position"]),
                box_header_label=str(e["box_header_label"]),
                is_fixed_char_width=bool(e["is_fixed_char_width"]),
                delimiter_literal=str(e["delimiter_literal"]),
                option_tokens=_as_str_tuple(e.get("option_tokens")),
                footnote_clauses=_as_str_tuple(e.get("footnote_clauses")),
                observed_family_headers=_as_str_tuple(e.get("observed_family_headers")),
                cited_som_ids=_as_str_tuple(e.get("cited_som_ids")),
            )
            for e in (parsed.get("slot_box_edges") if isinstance(parsed.get("slot_box_edges"), list) else [])
            if isinstance(e, dict)
        )
        cells = tuple(
            VisualTableCellGroup(
                table_title=str(c["table_title"]),
                column_header_path=_as_str_tuple(c.get("column_header_path")),
                row_key_tokens=_as_str_tuple(c.get("row_key_tokens")),
                cell_literal=str(c["cell_literal"]),
                footnote_clauses=_as_str_tuple(c.get("footnote_clauses")),
                observed_family_headers=_as_str_tuple(c.get("observed_family_headers")),
                cited_som_ids=_as_str_tuple(c.get("cited_som_ids")),
            )
            for c in (parsed.get("merged_table_cells") if isinstance(parsed.get("merged_table_cells"), list) else [])
            if isinstance(c, dict)
        )
        ir = VisualOrderingAndTableTopologyIR(
            printed_root_prefixes=_as_str_tuple(parsed.get("printed_root_prefixes")),
            slot_box_edges=edges,
            merged_table_cells=cells,
            has_illegible_glyph_ambiguity=bool(parsed.get("has_illegible_glyph_ambiguity", False)),
            ambiguity_notes=_as_str_tuple(parsed.get("ambiguity_notes")),
        )
        return (ir, turns_used)

    async def run_agent_2b_cad_and_schematic(
        self,
        task: EscalatedVisionRegionTask,
        *,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[VisualCadAndWiringObservationIR | None, int]:
        tid = _req_tenant(tenant_id, self._default_tenant_id)
        binding = await self._router.resolve_verified_slot_binding(
            tid,
            slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        turns_used = 0
        parsed: dict[str, object] = {}
        max_attempts = 1 + (MAX_LOUPE_SUBCROP_TURNS if self._crop_png_provider is not None else 0)
        for attempt in range(max_attempts):
            is_loupe = attempt > 0
            if is_loupe:
                turns_used += 1
            content = await self._build_user_content(task, is_loupe=is_loupe)
            parsed = await self._invoker.invoke_strict_json(
                binding=binding,
                schema_name="agent_2b_cad_and_schematic_ir_v1",
                schema=_AGENT_2B_SCHEMA,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are Agent 2B CAD & Wiring Schematic Specialist. Extract dimensional callouts, "
                            "deadbands, clearances, and loop relations citing exact som_id stakes."
                        ),
                    },
                    {"role": "user", "content": content},
                ],
                w3c_traceparent=w3c_traceparent,
            )
            if not bool(parsed.get("has_illegible_glyph_ambiguity", False)):
                break

        obs = tuple(
            VisualCadDimensionOrLoopEdge(
                observation_kind=str(o["observation_kind"]),
                lhs_symbol=str(o["lhs_symbol"]),
                relation_operator=str(o["relation_operator"]),
                rhs_expression_tokens=_as_str_tuple(o.get("rhs_expression_tokens")),
                unit_literal=_as_opt_str(o.get("unit_literal")),
                mounting_or_zone_note=_as_opt_str(o.get("mounting_or_zone_note")),
                observed_family_headers=_as_str_tuple(o.get("observed_family_headers")),
                cited_som_ids=_as_str_tuple(o.get("cited_som_ids")),
            )
            for o in (parsed.get("observations") if isinstance(parsed.get("observations"), list) else [])
            if isinstance(o, dict)
        )
        ir = VisualCadAndWiringObservationIR(
            observations=obs,
            has_illegible_glyph_ambiguity=bool(parsed.get("has_illegible_glyph_ambiguity", False)),
            ambiguity_notes=_as_str_tuple(parsed.get("ambiguity_notes")),
        )
        return (ir, turns_used)


class AzureFoundryGrammarSynthesizerAdapter(GrammarSynthesizerAgentPort):
    """Live Agent 3 Grammar & Cross-Slice Join Synthesizer over `SLOT_3_FRONTIER_GRAMMAR_PRIMARY`."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        default_tenant_id: UUID | None = None,
        invoker: _FoundryJsonChatInvoker | None = None,
    ) -> None:
        self._router = model_router
        self._default_tenant_id = default_tenant_id
        self._invoker = invoker or _FoundryJsonChatInvoker()

    async def close(self) -> None:
        await self._invoker.close()

    async def synthesize_slice_grammar_and_links(
        self,
        *,
        slice_id: UUID,
        target_family_code: str,
        visual_ordering_and_cad_json: str,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[SynthesizedSliceGrammarBundle | JsonObject, tuple[CrossSliceJoinEdge, ...]]:
        tid = _req_tenant(tenant_id, self._default_tenant_id)
        binding = await self._router.resolve_verified_slot_binding(
            tid,
            slot=SupplyModelSlot.SLOT_3_FRONTIER_GRAMMAR_PRIMARY,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        parsed = await self._invoker.invoke_strict_json(
            binding=binding,
            schema_name="agent_3_grammar_and_links_v1",
            schema=_AGENT_3_SCHEMA,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Agent 3 Morphology & Cross-Slice Join Synthesizer. Compile exact model-code "
                        "slot domains, dependency edges, co-print discriminator, and G1/G2 CrossSliceJoinEdges."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "slice_id": str(slice_id),
                            "target_family_code": target_family_code,
                            "visual_ordering_and_cad": json.loads(visual_ordering_and_cad_json)
                            if visual_ordering_and_cad_json.strip()
                            else {},
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                },
            ],
            w3c_traceparent=w3c_traceparent,
        )

        slot_domains = tuple(
            (str(item["slot_name"]), _as_str_tuple(item.get("tokens")))
            for item in (parsed.get("slot_domains") if isinstance(parsed.get("slot_domains"), list) else [])
            if isinstance(item, dict)
        )
        dep_edges = tuple(
            (
                str(e["source_slot"]),
                str(e["source_token"]),
                str(e["target_slot"]),
                str(e["relation"]),
            )
            for e in (parsed.get("dependency_edges") if isinstance(parsed.get("dependency_edges"), list) else [])
            if isinstance(e, dict)
        )
        raw_disc = parsed.get("co_print_discriminator")
        discriminator: CoPrintedFamilyDiscriminator | None = None
        if isinstance(raw_disc, dict):
            discriminator = CoPrintedFamilyDiscriminator(
                discriminator_anchor_id=str(raw_disc["discriminator_anchor_id"]),
                page_number=int(raw_disc["page_number"]),
                axis=CoPrintDiscriminatorAxis(str(raw_disc["axis"])),
                include_tokens=_as_str_tuple(raw_disc.get("include_tokens")),
                exclude_tokens=_as_str_tuple(raw_disc.get("exclude_tokens")),
            )
        source_anchors = tuple(
            UUID(str(aid))
            for aid in (parsed.get("source_anchor_ids") if isinstance(parsed.get("source_anchor_ids"), list) else [])
        )
        grammar_jcs = canonicalize_jcs_bytes(parsed.get("grammar_ast") or {}).decode("utf-8")
        bundle = SynthesizedSliceGrammarBundle(
            tenant_id=tid,
            slice_id=slice_id,
            target_family_code=str(parsed.get("target_family_code") or target_family_code).strip().upper(),
            variant_partition_key=str(parsed.get("variant_partition_key") or "ROOT").strip() or "ROOT",
            morphology_archetype_code=str(parsed.get("morphology_archetype_code") or "LINEAR_DELIMITER_TREE"),
            grammar_ast_jcs_json=grammar_jcs,
            slot_domains=slot_domains,
            dependency_edges=dep_edges,
            co_print_discriminator=discriminator,
            source_anchor_ids=source_anchors,
            bundle_sha256=hashlib.sha256(grammar_jcs.encode("utf-8")).hexdigest(),
        )
        joins = tuple(
            CrossSliceJoinEdge(
                edge_id=UUID(str(j["edge_id"])),
                host_family_code=str(j["host_family_code"]).strip().upper(),
                target_family_code=str(j["target_family_code"]).strip().upper(),
                link_mode=CrossSliceLinkMode(str(j["link_mode"])),
                attachment_policy=CrossSliceAttachmentPolicy(str(j["attachment_policy"])),
                physics_boundary_kind=GraftPhysicsBoundaryKind(str(j["physics_boundary_kind"])),
                mount_slot_lexorank=_as_opt_str(j.get("mount_slot_lexorank")),
                composite_delimiter=str(j.get("composite_delimiter") or " + "),
                min_instances=int(j["min_instances"]),
                max_instances=int(j["max_instances"]),
                link_status=CrossSliceLinkStatus.AWAITING_STEWARD_CONFIRM,
                compatibility_drg_model_code=_as_opt_str(j.get("compatibility_drg_model_code")),
                host_variant_partition_key=str(j.get("host_variant_partition_key") or "ROOT"),
                target_variant_partition_key=str(j.get("target_variant_partition_key") or "ROOT"),
            )
            for j in (parsed.get("cross_slice_joins") if isinstance(parsed.get("cross_slice_joins"), list) else [])
            if isinstance(j, dict)
        )
        return (bundle, joins)


def _hydrate_drg_table(raw: object) -> DeclarativeDecisionTableAST | None:
    if not isinstance(raw, dict):
        return None
    axes = tuple(
        (str(ax["axis_name"]), _as_str_tuple(ax.get("allowed_tokens")))
        for ax in (raw.get("input_axes") if isinstance(raw.get("input_axes"), list) else [])
        if isinstance(ax, dict)
    )
    rules = tuple(
        DeclarativeDecisionRule(
            rule_id=str(r["rule_id"]),
            condition_vector=_as_str_tuple(r.get("condition_vector")),
            output_modality=SlotEpistemicModality(str(r["output_modality"])),
            output_attention=TrafficLightAttention(str(r["output_attention"])),
            action_code=str(r["action_code"]),
            rationale=str(r.get("rationale") or ""),
            rule_lexorank=str(r.get("rule_lexorank") or "0010"),
            extra_outputs=tuple(
                (str(eo["key"]), str(eo["value"]))
                for eo in (r.get("extra_outputs") if isinstance(r.get("extra_outputs"), list) else [])
                if isinstance(eo, dict)
            ),
        )
        for r in (raw.get("rules") if isinstance(raw.get("rules"), list) else [])
        if isinstance(r, dict)
    )
    return DeclarativeDecisionTableAST(
        table_id=str(raw["table_id"]),
        hit_policy=DecisionHitPolicy(str(raw["hit_policy"])),
        input_axes=axes,
        rules=rules,
    )


class AzureFoundrySymbolicConstraintAdapter(SymbolicConstraintCompilerPort):
    """Live Agent 4 `<= 3`-turn CEGAR Symbolic Constraint & CAD Compiler (`SLOT_4` / `SLOT_4B`)."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        default_tenant_id: UUID | None = None,
        invoker: _FoundryJsonChatInvoker | None = None,
    ) -> None:
        self._router = model_router
        self._default_tenant_id = default_tenant_id
        self._invoker = invoker or _FoundryJsonChatInvoker()

    async def close(self) -> None:
        await self._invoker.close()

    async def compile_slice_unified_constraints_and_cad(
        self,
        *,
        slice_id: UUID,
        family_code: str,
        variant_partition_key: str,
        closed_slot_domains: Mapping[str, Sequence[str]],
        visual_and_footnote_context_json: str,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> UnifiedSliceCompilationOutput:
        tid = _req_tenant(tenant_id, self._default_tenant_id)
        fam_up = family_code.strip().upper()
        norm_closed = {str(k): tuple(str(v) for v in vals) for k, vals in closed_slot_domains.items()}
        messages: list[dict[str, object]] = [
            {
                "role": "system",
                "content": (
                    "You are Agent 4 Neuro-Symbolic Safety & CAD Constraint Compiler. Emit deterministic "
                    "DRG decision tables, linear guards, open-world escape metadata, Decimal CAD specs, and "
                    "spatial-coordinate candidate safety claims passing Checks C3, C4, and C8."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "slice_id": str(slice_id),
                        "family_code": fam_up,
                        "variant_partition_key": variant_partition_key,
                        "closed_slot_domains": {k: list(v) for k, v in norm_closed.items()},
                        "visual_and_footnote_context": json.loads(visual_and_footnote_context_json)
                        if visual_and_footnote_context_json.strip()
                        else {},
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                ),
            },
        ]

        last_diags: tuple[str, ...] = ()
        for turn in range(1, MAX_AGENT4_CEGAR_TURNS + 1):
            chosen_slot = select_agent4_compiler_slot(
                cegar_turn_index=turn,
                footnote_and_rule_texts=(visual_and_footnote_context_json,),
            )
            binding = await self._router.resolve_verified_slot_binding(
                tid,
                slot=chosen_slot,
                caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
                sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
            )
            parsed = await self._invoker.invoke_strict_json(
                binding=binding,
                schema_name="agent_4_unified_compilation_v1",
                schema=_AGENT_4_SCHEMA,
                messages=messages,
                w3c_traceparent=w3c_traceparent,
            )
            output, ok, diags = self._hydrate_and_verify(
                family_code=fam_up,
                variant_partition_key=variant_partition_key,
                fallback_domains=norm_closed,
                parsed=parsed,
                cegar_turns_used=turn,
            )
            if ok:
                return output
            last_diags = diags
            messages.append({"role": "assistant", "content": json.dumps(parsed, ensure_ascii=False)})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"CEGAR repair turn {turn + 1}: fix Check C3/C4/C8 violations: "
                        + "; ".join(diags)
                    ),
                }
            )
        raise ValueError(f"AGENT4_CEGAR_COMPILATION_FAILED:{last_diags}")

    @staticmethod
    def _hydrate_and_verify(
        *,
        family_code: str,
        variant_partition_key: str,
        fallback_domains: dict[str, tuple[str, ...]],
        parsed: dict[str, object],
        cegar_turns_used: int,
    ) -> tuple[UnifiedSliceCompilationOutput, bool, tuple[str, ...]]:
        parsed_domains = {
            str(d["slot_name"]): _as_str_tuple(d.get("tokens"))
            for d in (parsed.get("slot_domains") if isinstance(parsed.get("slot_domains"), list) else [])
            if isinstance(d, dict)
        }
        slot_domains = parsed_domains or fallback_domains
        bucketers = tuple(
            DecimalThresholdBucketSpec(
                fact_column_key=str(b["fact_column_key"]),
                source_var_key=str(b["source_var_key"]),
                unit_symbol=str(b["unit_symbol"]),
                missing_token=str(b["missing_token"]),
                anchor_id=UUID(str(b["anchor_id"])),
                buckets=tuple(
                    DecimalIntervalBucket(
                        min_inclusive=_as_opt_decimal(iv.get("min_inclusive")),
                        max_inclusive=_as_opt_decimal(iv.get("max_inclusive")),
                        min_strict=bool(iv["min_strict"]),
                        max_strict=bool(iv["max_strict"]),
                        bucket_token=str(iv["bucket_token"]),
                    )
                    for iv in (b.get("buckets") if isinstance(b.get("buckets"), list) else [])
                    if isinstance(iv, dict)
                ),
            )
            for b in (parsed.get("fact_bucketers") if isinstance(parsed.get("fact_bucketers"), list) else [])
            if isinstance(b, dict)
        )
        guards = tuple(
            LinearDimensionalGuardSpec(
                guard_code=str(lg["guard_code"]),
                unit_symbol=str(lg["unit_symbol"]),
                terms=tuple(
                    (str(t["var_key"]), _as_decimal(t["coefficient"]))
                    for t in (lg.get("terms") if isinstance(lg.get("terms"), list) else [])
                    if isinstance(t, dict)
                ),
                constant_offset=_as_decimal(lg["constant_offset"]),
                violation_message=str(lg["violation_message"]),
                blame_slot_ids=_as_str_tuple(lg.get("blame_slot_ids")),
                anchor_id=UUID(str(lg["anchor_id"])),
            )
            for lg in (parsed.get("linear_guards") if isinstance(parsed.get("linear_guards"), list) else [])
            if isinstance(lg, dict)
        )
        companions = tuple(
            CompanionCardinalityLawSpec(
                law_code=str(c["law_code"]),
                companion_family_codes=_as_str_tuple(c.get("companion_family_codes")),
                primary_count_var=str(c["primary_count_var"]),
                min_companion_channels_mult=int(c["min_companion_channels_mult"]),
                earth_ref_extra_rods_non_metallic=int(c["earth_ref_extra_rods_non_metallic"]),
                anchor_id=UUID(str(c["anchor_id"])),
            )
            for c in (parsed.get("companion_laws") if isinstance(parsed.get("companion_laws"), list) else [])
            if isinstance(c, dict)
        )
        blame_map = {
            str(rb["rule_code"]): _as_str_tuple(rb.get("slot_ids"))
            for rb in (parsed.get("rule_blame_by_code") if isinstance(parsed.get("rule_blame_by_code"), list) else [])
            if isinstance(rb, dict)
        }
        constraint_bundle = FamilyBrochureConstraintBundle(
            family_code=family_code,
            slot_domains=slot_domains,
            fact_bucketers=bucketers,
            linear_guards=guards,
            companion_laws=companions,
            veto_drg=_hydrate_drg_table(parsed.get("veto_drg")),
            clamp_drg=_hydrate_drg_table(parsed.get("clamp_drg")),
            obligation_drg=_hydrate_drg_table(parsed.get("obligation_drg")),
            rule_blame_by_code=blame_map,
        )
        escape_drg = _hydrate_drg_table(parsed.get("escape_drg"))
        escape_meta = {
            str(m["rule_code"]): EscapeRuleMetadata(
                rule_code=str(m["rule_code"]),
                target_slot_id=str(m["target_slot_id"]),
                escalation_tier=EscapeEscalationTier(str(m["escalation_tier"])),
                eligible_substrate_slot_id=_as_opt_str(m.get("eligible_substrate_slot_id")),
                eligible_substrate_tokens=frozenset(_as_str_tuple(m.get("eligible_substrate_tokens"))),
                mandatory_review_reason=str(m["mandatory_review_reason"]),
                factory_checklist_prompts=_as_str_tuple(m.get("factory_checklist_prompts")),
                brochure_anchor_id=UUID(str(m["brochure_anchor_id"])),
            )
            for m in (parsed.get("escape_metadata") if isinstance(parsed.get("escape_metadata"), list) else [])
            if isinstance(m, dict)
        }
        unparseable = tuple(
            (UUID(str(u["anchor_id"])), str(u["rule_code"]), str(u["reason"]))
            for u in (parsed.get("unparseable_clauses") if isinstance(parsed.get("unparseable_clauses"), list) else [])
            if isinstance(u, dict)
        )

        raw_span = parsed.get("affine_span_spec")
        affine_span = (
            AffineSpanDerivationSpec(
                topology_kind=LongitudinalTopologyKind(str(raw_span["topology_kind"])),
                deadband_total_mm=_as_decimal(raw_span["deadband_total_mm"]),
                top_deadband_mm=_as_decimal(raw_span["top_deadband_mm"]),
                bottom_deadband_mm=_as_decimal(raw_span["bottom_deadband_mm"]),
                bottom_clearance_mm=_as_decimal(raw_span["bottom_clearance_mm"]),
                min_active_span_mm=_as_decimal(raw_span["min_active_span_mm"]),
                step_quantum_mm=_as_decimal(raw_span["step_quantum_mm"]),
                included_base_length_mm=_as_decimal(raw_span["included_base_length_mm"]),
            )
            if isinstance(raw_span, dict)
            else None
        )
        raw_tw = parsed.get("tw_stackup_spec")
        tw_spec = (
            CoupledThermowellStackupSpec(
                min_process_immersion_mm=_as_decimal(raw_tw["min_process_immersion_mm"]),
                default_tip_thickness_mm=_as_decimal(raw_tw["default_tip_thickness_mm"]),
                spring_preload_min_mm=_as_decimal(raw_tw["spring_preload_min_mm"]),
                spring_preload_max_mm=_as_decimal(raw_tw["spring_preload_max_mm"]),
                target_spring_preload_mm=_as_decimal(raw_tw["target_spring_preload_mm"]),
            )
            if isinstance(raw_tw, dict)
            else None
        )
        raw_split = parsed.get("split_spec")
        split_spec = (
            MultiSectionSplitSpec(
                max_single_section_mm=_as_decimal(raw_split["max_single_section_mm"]),
                split_coupler_kind=str(raw_split["split_coupler_kind"]),
                keeps_clamp_on_tx_continuous=bool(raw_split["keeps_clamp_on_tx_continuous"]),
            )
            if isinstance(raw_split, dict)
            else None
        )
        raw_pad = parsed.get("pad_tiler_spec")
        pad_spec = (
            DiscreteModulePadTilerSpec(
                catalog_group_code=str(raw_pad["catalog_group_code"]),
                modules=tuple(
                    GlassPadModuleEntry(
                        size_code=str(mod["size_code"]),
                        module_lexorank=str(mod["module_lexorank"]),
                        glass_length_mm=_as_decimal(mod["glass_length_mm"]),
                        visible_window_mm=_as_decimal(mod["visible_window_mm"]),
                    )
                    for mod in (raw_pad.get("modules") if isinstance(raw_pad.get("modules"), list) else [])
                    if isinstance(mod, dict)
                ),
                max_sections_per_gauge=int(raw_pad["max_sections_per_gauge"]),
                inter_pad_web_mm=_as_decimal(raw_pad["inter_pad_web_mm"]),
                valve_offset_by_token_mm=tuple(
                    (str(vo["token"]), _as_decimal(vo["offset_mm"]))
                    for vo in (
                        raw_pad.get("valve_offset_by_token_mm")
                        if isinstance(raw_pad.get("valve_offset_by_token_mm"), list)
                        else []
                    )
                    if isinstance(vo, dict)
                ),
                default_valve_offset_mm=_as_decimal(raw_pad["default_valve_offset_mm"]),
                max_nipple_extension_each_mm=_as_decimal(raw_pad["max_nipple_extension_each_mm"]),
                staggered_overlap_mm=_as_decimal(raw_pad["staggered_overlap_mm"]),
            )
            if isinstance(raw_pad, dict)
            else None
        )
        claims = tuple(
            CandidateSafetyClaimWithCoordinate(
                claim_id=UUID(str(sc["claim_id"])),
                safety_domain=str(sc["safety_domain"]),
                target_ast_path=str(sc["target_ast_path"]),
                extracted_value_repr=str(sc["extracted_value_repr"]),
                extracted_unit_or_basis=str(sc["extracted_unit_or_basis"]),
                unit_index=int(sc["unit_index"]),
                row_header_anchor_id=_as_opt_uuid(sc.get("row_header_anchor_id")),
                col_header_anchor_id=_as_opt_uuid(sc.get("col_header_anchor_id")),
                target_cell_anchor_id=UUID(str(sc["target_cell_anchor_id"])),
                linked_footnote_anchor_ids=tuple(
                    UUID(str(aid))
                    for aid in (
                        sc.get("linked_footnote_anchor_ids")
                        if isinstance(sc.get("linked_footnote_anchor_ids"), list)
                        else []
                    )
                ),
            )
            for sc in (
                parsed.get("safety_claims_with_coords")
                if isinstance(parsed.get("safety_claims_with_coords"), list)
                else []
            )
            if isinstance(sc, dict)
        )
        plugin_specs = tuple(
            (str(pg["spec_key"]), str(pg["spec_json"]))
            for pg in (parsed.get("plugin_geometry_specs") if isinstance(parsed.get("plugin_geometry_specs"), list) else [])
            if isinstance(pg, dict)
        )

        diags: list[str] = []
        ok_drg, drg_errs = verify_family_drg_checks_c4_and_c8(constraint_bundle)
        if not ok_drg:
            diags.extend(drg_errs)
        cad_errs = verify_cad_fabrication_ast_c3_c8(
            affine_spec=affine_span,
            split_spec=split_spec,
            tiler_spec=pad_spec,
            tw_stackup_spec=tw_spec,
        )
        if cad_errs:
            diags.extend(cad_errs)

        output = UnifiedSliceCompilationOutput(
            family_code=family_code,
            variant_partition_key=variant_partition_key,
            constraint_bundle=constraint_bundle,
            escape_drg=escape_drg,
            escape_metadata_by_rule_code=escape_meta,
            unparseable_clauses=unparseable,
            affine_span_spec=affine_span,
            tw_stackup_spec=tw_spec,
            split_spec=split_spec,
            pad_tiler_spec=pad_spec,
            safety_claims_with_coords=claims,
            cegar_turns_used=cegar_turns_used,
            plugin_geometry_specs=plugin_specs,
        )
        return (output, len(diags) == 0, tuple(diags))


class AzureFoundrySafetyCriticAdapter(CatalogSafetyCriticPort):
    """Clean-Room Orthogonal Agent 5 Critic over `SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC` (`25%` pool)."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        default_tenant_id: UUID | None = None,
        invoker: _FoundryJsonChatInvoker | None = None,
    ) -> None:
        self._router = model_router
        self._default_tenant_id = default_tenant_id
        self._invoker = invoker or _FoundryJsonChatInvoker()

    async def close(self) -> None:
        await self._invoker.close()

    async def _resolve_orthogonal_critic_binding(self, tenant_id: UUID) -> ModelSlotBindingSpec:
        critic_binding = await self._router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_5_ORTHOGONAL_CLEAN_ROOM_CRITIC,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        vision_binding = await self._router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_2_FRONTIER_VISION_PRIMARY,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        compiler_binding = await self._router.resolve_verified_slot_binding(
            tenant_id,
            slot=SupplyModelSlot.SLOT_4_PROACTIVE_REASONING_COMPILER,
            caller_plane=PlaneQuotaPool.SUPPLY_BATCH_25PCT_POOL,
            sensitivity=PayloadSensitivityClass.PUBLIC_CATALOG_BROCHURE,
        )
        verify_orthogonal_extractor_and_critic_bindings(
            vision_primary=vision_binding,
            compiler_primary=compiler_binding,
            critic_slot=critic_binding,
        )
        return critic_binding

    async def transcribe_blind_three_strip_aperture(
        self,
        *,
        slice_id: UUID,
        anchor_id: UUID,
        three_strip_png_bytes: bytes,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> BlindCropCriticReading:
        if not three_strip_png_bytes:
            raise ValueError("THREE_STRIP_PNG_BYTES_REQUIRED_FOR_CRITIC")
        tid = _req_tenant(tenant_id, self._default_tenant_id)
        binding = await self._resolve_orthogonal_critic_binding(tid)
        b64 = base64.b64encode(three_strip_png_bytes).decode("ascii")
        parsed = await self._invoker.invoke_strict_json(
            binding=binding,
            schema_name="agent_5a_blind_three_strip_reading_v1",
            schema=_AGENT_5A_SCHEMA,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Clean-Room Safety Critic Pass-5A. You have ZERO visibility into prior claims. "
                        "Read only the exact printed value, unit, and basis/zone shown in the 3-strip aperture."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"slice_id": str(slice_id), "anchor_id": str(anchor_id)},
                                sort_keys=True,
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    ],
                },
            ],
            w3c_traceparent=w3c_traceparent,
        )
        return BlindCropCriticReading(
            is_aperture_legible=bool(parsed["is_aperture_legible"]),
            printed_value_literal=str(parsed["printed_value_literal"]),
            printed_unit_literal=str(parsed["printed_unit_literal"]),
            basis_or_zone_tag=str(parsed["basis_or_zone_tag"]),
            discrete_enum_token=_as_opt_str(parsed.get("discrete_enum_token")),
        )

    async def synthesize_counterfactual_footnote_probes(
        self,
        *,
        slice_id: UUID,
        raw_footnote_blocks: Sequence[tuple[UUID, str]],
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> tuple[CounterfactualSafetyProbe, ...]:
        if not raw_footnote_blocks:
            return ()
        tid = _req_tenant(tenant_id, self._default_tenant_id)
        binding = await self._resolve_orthogonal_critic_binding(tid)
        parsed = await self._invoker.invoke_strict_json(
            binding=binding,
            schema_name="agent_5b_counterfactual_probes_v1",
            schema=_AGENT_5B_SCHEMA,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Clean-Room Safety Critic Pass-5B. From raw footnote prose alone, synthesize "
                        "adversarial counterfactual probes testing boundary admissibility and veto conditions."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "slice_id": str(slice_id),
                            "raw_footnote_blocks": [
                                {"footnote_anchor_id": str(fid), "text": txt}
                                for fid, txt in raw_footnote_blocks
                            ],
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                },
            ],
            w3c_traceparent=w3c_traceparent,
        )
        return tuple(
            CounterfactualSafetyProbe(
                footnote_anchor_id=UUID(str(p["footnote_anchor_id"])),
                probe_description=str(p["probe_description"]),
                slot_assignments=tuple(
                    (str(sa["slot_name"]), str(sa["token"]))
                    for sa in (p.get("slot_assignments") if isinstance(p.get("slot_assignments"), list) else [])
                    if isinstance(sa, dict)
                ),
                process_temp_c=_as_opt_decimal(p.get("process_temp_c")),
                process_pressure_bar_g=_as_opt_decimal(p.get("process_pressure_bar_g")),
                process_sg=_as_opt_decimal(p.get("process_sg")),
                service_regime_tag=_as_opt_str(p.get("service_regime_tag")),
                expected_admissible=bool(p["expected_admissible"]),
            )
            for p in (parsed.get("probes") if isinstance(parsed.get("probes"), list) else [])
            if isinstance(p, dict)
        )

    async def audit_open_world_escape_clause_blind(
        self,
        *,
        slice_id: UUID,
        rule_code: str,
        anchor_id: UUID,
        clause_crop_png_bytes: bytes,
        tenant_id: UUID | None = None,
        w3c_traceparent: str | None = None,
    ) -> BlindEscapeClauseAuditReading:
        if not clause_crop_png_bytes:
            raise ValueError("CLAUSE_CROP_PNG_BYTES_REQUIRED_FOR_CRITIC")
        tid = _req_tenant(tenant_id, self._default_tenant_id)
        binding = await self._resolve_orthogonal_critic_binding(tid)
        b64 = base64.b64encode(clause_crop_png_bytes).decode("ascii")
        parsed = await self._invoker.invoke_strict_json(
            binding=binding,
            schema_name="agent_5c_escape_clause_blind_audit_v1",
            schema=_AGENT_5C_SCHEMA,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Clean-Room Safety Critic Pass-5C. Inspect the clause crop blindly for "
                        "printed open-world invitations ('Consult Factory' / 'On Request'), Tier-C3 OEM "
                        "backdoor restrictions, and high-grade/metallic substrate preconditions."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {
                                    "slice_id": str(slice_id),
                                    "rule_code": rule_code,
                                    "anchor_id": str(anchor_id),
                                },
                                sort_keys=True,
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    ],
                },
            ],
            w3c_traceparent=w3c_traceparent,
        )
        return BlindEscapeClauseAuditReading(
            rule_code=rule_code,
            anchor_id=anchor_id,
            printed_clause_text=str(parsed["printed_clause_text"]),
            has_printed_open_invitation=bool(parsed["has_printed_open_invitation"]),
            forbids_tier_c3_oem_widening=bool(parsed["forbids_tier_c3_oem_widening"]),
            requires_metallic_or_high_grade_substrate=bool(parsed["requires_metallic_or_high_grade_substrate"]),
        )


class FoundryGuildSpecialistsAdapter:
    """Unified DI bundle exposing live Foundry S1..S4 specialists (`25%` Supply Batch Pool)."""

    def __init__(
        self,
        *,
        model_router: CatalogModelSlotRouterPort,
        default_tenant_id: UUID | None = None,
        endpoint_url: str | None = None,
        api_key: str | None = None,
        api_version: str = _DEFAULT_FOUNDRY_API_VERSION,
        bearer_token_provider: Callable[[], Awaitable[str]] | None = None,
        http_transport: httpx.AsyncBaseTransport | None = None,
        crop_png_provider: Callable[[EscalatedVisionRegionTask, bool], Awaitable[bytes | None]] | None = None,
    ) -> None:
        self._invoker = _FoundryJsonChatInvoker(
            endpoint_url=endpoint_url,
            api_key=api_key,
            api_version=api_version,
            bearer_token_provider=bearer_token_provider,
            http_transport=http_transport,
        )
        self.vision = AzureFoundryVisionSpecialistAdapter(
            model_router=model_router,
            default_tenant_id=default_tenant_id,
            invoker=self._invoker,
            crop_png_provider=crop_png_provider,
        )
        self.grammar = AzureFoundryGrammarSynthesizerAdapter(
            model_router=model_router,
            default_tenant_id=default_tenant_id,
            invoker=self._invoker,
        )
        self.compiler = AzureFoundrySymbolicConstraintAdapter(
            model_router=model_router,
            default_tenant_id=default_tenant_id,
            invoker=self._invoker,
        )
        self.critic = AzureFoundrySafetyCriticAdapter(
            model_router=model_router,
            default_tenant_id=default_tenant_id,
            invoker=self._invoker,
        )

    async def close(self) -> None:
        await self._invoker.close()


__all__ = [
    "AzureFoundryGrammarSynthesizerAdapter",
    "AzureFoundrySafetyCriticAdapter",
    "AzureFoundrySymbolicConstraintAdapter",
    "AzureFoundryVisionSpecialistAdapter",
    "FoundryGuildSpecialistsAdapter",
]
