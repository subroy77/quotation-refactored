"""Ring 1 Stateless Four-Zone Attention Frame Compactor & BP1 Prefix Pin Engine (`Q-DS-41`).

Pure Python stdlib + `shared_kernel` + `skill_playbook_engine` assembly engine (`0` SDKs,
`0` floats, `0` `math`, `0` upward imports, `0` tenant proper nouns).
Pins KV-cache breakpoint `BP_1` strictly to immutable `Zone 1` (`<= 1,600` tok) over the
3-leaf cognitive epoch pin, enforces `Zone 2 <= 1,500` (`<= 300`/subgroup), `Zone 3 <= 2,400`
(`<= 40` stripped `PhysicalSubCluster`s, `<= 12,288` UTF-8 bytes, `0` forbidden keys), and
`Zone 4 <= 644` (`<= 64 B` wire handles + optional `<= 400`-tok sanitized excerpt) within the
hard `6,144`-token total envelope.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import json
import re

from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    ATTENTION_FRAME_MAX_TOTAL_TOKENS,
    EXPAND_STATE_HANDLE_MAX_TOKENS,
    FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS,
    FourZoneAttentionFrame,
    PromptCacheEpochPin,
    REVERSIBLE_HANDLE_MAX_BYTES,
    ReversibleStateHandle,
    ZONE_1_MAX_TOKENS,
    ZONE_2_MAX_TOKENS,
    ZONE_2_PER_SUBGROUP_MAX_TOKENS,
    ZONE_3_MAX_COUPLED_SUBCLUSTERS,
    ZONE_3_MAX_TOKENS,
    ZONE_3_MAX_UTF8_BYTES,
    ZONE_4_MAX_TOKENS,
)
from src.core.shared_kernel.schedule_quotient_models import PhysicalSubCluster
from src.core.systems.skill_playbook_engine import (
    ContractedSkillPlaybook,
    SkillReferenceSlice,
    estimate_deterministic_subword_tokens,
)

EMPTY_SKILLS_FALLBACK_SHA256: str = hashlib.sha256(b'{"skills":[]}').hexdigest()

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_FORBIDDEN_EXCERPT_KEY_RE = re.compile(
    r"(?:(?:[\"']|\b)(?:quantity|unit_price|extended_amount|discount_pct|authoritative_worm_uri)(?:[\"']|\b)\s*[:=]"
    r"|\bauthoritative_worm_uri\b"
    r"|demand-issued-worm-offers)",
    re.IGNORECASE | re.ASCII,
)


class AttentionFrameBudgetExceededError(ValueError):
    """Raised fail-closed when any 4-zone token, byte, subcluster, or handle ceiling is exceeded."""


class ForbiddenZoneThreeFieldError(ValueError):
    """Raised fail-closed when Zone 3 or a sanitized handle excerpt carries forbidden fields."""


def _require_hex64(field_name: str, digest: str) -> str:
    if not isinstance(digest, str):
        raise ValueError(f"INVALID_SHA256_DIGEST:{field_name}")
    cleaned = digest.strip().lower()
    if not _HEX64_RE.fullmatch(cleaned):
        raise ValueError(f"INVALID_SHA256_DIGEST:{field_name}")
    return cleaned


def _require_strict_budget_int(field_name: str, value: int, hard_ceiling: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"NON_NEGATIVE_STRICT_INT_REQUIRED:{field_name}")
    if value > hard_ceiling:
        raise AttentionFrameBudgetExceededError(
            f"BUDGET_OVERRIDE_EXCEEDS_HARD_CEILING:{field_name}:{value}>{hard_ceiling}"
        )
    return value


def _assert_no_forbidden_keys_recursive(payload: object) -> None:
    if isinstance(payload, Mapping):
        for raw_key, val in payload.items():
            key_norm = str(raw_key).strip().lower()
            if key_norm in FORBIDDEN_ZONE_THREE_AND_HANDLE_KEYS:
                raise ForbiddenZoneThreeFieldError(f"FORBIDDEN_ZONE_THREE_FIELD:{key_norm}")
            _assert_no_forbidden_keys_recursive(val)
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            _assert_no_forbidden_keys_recursive(item)


def build_compact_handle_wire_token(handle: ReversibleStateHandle) -> str:
    """Render deterministic <= 64-byte compact Zone-4 wire pointer token (0 WORM URI)."""
    if not isinstance(handle, ReversibleStateHandle):
        raise ValueError("REVERSIBLE_STATE_HANDLE_REQUIRED")
    token = f"H|{handle.handle_id}|t{handle.turn_seq}|{handle.sanitized_projection_sha256[:16]}"
    token_bytes = len(token.encode("utf-8"))
    if token_bytes > REVERSIBLE_HANDLE_MAX_BYTES:
        raise AttentionFrameBudgetExceededError(
            f"REVERSIBLE_STATE_HANDLE_WIRE_TOKEN_EXCEEDS_64_BYTES:{token_bytes}"
        )
    return token


def validate_sanitized_handle_excerpt(excerpt: str) -> int:
    """Validate an expanded sanitized handle excerpt against forbidden keys and <= 400-tok cap."""
    if not isinstance(excerpt, str):
        raise ValueError("SANITIZED_HANDLE_EXCERPT_MUST_BE_STR")
    if _FORBIDDEN_EXCERPT_KEY_RE.search(excerpt):
        raise ForbiddenZoneThreeFieldError("FORBIDDEN_KEY_OR_WORM_URI_IN_HANDLE_EXCERPT")
    try:
        parsed = json.loads(excerpt)
    except ValueError:
        parsed = None
    if parsed is not None:
        _assert_no_forbidden_keys_recursive(parsed)
    tokens = estimate_deterministic_subword_tokens(excerpt)
    if tokens > EXPAND_STATE_HANDLE_MAX_TOKENS:
        raise AttentionFrameBudgetExceededError(
            f"EXPAND_STATE_HANDLE_TOKEN_BUDGET_EXCEEDED:{tokens}>{EXPAND_STATE_HANDLE_MAX_TOKENS}"
        )
    return tokens


def _serialize_physical_subcluster(sc: PhysicalSubCluster) -> dict[str, object]:
    if not isinstance(sc, PhysicalSubCluster):
        raise ForbiddenZoneThreeFieldError(
            f"ZONE_3_REQUIRES_PHYSICAL_SUBCLUSTER:{type(sc).__name__}"
        )
    op = sc.operating_envelope
    haz = sc.hazardous_envelope
    serialized: dict[str, object] = {
        "deontic_equivalence_hash": sc.deontic_equivalence_hash,
        "family_candidate_code": sc.family_candidate_code,
        "flange_and_moc_signature": sc.flange_and_moc_signature,
        "hazardous_envelope": {
            "gas_group_code": haz.gas_group_code,
            "protection_concept_code": haz.protection_concept_code,
            "temp_class_code": haz.temp_class_code,
            "zone_code": haz.zone_code,
        },
        "operating_envelope": {
            "medium_canonical_id": op.medium_canonical_id,
            "operating_pressure_max_bar_g": (
                str(op.operating_pressure_max_bar_g)
                if op.operating_pressure_max_bar_g is not None
                else None
            ),
            "operating_pressure_min_bar_g": (
                str(op.operating_pressure_min_bar_g)
                if op.operating_pressure_min_bar_g is not None
                else None
            ),
            "operating_temp_max_c": (
                str(op.operating_temp_max_c) if op.operating_temp_max_c is not None else None
            ),
            "operating_temp_min_c": (
                str(op.operating_temp_min_c) if op.operating_temp_min_c is not None else None
            ),
            "phase_regime": op.phase_regime,
            "specific_gravity_max": (
                str(op.specific_gravity_max) if op.specific_gravity_max is not None else None
            ),
            "specific_gravity_min": (
                str(op.specific_gravity_min) if op.specific_gravity_min is not None else None
            ),
        },
        "parent_deontic_cluster_id": sc.parent_deontic_cluster_id,
        "physical_equivalence_hash": sc.physical_equivalence_hash,
        "qap_modifier_codes": sorted(sc.qap_modifier_codes),
        "quantized_dims_mm": [[dim_key, str(dim_val)] for dim_key, dim_val in sorted(sc.quantized_dims_mm)],
        "splice_section_count": sc.splice_section_count,
        "sub_cluster_id": sc.sub_cluster_id,
    }
    _assert_no_forbidden_keys_recursive(serialized)
    return serialized


class AttentionFrameCompactor:
    """Stateless prefix-invariant 4-zone attention frame compiler and budget enforcer."""

    @staticmethod
    def resolve_leaf_skills_sha256(leaf_skills_sha256: str | None) -> str:
        """Bind deterministic SHA256('{\"skills\":[]}') when pre-skill bundle has no skills leaf."""
        if leaf_skills_sha256 is None or not leaf_skills_sha256.strip():
            return EMPTY_SKILLS_FALLBACK_SHA256
        return _require_hex64("leaf_skills_sha256", leaf_skills_sha256)

    @classmethod
    def compute_cognitive_prefix_epoch_sha256(
        cls,
        *,
        leaf_morphology_sha256: str,
        leaf_physics_policy_sha256: str,
        leaf_skills_sha256: str | None = None,
    ) -> str:
        """Hash strictly the 3 cognitive leaves independent of non-cognitive bundle roots."""
        clean_morph = _require_hex64("leaf_morphology_sha256", leaf_morphology_sha256)
        clean_phys = _require_hex64("leaf_physics_policy_sha256", leaf_physics_policy_sha256)
        clean_skills = cls.resolve_leaf_skills_sha256(leaf_skills_sha256)
        envelope = {
            "leaf_morphology_sha256": clean_morph,
            "leaf_physics_policy_sha256": clean_phys,
            "leaf_skills_sha256": clean_skills,
        }
        canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def compute_transitive_playbook_sha256(
        *,
        active_playbooks: Sequence[ContractedSkillPlaybook],
        triggered_reference_slices: Sequence[SkillReferenceSlice] = (),
    ) -> str:
        """Hash active procedure playbooks plus conditionally triggered appendix slices."""
        ordered_playbooks = [
            {
                "playbook_sha256": pb.playbook_sha256,
                "skill_slug": pb.skill_slug,
            }
            for pb in sorted(active_playbooks, key=lambda item: (item.skill_slug, item.playbook_sha256))
        ]
        ordered_refs = [
            {
                "provenance_anchor_id": ref.provenance_anchor_id,
                "reference_rel_path": ref.reference_rel_path,
                "slice_sha256": ref.slice_sha256,
            }
            for ref in sorted(
                triggered_reference_slices,
                key=lambda item: (
                    item.reference_rel_path,
                    item.provenance_anchor_id,
                    item.slice_sha256,
                ),
            )
        ]
        envelope = {
            "playbooks": ordered_playbooks,
            "triggered_reference_slices": ordered_refs,
        }
        canonical = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def build_four_zone_frame(
        cls,
        *,
        leaf_morphology_sha256: str,
        leaf_physics_policy_sha256: str,
        leaf_skills_sha256: str | None = None,
        system_constitution_header: str,
        rfq_global_context_header: str,
        active_playbooks: Sequence[ContractedSkillPlaybook] = (),
        zone_2_subgroup_contexts: Mapping[str, str] | Sequence[tuple[str, str]] = (),
        triggered_reference_slices: Sequence[SkillReferenceSlice] = (),
        zone_2_episodic_notes: Sequence[str] = (),
        physical_subclusters: Sequence[PhysicalSubCluster] = (),
        active_tombstone_lines: Sequence[str] = (),
        reversible_handles: Sequence[ReversibleStateHandle] = (),
        expanded_handle_excerpt: str | None = None,
        zone_1_max_tokens: int = ZONE_1_MAX_TOKENS,
        zone_2_max_tokens: int = ZONE_2_MAX_TOKENS,
        zone_2_per_subgroup_max_tokens: int = ZONE_2_PER_SUBGROUP_MAX_TOKENS,
        zone_3_max_tokens: int = ZONE_3_MAX_TOKENS,
        zone_4_max_tokens: int = ZONE_4_MAX_TOKENS,
    ) -> FourZoneAttentionFrame:
        """Assemble an immutable FourZoneAttentionFrame pinning BP_1 strictly to Zone 1."""
        z1_cap = _require_strict_budget_int("zone_1_max_tokens", zone_1_max_tokens, ZONE_1_MAX_TOKENS)
        z2_cap = _require_strict_budget_int("zone_2_max_tokens", zone_2_max_tokens, ZONE_2_MAX_TOKENS)
        z2_sub_cap = _require_strict_budget_int(
            "zone_2_per_subgroup_max_tokens",
            zone_2_per_subgroup_max_tokens,
            ZONE_2_PER_SUBGROUP_MAX_TOKENS,
        )
        z3_cap = _require_strict_budget_int("zone_3_max_tokens", zone_3_max_tokens, ZONE_3_MAX_TOKENS)
        z4_cap = _require_strict_budget_int("zone_4_max_tokens", zone_4_max_tokens, ZONE_4_MAX_TOKENS)

        clean_morph = _require_hex64("leaf_morphology_sha256", leaf_morphology_sha256)
        clean_phys = _require_hex64("leaf_physics_policy_sha256", leaf_physics_policy_sha256)
        clean_skills = cls.resolve_leaf_skills_sha256(leaf_skills_sha256)
        cognitive_epoch_sha = cls.compute_cognitive_prefix_epoch_sha256(
            leaf_morphology_sha256=clean_morph,
            leaf_physics_policy_sha256=clean_phys,
            leaf_skills_sha256=clean_skills,
        )
        transitive_sha = cls.compute_transitive_playbook_sha256(
            active_playbooks=active_playbooks,
            triggered_reference_slices=triggered_reference_slices,
        )

        # Zone 1: strictly invariant across micro-batches, triggered references, and CEGAR retries.
        z1_blocks: list[str] = [f"COGNITIVE_EPOCH_PIN:{cognitive_epoch_sha}"]
        if system_constitution_header.strip():
            z1_blocks.append(system_constitution_header.strip())
        if rfq_global_context_header.strip():
            z1_blocks.append(rfq_global_context_header.strip())
        for pb in sorted(active_playbooks, key=lambda item: (item.skill_slug, item.playbook_sha256)):
            pb_block = (
                f"[SKILL:{pb.skill_slug}|{pb.playbook_sha256[:16]}]\n"
                f"{pb.header_manifest_summary.strip()}\n"
                f"{pb.body_procedure_markdown.strip()}"
            ).strip()
            z1_blocks.append(pb_block)
        zone_1_frozen_prefix = "\n\n".join(z1_blocks)
        bp1_prefix_sha256 = hashlib.sha256(zone_1_frozen_prefix.encode("utf-8")).hexdigest()
        zone_1_tokens = estimate_deterministic_subword_tokens(zone_1_frozen_prefix)
        if zone_1_tokens > z1_cap:
            raise AttentionFrameBudgetExceededError(
                f"ZONE_1_TOKEN_BUDGET_EXCEEDED:{zone_1_tokens}>{z1_cap}"
            )

        # Zone 2: batch-specific sorted ontology contexts, triggered reference slices, and episodes.
        subgroup_pairs: list[tuple[str, str]]
        if isinstance(zone_2_subgroup_contexts, Mapping):
            subgroup_pairs = sorted(
                ((str(k), str(v)) for k, v in zone_2_subgroup_contexts.items()),
                key=lambda item: item[0],
            )
        else:
            subgroup_pairs = sorted(
                ((str(k), str(v)) for k, v in zone_2_subgroup_contexts),
                key=lambda item: item[0],
            )

        z2_blocks: list[str] = []
        for subgroup_id, subgroup_text in subgroup_pairs:
            cleaned_sub = subgroup_text.strip()
            sub_toks = estimate_deterministic_subword_tokens(cleaned_sub)
            if sub_toks > z2_sub_cap:
                raise AttentionFrameBudgetExceededError(
                    f"ZONE_2_SUBGROUP_TOKEN_BUDGET_EXCEEDED:{subgroup_id}:{sub_toks}>{z2_sub_cap}"
                )
            if cleaned_sub:
                z2_blocks.append(f"[SUBGROUP:{subgroup_id}]\n{cleaned_sub}")

        for ref in sorted(
            triggered_reference_slices,
            key=lambda item: (item.reference_rel_path, item.provenance_anchor_id, item.slice_sha256),
        ):
            ref_text = ref.slice_markdown.strip()
            if ref_text:
                z2_blocks.append(
                    f"[REF:{ref.reference_rel_path}|{ref.provenance_anchor_id}]\n{ref_text}"
                )

        for note in sorted(n.strip() for n in zone_2_episodic_notes if n.strip()):
            z2_blocks.append(f"[EPISODE]\n{note}")

        zone_2_dynamic_context = "\n\n".join(z2_blocks)
        zone_2_tokens = estimate_deterministic_subword_tokens(zone_2_dynamic_context)
        if zone_2_tokens > z2_cap:
            raise AttentionFrameBudgetExceededError(
                f"ZONE_2_TOKEN_BUDGET_EXCEEDED:{zone_2_tokens}>{z2_cap}"
            )

        # Zone 3: strictly PhysicalSubCluster items (C-11 money/quantity/tag blind).
        if len(physical_subclusters) > ZONE_3_MAX_COUPLED_SUBCLUSTERS:
            raise AttentionFrameBudgetExceededError(
                f"ZONE_3_SUBCLUSTER_COUNT_EXCEEDED:{len(physical_subclusters)}>{ZONE_3_MAX_COUPLED_SUBCLUSTERS}"
            )
        for candidate in physical_subclusters:
            if not isinstance(candidate, PhysicalSubCluster):
                raise ForbiddenZoneThreeFieldError(
                    f"ZONE_3_REQUIRES_PHYSICAL_SUBCLUSTER:{type(candidate).__name__}"
                )
        ordered_subclusters = sorted(
            physical_subclusters,
            key=lambda item: (item.sub_cluster_id, item.physical_equivalence_hash),
        )
        serialized_subclusters = [_serialize_physical_subcluster(sc) for sc in ordered_subclusters]
        zone_3_stripped_subclusters_json = json.dumps(
            serialized_subclusters,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        z3_bytes = len(zone_3_stripped_subclusters_json.encode("utf-8"))
        if z3_bytes > ZONE_3_MAX_UTF8_BYTES:
            raise AttentionFrameBudgetExceededError(
                f"ZONE_3_UTF8_BYTES_EXCEEDED:{z3_bytes}>{ZONE_3_MAX_UTF8_BYTES}"
            )
        zone_3_tokens = estimate_deterministic_subword_tokens(zone_3_stripped_subclusters_json)
        if zone_3_tokens > z3_cap:
            raise AttentionFrameBudgetExceededError(
                f"ZONE_3_TOKEN_BUDGET_EXCEEDED:{zone_3_tokens}>{z3_cap}"
            )

        # Zone 4: <= 64 B wire handles, append-only tombstones, and optional <= 400-tok sanitized excerpt.
        ordered_handles = tuple(
            sorted(reversible_handles, key=lambda h: (h.turn_seq, h.handle_id))
        )
        z4_blocks: list[str] = []
        if ordered_handles:
            wire_tokens = [build_compact_handle_wire_token(h) for h in ordered_handles]
            z4_blocks.append("[HANDLES]\n" + "\n".join(wire_tokens))

        clean_tombstones = [line.strip() for line in active_tombstone_lines if line.strip()]
        if clean_tombstones:
            z4_blocks.append("[TOMBSTONES]\n" + "\n".join(clean_tombstones))

        if expanded_handle_excerpt is not None and expanded_handle_excerpt.strip():
            validate_sanitized_handle_excerpt(expanded_handle_excerpt)
            z4_blocks.append("[EXPANDED_SANITIZED_EXCERPT]\n" + expanded_handle_excerpt.strip())

        zone_4_working_memory = "\n\n".join(z4_blocks)
        zone_4_tokens = estimate_deterministic_subword_tokens(zone_4_working_memory)
        if zone_4_tokens > z4_cap:
            raise AttentionFrameBudgetExceededError(
                f"ZONE_4_TOKEN_BUDGET_EXCEEDED:{zone_4_tokens}>{z4_cap}"
            )

        total_tokens = zone_1_tokens + zone_2_tokens + zone_3_tokens + zone_4_tokens
        if total_tokens > ATTENTION_FRAME_MAX_TOTAL_TOKENS:
            raise AttentionFrameBudgetExceededError(
                f"ATTENTION_FRAME_TOTAL_TOKEN_BUDGET_EXCEEDED:{total_tokens}>{ATTENTION_FRAME_MAX_TOTAL_TOKENS}"
            )

        epoch_pin = PromptCacheEpochPin(
            leaf_morphology_sha256=clean_morph,
            leaf_physics_policy_sha256=clean_phys,
            leaf_skills_sha256=clean_skills,
            cognitive_prefix_epoch_sha256=cognitive_epoch_sha,
            bp1_prefix_sha256=bp1_prefix_sha256,
            transitive_playbook_sha256=transitive_sha,
        )
        return FourZoneAttentionFrame(
            epoch_pin=epoch_pin,
            zone_1_frozen_prefix=zone_1_frozen_prefix,
            zone_2_dynamic_context=zone_2_dynamic_context,
            zone_3_stripped_subclusters_json=zone_3_stripped_subclusters_json,
            zone_4_working_memory=zone_4_working_memory,
            zone_1_tokens=zone_1_tokens,
            zone_2_tokens=zone_2_tokens,
            zone_3_tokens=zone_3_tokens,
            zone_4_tokens=zone_4_tokens,
            zone_3_coupled_subcluster_count=len(ordered_subclusters),
            reversible_handles=ordered_handles,
        )


__all__: tuple[str, ...] = (
    "AttentionFrameBudgetExceededError",
    "AttentionFrameCompactor",
    "EMPTY_SKILLS_FALLBACK_SHA256",
    "ForbiddenZoneThreeFieldError",
    "build_compact_handle_wire_token",
    "validate_sanitized_handle_excerpt",
)
