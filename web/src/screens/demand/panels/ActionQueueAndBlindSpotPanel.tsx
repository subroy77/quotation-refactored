/**
 * Leaf Panel #3 — Prioritized Engineer Assist Queue & Blind-Spot Radar
 * (`web/src/screens/demand/panels/ActionQueueAndBlindSpotPanel.tsx`, `<= 340` LOC).
 *
 * Transitively prop-pure (`bw03`): 0 api/ imports, 0 raw network calls.
 */

import { useState } from "preact/hooks";
import type {
  BlindSpotRadarItemDto,
  EngineerAssistPromptCardDto,
  SpatialEvidenceCitationDto,
} from "../../../types/demandGlassbox";
import { findWall1CurrencyViolation } from "../../../types/demandGlassbox";

export interface ActionQueueAndBlindSpotPanelProps {
  readonly assistCards: readonly EngineerAssistPromptCardDto[];
  readonly blindSpots: readonly BlindSpotRadarItemDto[];
  readonly busy: boolean;
  readonly onResolveAssistCard: (
    promptId: string,
    selectedChoice: string,
    note: string
  ) => void;
  readonly onPromoteToBuyerRfi: (promptId: string, note: string) => void;
  readonly onJumpToCitation: (citation: SpatialEvidenceCitationDto) => void;
}

