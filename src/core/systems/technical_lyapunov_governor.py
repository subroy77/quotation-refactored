"""Ring 1 Stateless Non-Monetary Technical Lyapunov Governor & Saga Rollover Engine (`Q-DS-40`).

Pure Python stdlib + `shared_kernel` well-founded convergence verifier (`0` SDKs, `0` floats,
`0` `math`, `0` currency terms, `0` upward imports, `0` tenant proper nouns).
Enforces lexicographical strict descent over `TechnicalLyapunovPotential`, cross-loop tombstone
exclusion, per-origin re-entry fuel bounds (`<= 3` micro CEGAR, `<= 2` macro loops), and
cryptographically hash-chained `200`-event generation rollover receipts.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from uuid import UUID

from src.core.shared_kernel.lyapunov_and_attention_contracts import (
    MAX_EVENTS_PER_SAGA_GENERATION,
    MAX_MACRO_REENTRY_CYCLES,
    MAX_MICRO_CEGAR_CYCLES,
    SagaGenerationRolloverReceipt,
    TechnicalLyapunovPotential,
    TombstoneLoopOrigin,
    build_saga_generation_archive_blob_uri,
)
from src.core.shared_kernel.worm_ledger import (
    canonicalize_jcs_bytes,
    compute_worm_row_chain_sha256,
)

_HEX64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)
_HEX128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)
_ROLLOVER_ENTRY_KIND: str = "SAGA_GENERATION_ROLLOVER"


def _require_strict_non_negative_int(field_name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"NON_NEGATIVE_STRICT_INT_REQUIRED:{field_name}")
    return value


def _require_hex64(field_name: str, value: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"INVALID_SHA256_DIGEST:{field_name}")
    cleaned = value.strip().lower()
    if not _HEX64_RE.fullmatch(cleaned):
        raise ValueError(f"INVALID_SHA256_DIGEST:{field_name}")
    return cleaned


def _require_non_forged_ed25519_sig_hex(sig_hex: str) -> str:
    if not isinstance(sig_hex, str):
        raise ValueError("INVALID_NOTARY_ED25519_SIGNATURE_HEX")
    cleaned = sig_hex.strip().lower()
    if not _HEX128_RE.fullmatch(cleaned):
        raise ValueError("INVALID_NOTARY_ED25519_SIGNATURE_HEX")
    if cleaned[:64] == cleaned[64:]:
        raise ValueError("FORGED_DUPLICATED_DIGEST_SIGNATURE_FORBIDDEN")
    return cleaned


@dataclass(frozen=True, slots=True)
class LyapunovTransitionDecision:
    """Immutable admission verdict for one bounded CEGAR or macro re-entry transition."""

    admitted: bool
    loop_origin: TombstoneLoopOrigin
    c_fuel_remaining_after: int
    strict_potential_descent: bool
    candidate_already_tombstoned: bool
    escalate_to_pareto_assist: bool
    rejection_reason: str | None
    prior_potential: TechnicalLyapunovPotential
    candidate_potential: TechnicalLyapunovPotential
    candidate_signature_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.loop_origin, TombstoneLoopOrigin):
            raise ValueError("INVALID_TOMBSTONE_LOOP_ORIGIN")
        _require_strict_non_negative_int("c_fuel_remaining_after", self.c_fuel_remaining_after)
        _require_hex64("candidate_signature_sha256", self.candidate_signature_sha256)
        if not isinstance(self.prior_potential, TechnicalLyapunovPotential):
            raise ValueError("INVALID_PRIOR_LYAPUNOV_POTENTIAL")
        if not isinstance(self.candidate_potential, TechnicalLyapunovPotential):
            raise ValueError("INVALID_CANDIDATE_LYAPUNOV_POTENTIAL")


class TechnicalLyapunovGovernor:
    """Stateless well-founded convergence and 200-event generation rollover governor."""

    @staticmethod
    def max_fuel_for_origin(loop_origin: TombstoneLoopOrigin) -> int:
        """Return canonical bounded cycle budget for a cross-loop origin."""
        if not isinstance(loop_origin, TombstoneLoopOrigin):
            raise ValueError("INVALID_TOMBSTONE_LOOP_ORIGIN")
        if loop_origin == TombstoneLoopOrigin.MICRO_CEGAR:
            return MAX_MICRO_CEGAR_CYCLES
        return MAX_MACRO_REENTRY_CYCLES

    @classmethod
    def evaluate_reentry_step(
        cls,
        *,
        loop_origin: TombstoneLoopOrigin,
        prior_potential: TechnicalLyapunovPotential,
        candidate_potential: TechnicalLyapunovPotential,
        candidate_signature_sha256: str,
        active_tombstone_signatures: frozenset[str],
        c_fuel_remaining: int,
    ) -> LyapunovTransitionDecision:
        """Evaluate strict lexicographical descent, tombstone exclusion, and bounded fuel."""
        if not isinstance(loop_origin, TombstoneLoopOrigin):
            raise ValueError("INVALID_TOMBSTONE_LOOP_ORIGIN")
        if not isinstance(prior_potential, TechnicalLyapunovPotential):
            raise ValueError("INVALID_PRIOR_LYAPUNOV_POTENTIAL")
        if not isinstance(candidate_potential, TechnicalLyapunovPotential):
            raise ValueError("INVALID_CANDIDATE_LYAPUNOV_POTENTIAL")

        clean_sig = _require_hex64("candidate_signature_sha256", candidate_signature_sha256)
        fuel = _require_strict_non_negative_int("c_fuel_remaining", c_fuel_remaining)
        max_fuel = cls.max_fuel_for_origin(loop_origin)
        if fuel > max_fuel:
            raise ValueError(f"LYAPUNOV_FUEL_EXCEEDS_ORIGIN_MAX:{loop_origin.value}:{fuel}>{max_fuel}")

        normalized_tombstones = frozenset(sig.strip().lower() for sig in active_tombstone_signatures)
        already_tombstoned = clean_sig in normalized_tombstones
        strict_descent = candidate_potential.strictly_descends_from(prior_potential)

        if already_tombstoned:
            return LyapunovTransitionDecision(
                admitted=False,
                loop_origin=loop_origin,
                c_fuel_remaining_after=fuel,
                strict_potential_descent=strict_descent,
                candidate_already_tombstoned=True,
                escalate_to_pareto_assist=(fuel == 0),
                rejection_reason="CANDIDATE_ALREADY_TOMBSTONED",
                prior_potential=prior_potential,
                candidate_potential=candidate_potential,
                candidate_signature_sha256=clean_sig,
            )

        if fuel == 0:
            return LyapunovTransitionDecision(
                admitted=False,
                loop_origin=loop_origin,
                c_fuel_remaining_after=0,
                strict_potential_descent=strict_descent,
                candidate_already_tombstoned=False,
                escalate_to_pareto_assist=True,
                rejection_reason="REENTRY_FUEL_EXHAUSTED",
                prior_potential=prior_potential,
                candidate_potential=candidate_potential,
                candidate_signature_sha256=clean_sig,
            )

        if not strict_descent:
            return LyapunovTransitionDecision(
                admitted=False,
                loop_origin=loop_origin,
                c_fuel_remaining_after=fuel,
                strict_potential_descent=False,
                candidate_already_tombstoned=False,
                escalate_to_pareto_assist=True,
                rejection_reason="LYAPUNOV_NON_STRICT_DESCENT",
                prior_potential=prior_potential,
                candidate_potential=candidate_potential,
                candidate_signature_sha256=clean_sig,
            )

        return LyapunovTransitionDecision(
            admitted=True,
            loop_origin=loop_origin,
            c_fuel_remaining_after=fuel - 1,
            strict_potential_descent=True,
            candidate_already_tombstoned=False,
            escalate_to_pareto_assist=False,
            rejection_reason=None,
            prior_potential=prior_potential,
            candidate_potential=candidate_potential,
            candidate_signature_sha256=clean_sig,
        )

    @staticmethod
    def should_trigger_generation_rollover(
        *,
        current_generation_event_count: int,
        macro_pivot_requested: bool = False,
    ) -> bool:
        """Return True when the active saga generation reaches 200 events or a macro pivot."""
        count = _require_strict_non_negative_int(
            "current_generation_event_count", current_generation_event_count
        )
        if count >= MAX_EVENTS_PER_SAGA_GENERATION:
            return True
        return bool(macro_pivot_requested and count > 0)

    @staticmethod
    def build_rollover_signable_envelope(
        *,
        prior_generation: int,
        next_generation: int,
        closed_event_count: int,
        event_archive_blob_uri: str,
        event_archive_sha256: str,
        state_snapshot_sha256: str,
        last_processed_signal_seq: int,
    ) -> bytes:
        """Serialize deterministic RFC-8785 JCS rollover payload bytes for WORM hash chaining."""
        payload = {
            "closed_event_count": _require_strict_non_negative_int(
                "closed_event_count", closed_event_count
            ),
            "entry_kind": _ROLLOVER_ENTRY_KIND,
            "event_archive_blob_uri": event_archive_blob_uri,
            "event_archive_sha256": _require_hex64("event_archive_sha256", event_archive_sha256),
            "last_processed_signal_seq": _require_strict_non_negative_int(
                "last_processed_signal_seq", last_processed_signal_seq
            ),
            "next_generation": _require_strict_non_negative_int("next_generation", next_generation),
            "prior_generation": _require_strict_non_negative_int(
                "prior_generation", prior_generation
            ),
            "state_snapshot_sha256": _require_hex64(
                "state_snapshot_sha256", state_snapshot_sha256
            ),
        }
        return canonicalize_jcs_bytes(payload)

    @classmethod
    def create_rollover_receipt(
        cls,
        *,
        tenant_id: UUID | None,
        quote_case_uuid: UUID,
        prior_generation: int,
        closed_event_count: int,
        event_archive_sha256: str,
        state_snapshot_sha256: str,
        prior_generation_chain_sha256: str,
        last_processed_signal_seq: int,
        notary_ed25519_sig_hex: str,
    ) -> SagaGenerationRolloverReceipt:
        """Build a hash-chained 200-event Continue-As-New WORM rollover receipt."""
        clean_prior_gen = _require_strict_non_negative_int("prior_generation", prior_generation)
        if clean_prior_gen < 1:
            raise ValueError("SAGA_GENERATION_MUST_START_AT_ONE")
        next_gen = clean_prior_gen + 1

        clean_closed_count = _require_strict_non_negative_int(
            "closed_event_count", closed_event_count
        )
        if not (1 <= clean_closed_count <= MAX_EVENTS_PER_SAGA_GENERATION):
            raise ValueError("SAGA_GENERATION_EVENT_COUNT_OUT_OF_RANGE")

        clean_signal_seq = _require_strict_non_negative_int(
            "last_processed_signal_seq", last_processed_signal_seq
        )
        clean_archive_sha = _require_hex64("event_archive_sha256", event_archive_sha256)
        clean_snapshot_sha = _require_hex64("state_snapshot_sha256", state_snapshot_sha256)
        clean_prev_chain_sha = _require_hex64(
            "prior_generation_chain_sha256", prior_generation_chain_sha256
        )
        clean_sig_hex = _require_non_forged_ed25519_sig_hex(notary_ed25519_sig_hex)

        archive_blob_uri = build_saga_generation_archive_blob_uri(
            tenant_id=tenant_id,
            quote_case_uuid=quote_case_uuid,
            archive_sha256=clean_archive_sha,
        )
        signable_bytes = cls.build_rollover_signable_envelope(
            prior_generation=clean_prior_gen,
            next_generation=next_gen,
            closed_event_count=clean_closed_count,
            event_archive_blob_uri=archive_blob_uri,
            event_archive_sha256=clean_archive_sha,
            state_snapshot_sha256=clean_snapshot_sha,
            last_processed_signal_seq=clean_signal_seq,
        )
        next_chain_sha = compute_worm_row_chain_sha256(
            prev_chain_sha256=clean_prev_chain_sha,
            signable_envelope_bytes=signable_bytes,
            notary_ed25519_sig_hex=clean_sig_hex,
        )
        return SagaGenerationRolloverReceipt(
            prior_generation=clean_prior_gen,
            next_generation=next_gen,
            closed_event_count=clean_closed_count,
            event_archive_blob_uri=archive_blob_uri,
            event_archive_sha256=clean_archive_sha,
            state_snapshot_sha256=clean_snapshot_sha,
            prior_generation_chain_sha256=clean_prev_chain_sha,
            next_generation_chain_sha256=next_chain_sha,
            last_processed_signal_seq=clean_signal_seq,
        )

    @classmethod
    def verify_rollover_receipt_chain(
        cls,
        *,
        receipt: SagaGenerationRolloverReceipt,
        notary_ed25519_sig_hex: str,
    ) -> bool:
        """Verify cryptographic chain continuity of a SagaGenerationRolloverReceipt."""
        clean_sig_hex = _require_non_forged_ed25519_sig_hex(notary_ed25519_sig_hex)
        signable_bytes = cls.build_rollover_signable_envelope(
            prior_generation=receipt.prior_generation,
            next_generation=receipt.next_generation,
            closed_event_count=receipt.closed_event_count,
            event_archive_blob_uri=receipt.event_archive_blob_uri,
            event_archive_sha256=receipt.event_archive_sha256,
            state_snapshot_sha256=receipt.state_snapshot_sha256,
            last_processed_signal_seq=receipt.last_processed_signal_seq,
        )
        expected_next = compute_worm_row_chain_sha256(
            prev_chain_sha256=receipt.prior_generation_chain_sha256,
            signable_envelope_bytes=signable_bytes,
            notary_ed25519_sig_hex=clean_sig_hex,
        )
        return expected_next == receipt.next_generation_chain_sha256


__all__: tuple[str, ...] = (
    "LyapunovTransitionDecision",
    "TechnicalLyapunovGovernor",
)
