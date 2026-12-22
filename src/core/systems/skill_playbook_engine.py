"""Ring 1 Stateless Hoare Skill Playbook Engine & Linker Gate `Check C11` (`Q-SS-39`).

Pure Python stdlib symbolic verifier (`0` SDKs, `0` floats, `0` tenant proper nouns);
verifies progressively disclosed `ContractedSkillPlaybook` budgets (`<= 100 / <= 1200 / <= 400` tokens)
and `Check C11` `c5_skill_subtyping_closed`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import json
import re

from src.core.shared_kernel.supply.supply_linker_diagnostic_contracts import SupplyPlaybookDomainScope

MAX_HEADER_MANIFEST_TOKENS: int = 100
MAX_BODY_PROCEDURE_TOKENS: int = 1200
MAX_APPENDIX_SLICE_TOKENS: int = 400
MAX_SKILL_REASONING_CYCLES: int = 3

# Backwards-compatible budget constants
MAX_STAGE1_MANIFEST_TOKENS: int = MAX_HEADER_MANIFEST_TOKENS
MAX_STAGE2_SOP_TOKENS: int = MAX_BODY_PROCEDURE_TOKENS
MAX_STAGE3_REFERENCE_SLICE_TOKENS: int = MAX_APPENDIX_SLICE_TOKENS

ALLOWED_GUILD_CELL_CODES: frozenset[str] = frozenset(
    scope.value for scope in SupplyPlaybookDomainScope
)
ALLOWED_CAPABILITY_PORT_PREFIXES: tuple[str, ...] = (
    "read_",
    "propose_",
    "query_",
    "inspect_",
)
FORBIDDEN_MUTATING_PORT_SUBSTRINGS: tuple[str, ...] = (
    "write_",
    "commit_",
    "seal_",
    "delete_",
    "drop_",
    "exec_",
    "shell_",
    "eval_",
    "http_",
    "network_",
    "sql_",
)
_SKILL_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,78}$")
_REF_REL_PATH_RE = re.compile(r"^REFERENCES/[A-Za-z0-9][A-Za-z0-9._-]{0,96}\.md$")


class SkillPlaybookVerificationError(ValueError):
    """Raised when a candidate `ContractedSkillPlaybook` violates `Q-SS-39` / `Check C11` invariants."""


def estimate_deterministic_subword_tokens(text: str) -> int:
    """Deterministic conservative BPE upper-bound estimator (`~1.33` subwords/word + punctuation)."""
    cleaned = (text or "").strip()
    if not cleaned:
        return 0
    word_like = re.findall(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]", cleaned)
    return max(1, (len(word_like) * 4 + 2) // 3)


@dataclass(frozen=True, slots=True)
class SkillReferenceSlice:
    """On-demand `REFERENCES/*.md` appendix slice (`<= 400` tokens, `[bbox]`-cited)."""

    reference_rel_path: str
    slice_markdown: str
    provenance_anchor_id: str

    @property
    def slice_tokens(self) -> int:
        return estimate_deterministic_subword_tokens(self.slice_markdown)

    @property
    def slice_sha256(self) -> str:
        payload = {
            "reference_rel_path": self.reference_rel_path,
            "slice_markdown": self.slice_markdown,
            "provenance_anchor_id": self.provenance_anchor_id,
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {
            "reference_rel_path": self.reference_rel_path,
            "slice_markdown": self.slice_markdown,
            "slice_tokens": self.slice_tokens,
            "provenance_anchor_id": self.provenance_anchor_id,
            "slice_sha256": self.slice_sha256,
        }


@dataclass(frozen=True, slots=True, init=False)
class ContractedSkillPlaybook:
    """3-stage Hoare-contracted `theta_skills` playbook (`Law CG-S2` / `Q-SS-39`)."""

    skill_slug: str
    display_title: str
    target_guild_cell: str
    applicable_family_codes: tuple[str, ...]
    header_manifest_summary: str
    body_procedure_markdown: str
    allowed_capability_ports: tuple[str, ...]
    precondition_predicates: tuple[str, ...]
    guaranteed_output_slots: tuple[str, ...]
    invoked_child_skill_slugs: tuple[str, ...]
    reference_slices: tuple[SkillReferenceSlice, ...]
    max_reasoning_cycles: int
    allow_live_self_mutation: bool
    provenance_anchor_ids: tuple[str, ...]

    def __init__(
        self,
        skill_slug: str,
        display_title: str,
        target_guild_cell: str,
        applicable_family_codes: Sequence[str],
        header_manifest_summary: str | None = None,
        body_procedure_markdown: str | None = None,
        allowed_capability_ports: Sequence[str] = (),
        precondition_predicates: Sequence[str] = (),
        guaranteed_output_slots: Sequence[str] = (),
        invoked_child_skill_slugs: Sequence[str] = (),
        reference_slices: Sequence[SkillReferenceSlice] = (),
        max_reasoning_cycles: int = 2,
        allow_live_self_mutation: bool = False,
        provenance_anchor_ids: Sequence[str] = (),
        *,
        stage1_manifest_summary: str | None = None,
        stage2_hoare_sop_markdown: str | None = None,
    ) -> None:
        eff_header = header_manifest_summary if header_manifest_summary is not None else (stage1_manifest_summary or "")
        eff_body = body_procedure_markdown if body_procedure_markdown is not None else (stage2_hoare_sop_markdown or "")
        object.__setattr__(self, "skill_slug", skill_slug)
        object.__setattr__(self, "display_title", display_title)
        object.__setattr__(self, "target_guild_cell", target_guild_cell)
        object.__setattr__(self, "applicable_family_codes", tuple(applicable_family_codes))
        object.__setattr__(self, "header_manifest_summary", eff_header)
        object.__setattr__(self, "body_procedure_markdown", eff_body)
        object.__setattr__(self, "allowed_capability_ports", tuple(allowed_capability_ports))
        object.__setattr__(self, "precondition_predicates", tuple(precondition_predicates))
        object.__setattr__(self, "guaranteed_output_slots", tuple(guaranteed_output_slots))
        object.__setattr__(self, "invoked_child_skill_slugs", tuple(invoked_child_skill_slugs))
        object.__setattr__(self, "reference_slices", tuple(reference_slices))
        object.__setattr__(self, "max_reasoning_cycles", max_reasoning_cycles)
        object.__setattr__(self, "allow_live_self_mutation", allow_live_self_mutation)
        object.__setattr__(self, "provenance_anchor_ids", tuple(provenance_anchor_ids))

    @property
    def header_manifest_tokens(self) -> int:
        return estimate_deterministic_subword_tokens(self.header_manifest_summary)

    @property
    def body_procedure_tokens(self) -> int:
        return estimate_deterministic_subword_tokens(self.body_procedure_markdown)

    @property
    def playbook_sha256(self) -> str:
        envelope = {
            "skill_slug": self.skill_slug,
            "display_title": self.display_title,
            "target_guild_cell": self.target_guild_cell,
            "applicable_family_codes": list(self.applicable_family_codes),
            "stage1_manifest_summary": self.header_manifest_summary,
            "stage2_hoare_sop_markdown": self.body_procedure_markdown,
            "allowed_capability_ports": list(self.allowed_capability_ports),
            "precondition_predicates": list(self.precondition_predicates),
            "guaranteed_output_slots": list(self.guaranteed_output_slots),
            "invoked_child_skill_slugs": list(self.invoked_child_skill_slugs),
            "max_reasoning_cycles": self.max_reasoning_cycles,
            "allow_live_self_mutation": self.allow_live_self_mutation,
            "provenance_anchor_ids": list(self.provenance_anchor_ids),
            "reference_slices": [s.to_dict() for s in self.reference_slices],
        }
        raw = json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {
            "skill_slug": self.skill_slug,
            "display_title": self.display_title,
            "target_guild_cell": self.target_guild_cell,
            "applicable_family_codes": list(self.applicable_family_codes),
            "header_manifest_summary": self.header_manifest_summary,
            "header_manifest_tokens": self.header_manifest_tokens,
            "body_procedure_markdown": self.body_procedure_markdown,
            "body_procedure_tokens": self.body_procedure_tokens,
            "stage1_manifest_summary": self.header_manifest_summary,
            "stage1_manifest_tokens": self.header_manifest_tokens,
            "stage2_hoare_sop_markdown": self.body_procedure_markdown,
            "stage2_sop_tokens": self.body_procedure_tokens,
            "allowed_capability_ports": list(self.allowed_capability_ports),
            "precondition_predicates": list(self.precondition_predicates),
            "guaranteed_output_slots": list(self.guaranteed_output_slots),
            "invoked_child_skill_slugs": list(self.invoked_child_skill_slugs),
            "max_reasoning_cycles": self.max_reasoning_cycles,
            "allow_live_self_mutation": self.allow_live_self_mutation,
            "provenance_anchor_ids": list(self.provenance_anchor_ids),
            "reference_slices": [s.to_dict() for s in self.reference_slices],
            "playbook_sha256": self.playbook_sha256,
        }


@dataclass(frozen=True, slots=True)
class CheckC11SkillLinkerReport:
    """Static Hoare Skill Linker Gate `Check C11` (`c5_skill_subtyping_closed`) verification receipt."""

    passed: bool
    c5_skill_subtyping_closed: bool
    verified_playbook_count: int
    total_reference_slice_count: int
    leaf_skills_sha256: str
    diagnostics: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "check_code": "C11",
            "passed": self.passed,
            "c5_skill_subtyping_closed": self.c5_skill_subtyping_closed,
            "verified_playbook_count": self.verified_playbook_count,
            "total_reference_slice_count": self.total_reference_slice_count,
            "leaf_skills_sha256": self.leaf_skills_sha256,
            "diagnostics": list(self.diagnostics),
        }


def _detect_skill_call_cycle(edges: Sequence[tuple[str, str]]) -> bool:
    adj: dict[str, set[str]] = {}
    nodes: set[str] = set()
    for src, dst in edges:
        if src == dst:
            return True
        adj.setdefault(src, set()).add(dst)
        nodes.add(src)
        nodes.add(dst)
    color: dict[str, int] = {n: 0 for n in nodes}

    def _dfs(node: str) -> bool:
        color[node] = 1
        for child in adj.get(node, ()):
            st = color.get(child, 0)
            if st == 1 or (st == 0 and _dfs(child)):
                return True
        color[node] = 2
        return False

    return any(color[n] == 0 and _dfs(n) for n in sorted(nodes))


def verify_check_c11_hoare_skill_subtyping_closure(
    playbooks: Sequence[ContractedSkillPlaybook],
    *,
    known_family_codes: frozenset[str],
    known_slot_ids_by_family: Mapping[str, frozenset[str]] | None = None,
) -> CheckC11SkillLinkerReport:
    """Executes `< 1 ms` static Hoare `Check C11` (`c5_skill_subtyping_closed`) across all playbooks."""
    diags: list[str] = []
    seen_slugs: set[str] = set()
    slug_set = {p.skill_slug.strip() for p in playbooks}
    call_edges: list[tuple[str, str]] = []
    total_refs = 0
    known_fams_up = frozenset(f.strip().upper() for f in known_family_codes)

    for pb in playbooks:
        slug = pb.skill_slug.strip()
        if not _SKILL_SLUG_RE.match(slug):
            diags.append(f"C11_INVALID_SKILL_SLUG:{slug!r}")
        if slug in seen_slugs:
            diags.append(f"C11_DUPLICATE_SKILL_SLUG:{slug}")
        seen_slugs.add(slug)

        if pb.target_guild_cell not in ALLOWED_GUILD_CELL_CODES:
            diags.append(f"C11_INVALID_GUILD_CELL:{slug}:{pb.target_guild_cell}")

        if pb.allow_live_self_mutation:
            diags.append(f"C11_LIVE_SELF_MUTATION_FORBIDDEN:{slug}")
        if pb.max_reasoning_cycles < 1 or pb.max_reasoning_cycles > MAX_SKILL_REASONING_CYCLES:
            diags.append(
                f"C11_MAX_CYCLES_EXCEEDED:{slug}:max_reasoning_cycles={pb.max_reasoning_cycles} "
                f"(allowed 1..{MAX_SKILL_REASONING_CYCLES})"
            )

        t_header = pb.header_manifest_tokens
        if t_header < 1 or t_header > MAX_HEADER_MANIFEST_TOKENS:
            diags.append(f"C11_STAGE1_TOKEN_BUDGET_VIOLATION:{slug}:{t_header}>{MAX_HEADER_MANIFEST_TOKENS}")
        t_body = pb.body_procedure_tokens
        if t_body < 1 or t_body > MAX_BODY_PROCEDURE_TOKENS:
            diags.append(f"C11_STAGE2_TOKEN_BUDGET_VIOLATION:{slug}:{t_body}>{MAX_BODY_PROCEDURE_TOKENS}")

        if not pb.allowed_capability_ports:
            diags.append(f"C11_EMPTY_CAPABILITY_PORTS:{slug}")
        for port_name in pb.allowed_capability_ports:
            p_clean = port_name.strip().lower()
            if any(bad in p_clean for bad in FORBIDDEN_MUTATING_PORT_SUBSTRINGS) or not p_clean.startswith(
                ALLOWED_CAPABILITY_PORT_PREFIXES
            ):
                diags.append(f"C11_FORBIDDEN_MUTATING_OR_EXTERNAL_PORT:{slug}:{port_name}")

        for fam in pb.applicable_family_codes:
            fam_u = fam.strip().upper()
            if fam_u != "*" and known_fams_up and fam_u not in known_fams_up:
                diags.append(f"C11_UNKNOWN_APPLICABLE_FAMILY:{slug}:{fam_u}")
            if known_slot_ids_by_family is not None and fam_u in known_slot_ids_by_family:
                valid_slots = known_slot_ids_by_family[fam_u]
                for out_slot in pb.guaranteed_output_slots:
                    if out_slot not in valid_slots:
                        diags.append(f"C11_SLOT_SUBTYPING_MISMATCH:{slug}:{fam_u}.{out_slot}")

        if not pb.provenance_anchor_ids or any(not a.strip() for a in pb.provenance_anchor_ids):
            diags.append(f"C11_MISSING_BBOX_PROVENANCE:{slug}")

        for child_slug in pb.invoked_child_skill_slugs:
            c_clean = child_slug.strip()
            if c_clean not in slug_set:
                diags.append(f"C11_DANGLING_CHILD_SKILL_CALL:{slug}->{c_clean}")
            call_edges.append((slug, c_clean))

        seen_ref_paths: set[str] = set()
        for ref_slice in pb.reference_slices:
            total_refs += 1
            if not _REF_REL_PATH_RE.match(ref_slice.reference_rel_path):
                diags.append(f"C11_INVALID_REFERENCE_PATH:{slug}:{ref_slice.reference_rel_path}")
            if ref_slice.reference_rel_path in seen_ref_paths:
                diags.append(f"C11_DUPLICATE_REFERENCE_PATH:{slug}:{ref_slice.reference_rel_path}")
            seen_ref_paths.add(ref_slice.reference_rel_path)
            r_tok = ref_slice.slice_tokens
            if r_tok < 1 or r_tok > MAX_APPENDIX_SLICE_TOKENS:
                diags.append(
                    f"C11_STAGE3_REF_TOKEN_BUDGET_VIOLATION:{slug}:{ref_slice.reference_rel_path}:{r_tok}>{MAX_APPENDIX_SLICE_TOKENS}"
                )
            if not ref_slice.provenance_anchor_id.strip():
                diags.append(f"C11_MISSING_REF_SLICE_PROVENANCE:{slug}:{ref_slice.reference_rel_path}")

    if _detect_skill_call_cycle(call_edges):
        diags.append("C11_SKILL_CALL_GRAPH_CYCLE_DETECTED")

    ordered_hashes = [
        {"skill_slug": p.skill_slug, "playbook_sha256": p.playbook_sha256}
        for p in sorted(playbooks, key=lambda x: x.skill_slug)
    ]
    leaf_sha = hashlib.sha256(
        json.dumps({"skills": ordered_hashes}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    passed = len(diags) == 0
    return CheckC11SkillLinkerReport(
        passed=passed,
        c5_skill_subtyping_closed=passed,
        verified_playbook_count=len(playbooks),
        total_reference_slice_count=total_refs,
        leaf_skills_sha256=leaf_sha,
        diagnostics=tuple(diags),
    )


def render_cartridge_skill_archive_entries(
    playbooks: Sequence[ContractedSkillPlaybook],
) -> dict[str, bytes]:
    """Serializes verified `ContractedSkillPlaybook` items into `.tar.zst` `skills/<slug>/SKILL.md` + `REFERENCES/*.md`."""
    entries: dict[str, bytes] = {}
    for pb in sorted(playbooks, key=lambda x: x.skill_slug):
        frontmatter = (
            "---\n"
            f"name: {pb.skill_slug}\n"
            f"title: {json.dumps(pb.display_title, ensure_ascii=False)}\n"
            f"guild_cell: {pb.target_guild_cell}\n"
            f"max_cycles: {pb.max_reasoning_cycles}\n"
            f"allowed_ports: {json.dumps(list(pb.allowed_capability_ports))}\n"
            f"guaranteed_slots: {json.dumps(list(pb.guaranteed_output_slots))}\n"
            f"provenance_anchors: {json.dumps(list(pb.provenance_anchor_ids))}\n"
            f"manifest_summary: {json.dumps(pb.header_manifest_summary, ensure_ascii=False)}\n"
            "---\n\n"
            f"{pb.body_procedure_markdown.strip()}\n"
        )
        entries[f"skills/{pb.skill_slug}/SKILL.md"] = frontmatter.encode("utf-8")
        for ref in pb.reference_slices:
            entries[f"skills/{pb.skill_slug}/{ref.reference_rel_path}"] = (
                ref.slice_markdown.strip() + "\n"
            ).encode("utf-8")
    return entries