export function ActionQueueAndBlindSpotPanel(props: ActionQueueAndBlindSpotPanelProps) {
  const {
    assistCards,
    blindSpots,
    busy,
    onResolveAssistCard,
    onPromoteToBuyerRfi,
    onJumpToCitation,
  } = props;

  const [selectedByPrompt, setSelectedByPrompt] = useState<Record<string, string>>({});
  const [noteByPrompt, setNoteByPrompt] = useState<Record<string, string>>({});
  const [wall1ErrByPrompt, setWall1ErrByPrompt] = useState<Record<string, string | null>>({});

  function handleResolve(card: EngineerAssistPromptCardDto): void {
    const choice = selectedByPrompt[card.prompt_id] ?? card.candidate_choices[0] ?? "";
    const note = (noteByPrompt[card.prompt_id] ?? "").trim();
    const leak = findWall1CurrencyViolation(`${choice} ${note}`);
    if (leak) {
      setWall1ErrByPrompt((prev) => ({
        ...prev,
        [card.prompt_id]: `Wall 1 blocked currency token "${leak}".`,
      }));
      return;
    }
    setWall1ErrByPrompt((prev) => ({ ...prev, [card.prompt_id]: null }));
    onResolveAssistCard(card.prompt_id, choice, note);
  }

  function handlePromoteRfi(card: EngineerAssistPromptCardDto): void {
    const note = (noteByPrompt[card.prompt_id] ?? "").trim();
    const leak = findWall1CurrencyViolation(note);
    if (leak) {
      setWall1ErrByPrompt((prev) => ({
        ...prev,
        [card.prompt_id]: `Wall 1 blocked currency token "${leak}" in RFI note.`,
      }));
      return;
    }
    setWall1ErrByPrompt((prev) => ({ ...prev, [card.prompt_id]: null }));
    onPromoteToBuyerRfi(card.prompt_id, note);
  }

  return (
    <section
      class="ap-card"
      data-testid="action-queue-and-blindspot-panel"
      style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: "14px" }}
    >
      <div>
        <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
          Prioritized Engineer Assist Queue ({assistCards.length}) &amp; Blind-Spot Radar ({blindSpots.length})
        </h3>
        <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
          Wall 3 (Zero Silent Guessing): resolve high-leverage technical decisions or route gaps to Buyer RFI.
        </div>
      </div>

      {assistCards.length === 0 ? (
        <div
          style={{
            padding: "12px 14px",
            borderRadius: "10px",
            background: "#E8F8EE",
            color: "#15803D",
            fontSize: "12.5px",
            fontWeight: 500,
          }}
        >
          0 blocking assist cards remaining — all active spec groups are deterministic.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
          {assistCards.map((card) => {
            const currentChoice = selectedByPrompt[card.prompt_id] ?? card.candidate_choices[0] ?? "";
            const currentNote = noteByPrompt[card.prompt_id] ?? "";
            const cardErr = wall1ErrByPrompt[card.prompt_id] ?? null;
            return (
              <div
                key={card.prompt_id}
                style={{
                  padding: "12px 14px",
                  borderRadius: "11px",
                  background: card.is_safety_or_conflict_blocker ? "#FEF2F2" : "#FFFBEB",
                  border: `1px solid ${card.is_safety_or_conflict_blocker ? "rgba(215,0,21,0.25)" : "#FDE68A"}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: "8px",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "13px", color: "#1D1D1F" }}>
                    {card.question_headline}
                  </strong>
                  <span style={{ fontSize: "11px", fontWeight: 600, color: "#92400E" }}>
                    {card.reason_kind} · Unblocks {card.unblocking_tag_count} tag(s) ({card.affected_tag_numbers.slice(0, 4).join(", ")})
                  </span>
                </div>
                <div style={{ fontSize: "12px", color: "#424245" }}>{card.engineering_context}</div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center" }}>
                  {card.candidate_choices.length > 0 && (
                    <select
                      aria-label={`Resolution choice for ${card.question_headline}`}
                      class="ap-select"
                      value={currentChoice}
                      disabled={busy}
                      onChange={(e) =>
                        setSelectedByPrompt((prev) => ({
                          ...prev,
                          [card.prompt_id]: (e.target as HTMLSelectElement).value,
                        }))
                      }
                    >
                      {card.candidate_choices.map((ch) => (
                        <option key={ch} value={ch}>
                          {ch}
                        </option>
                      ))}
                    </select>
                  )}
                  <input
                    type="text"
                    class="ap-input"
                    placeholder="Technical justification note…"
                    value={currentNote}
                    disabled={busy}
                    onInput={(e) =>
                      setNoteByPrompt((prev) => ({
                        ...prev,
                        [card.prompt_id]: (e.target as HTMLInputElement).value,
                      }))
                    }
                    style={{ flex: "1 1 200px", fontSize: "12px" }}
                  />
                  <button
                    type="button"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    disabled={busy}
                    onClick={() => handleResolve(card)}
                  >
                    Resolve
                  </button>
                  {card.allow_promote_to_buyer_rfi && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busy}
                      onClick={() => handlePromoteRfi(card)}
                    >
                      Promote to Buyer RFI
                    </button>
                  )}
                </div>
                {card.citations.length > 0 && (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
                    {card.citations.map((cit, idx) => (
                      <button
                        key={`${card.prompt_id}-cit-${idx}`}
                        type="button"
                        class="ap-btn ap-btn-ghost ap-btn-sm"
                        onClick={() => onJumpToCitation(cit)}
                      >
                        Jump: {cit.document_label} p.{cit.page_number}
                      </button>
                    ))}
                  </div>
                )}
                {cardErr && (
                  <div role="alert" style={{ fontSize: "11.5px", color: "#D70015", fontWeight: 600 }}>
                    {cardErr}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {blindSpots.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          <div style={{ fontSize: "12px", fontWeight: 600, color: "#424245" }}>
            Blind-Spot Radar Alerts ({blindSpots.length})
          </div>
          {blindSpots.map((spot, idx) => {
            const isHigh = spot.severity === "HIGH" || Boolean(spot.blocks_frozen_issuance);
            return (
              <div
                key={`${spot.probe_code}-${idx}`}
                style={{
                  padding: "10px 12px",
                  borderRadius: "10px",
                  background: isHigh ? "#FEF2F2" : "#F5F5F7",
                  border: `1px solid ${isHigh ? "rgba(215,0,21,0.22)" : "rgba(0,0,0,0.08)"}`,
                  fontSize: "12px",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                  <strong>
                    [{spot.severity}] {spot.headline}
                  </strong>
                  <code>{spot.probe_code}</code>
                </div>
                <div style={{ marginTop: "4px", color: "#424245" }}>{spot.detail}</div>
                {spot.citations.length > 0 && (
                  <div style={{ marginTop: "6px", display: "flex", gap: "6px", flexWrap: "wrap" }}>
                    {spot.citations.map((cit, cIdx) => (
                      <button
                        key={`${spot.probe_code}-cit-${cIdx}`}
                        type="button"
                        class="ap-btn ap-btn-ghost ap-btn-sm"
                        onClick={() => onJumpToCitation(cit)}
                      >
                        Source: {cit.document_label} p.{cit.page_number}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
