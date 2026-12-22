/**
 * Shared `<ConfigurationAndPhysicsWorkbench>` Kernel (`web/src/components/ConfigurationAndPhysicsWorkbench.tsx` — `Q-SS-24 / Q-SS-27 / Q-SS-28`).
 *
 * Powers:
 * 1. `Mode 5C` Full-Screen Catalog Reference & Manual Configuration Desk (`screen-5c-reference-desk`)
 * 2. `Cmd+K / Ctrl+K` Global Slide-Over Quick Reference Drawer
 * 3. `Screen 2` Engineering Quote Configuration Cockpit
 *
 * Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  fetchActiveReferencePackWithEtag,
  postBuildReferenceSnippet,
  postCreateManualDraftFromReference,
  postSolveReferenceDesk,
  postSubmitCatalogFeedbackNote,
} from "../api/studioApi";
import { reportUiDiagnosticError } from "../state/coldWakeStore";
import type {
  ActiveReferencePackResponseDto,
  PersonaLensSelection,
  ReferenceDeskSolveResponseDto,
} from "../types/api";
import { AlertIcon, CheckCircleIcon, SearchIcon } from "./AppleIcons";

export interface ConfigurationAndPhysicsWorkbenchProps {
  personaLens: PersonaLensSelection;
  surfaceMode: "FULL_DESK_5C" | "CMD_K_DRAWER" | "SCREEN_2_EMBED";
  canSubmitFeedback: boolean;
  onDraftCreatedNavigateToScreen2?: (draftQuoteId: string) => void;
}

export function ConfigurationAndPhysicsWorkbench(props: ConfigurationAndPhysicsWorkbenchProps) {
  const { personaLens, surfaceMode, canSubmitFeedback, onDraftCreatedNavigateToScreen2 } = props;

  const [packState, setPackState] = useState<ActiveReferencePackResponseDto | null>(null);
  const [packHttpStatus, setPackHttpStatus] = useState<200 | 304>(200);
  const [query, setQuery] = useState<string>("");
  const [modeStrictRfq, setModeStrictRfq] = useState<boolean>(true);
  const [marketChannelCode, setMarketChannelCode] = useState<"DOMESTIC_INDIA" | "EXPORT_OVERSEAS" | "PARTNER_GMI">("DOMESTIC_INDIA");
  const [epcScopePill, setEpcScopePill] = useState<"STANDARD" | "EIL" | "TOYO" | "IOCL_HALDIA">("STANDARD");
  const [brownfieldIntent, setBrownfieldIntent] = useState<
    "FULL_INSTRUMENT_REPLACEMENT" | "EXACT_1_TO_1_DROP_IN_ONLY" | "CONSUMABLE_SUBKIT_SPARE_ONLY"
  >("FULL_INSTRUMENT_REPLACEMENT");
  const [hazardousArea, setHazardousArea] = useState<boolean>(false);
  const [steamOrBoiler, setSteamOrBoiler] = useState<boolean>(false);
  const [disclosureDepth, setDisclosureDepth] = useState<"L0" | "L1" | "L2">("L1");

  const [solveResult, setSolveResult] = useState<ReferenceDeskSolveResponseDto | null>(null);
  const [solving, setSolving] = useState<boolean>(false);
  const [cartItems, setCartItems] = useState<Array<{ tag: string; modelCode: string; familyCode: string; verdict: string }>>([]);
  const [copiedSnippet, setCopiedSnippet] = useState<string | null>(null);
  const [feedbackOpen, setFeedbackOpen] = useState<boolean>(false);
  const [feedbackKind, setFeedbackKind] = useState<string>("SUGGEST_BUYER_SYNONYM");
  const [feedbackNote, setFeedbackNote] = useState<string>("");
  const [statusToast, setStatusToast] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchActiveReferencePackWithEtag(personaLens)
      .then((res) => {
        if (active) {
          setPackState(res.data);
          setPackHttpStatus(res.httpStatus);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setErrorMsg(err instanceof Error ? err.message : String(err));
        }
      });
    return () => {
      active = false;
    };
  }, [personaLens]);

  // Every toggle change starts a new solve. Only the newest one may update the screen, so the
  // result shown always matches the toggles shown.
  const solveRequestSeqRef = useRef(0);

  async function runSolve(overrideQuery?: string): Promise<void> {
    const qEff = (overrideQuery ?? query).trim();
    if (!qEff) {
      return;
    }
    const requestSeq = ++solveRequestSeqRef.current;
    setSolving(true);
    setErrorMsg(null);
    setCopiedSnippet(null);
    try {
      const consultantCode = epcScopePill === "EIL" || epcScopePill === "TOYO" ? epcScopePill : null;
      const buyerAccountCode = epcScopePill === "IOCL_HALDIA" ? "IOCL_HALDIA" : null;
      const res = await postSolveReferenceDesk(personaLens, {
        query: qEff,
        modeStrictRfq,
        marketChannelCode,
        consultantCode,
        buyerAccountCode,
        brownfieldIntent,
        hazardousArea,
        steamOrBoiler,
      });
      if (requestSeq !== solveRequestSeqRef.current) {
        return;
      }
      setSolveResult(res);
    } catch (err) {
      if (requestSeq !== solveRequestSeqRef.current) {
        return;
      }
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      if (requestSeq === solveRequestSeqRef.current) {
        setSolving(false);
      }
    }
  }

  useEffect(() => {
    void runSolve();
  }, [personaLens, modeStrictRfq, marketChannelCode, epcScopePill, brownfieldIntent, hazardousArea, steamOrBoiler]);

  async function handleCopyReferenceNote(): Promise<void> {
    if (!solveResult) {
      return;
    }
    setErrorMsg(null);
    try {
      const res = await postBuildReferenceSnippet(personaLens, {
        verdictLevel: solveResult.verdict_level,
        solvedModelSummary: `${solveResult.chosen_family_code}: ${solveResult.solved_model_code}`,
        citedBrochurePages: solveResult.cited_brochure_pages,
      });
      setCopiedSnippet(res.snippet);
      if (typeof navigator !== "undefined" && navigator.clipboard) {
        await navigator.clipboard.writeText(res.snippet).catch((clipErr: unknown) => {
          reportUiDiagnosticError("referenceSnippetClipboard", clipErr, { quietConsoleOnly: true });
        });
      }
      setStatusToast("Copied non-binding watermarked reference note (Wall 1 & Shadow-Offer WORM safe).");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    }
  }

  function handleAddToScratchpadCart(): void {
    if (
      !solveResult ||
      solveResult.verdict_level === "RED_VETO" ||
      solveResult.verdict_level === "CALIBRATED_AMBER_ABSTAIN"
    ) {
      return;
    }
    const nextTag = `LT-${101 + cartItems.length}`;
    setCartItems((prev) => [
      ...prev,
      {
        tag: nextTag,
        modelCode: solveResult.solved_model_code,
        familyCode: solveResult.chosen_family_code,
        verdict: solveResult.verdict_level,
      },
    ]);
    setStatusToast(`Added ${nextTag} (${solveResult.solved_model_code}) to Scratchpad Cart.`);
  }

  async function handleBridgeCartToScreen2(): Promise<void> {
    if (cartItems.length === 0) {
      return;
    }
    setErrorMsg(null);
    try {
      const res = await postCreateManualDraftFromReference(personaLens, {
        lineItems: cartItems,
        marketChannelCode,
      });
      setCartItems([]);
      setStatusToast(
        `Created Official Stage S6 Draft Quote ${res.draft.root_enquiry_id} (rev ${res.draft.revision_seq}) at ₹0 LLM!`
      );
      onDraftCreatedNavigateToScreen2?.(res.draft.draft_quote_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleSubmitFeedback(): Promise<void> {
    if (!solveResult || feedbackNote.trim().length < 4) {
      return;
    }
    setErrorMsg(null);
    try {
      await postSubmitCatalogFeedbackNote(personaLens, {
        familyCode: solveResult.chosen_family_code,
        feedbackKind,
        noteSummary: feedbackNote.trim(),
        deepLinkStateHash: solveResult.solved_model_code,
      });
      setFeedbackNote("");
      setFeedbackOpen(false);
      setStatusToast("Submitted catalog feedback note to Screen 5B Steward Priority Inbox.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div
      style={{ display: "flex", flexDirection: "column", gap: "14px" }}
      data-testid={`config-physics-workbench-${surfaceMode.toLowerCase()}`}
    >
      {/* Omnibox & RAM Reference Pack Header */}
      <section class="ap-card" style={{ padding: "18px 20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "12px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600, letterSpacing: "-0.02em" }}>
              Catalog Reference &amp; Physics Desk (Mode 5C · &lt; 2 ms Zero-LLM)
            </h2>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "2px" }}>
              Duty-First, Model-First, Competitor Cross-Over &amp; Legacy Nameplate Decoder ·{" "}
              {packState ? (
                <span data-testid="reference-pack-etag-badge">
                  RAM Pack <code>{packState.envelope.weak_etag}</code> ({Math.ceil(packState.envelope.payload_gzip_bytes_len / 1024)} KiB gzip · HTTP {packHttpStatus})
                </span>
              ) : (
                <span>Warming RAM Reference Pack…</span>
              )}
            </div>
          </div>

          <div class="ap-seg">
            <button
              type="button"
              class={`ap-seg-btn${modeStrictRfq ? " active" : ""}`}
              onClick={() => setModeStrictRfq(true)}
            >
              Strict RFQ Compliance
            </button>
            <button
              type="button"
              class={`ap-seg-btn${!modeStrictRfq ? " active" : ""}`}
              onClick={() => setModeStrictRfq(false)}
            >
              Exploratory What-If
            </button>
          </div>
        </div>

        {/* Omnibox Input Row */}
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <div style={{ flex: "1 1 320px", position: "relative", display: "flex", alignItems: "center" }}>
            <span style={{ position: "absolute", left: "11px", color: "#86868B", display: "inline-flex" }}>
              <SearchIcon size={14} />
            </span>
            <input
              type="search"
              data-search-input={surfaceMode === "FULL_DESK_5C" ? "true" : undefined}
              data-testid="reference-desk-omnibox-input"
              class="ap-input"
              value={query}
              onInput={(e) => setQuery((e.target as HTMLInputElement).value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  void runSolve();
                }
              }}
              placeholder="Enter duty conditions, family code, competitor xref, or canonical model…"
              style={{ width: "100%", paddingLeft: "32px" }}
            />
          </div>
          <button
            type="button"
            data-testid="reference-desk-solve-btn"
            class="ap-btn ap-btn-primary ap-btn-sm"
            disabled={solving}
            onClick={() => void runSolve()}
          >
            {solving ? "Solving…" : "Solve (< 2 ms)"}
          </button>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => {
              const sample = "ULTRATROL-230VAC-10M";
              setQuery(sample);
              void runSolve(sample);
            }}
          >
            Try Legacy ULTRATROL
          </button>
          <button
            type="button"
            class="ap-btn ap-btn-ghost ap-btn-sm"
            onClick={() => {
              const sample = "RFG CAF SPARE GLASS PACK CC=1450";
              setQuery(sample);
              setBrownfieldIntent("CONSUMABLE_SUBKIT_SPARE_ONLY");
              void runSolve(sample);
            }}
          >
            Try RFG Spare Kit
          </button>
        </div>

        {/* EPC Triangle Scope Pills + 3-Intent Spare Switch + L0/L1/L2 Depth */}
        <div
          style={{
            marginTop: "12px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
            <span style={{ fontSize: "11.5px", fontWeight: 600, color: "#6E6E73" }}>Channel:</span>
            <div class="ap-seg" data-testid="market-channel-lens-pills">
              {(
                [
                  ["DOMESTIC_INDIA", "🇮🇳 Domestic India"],
                  ["EXPORT_OVERSEAS", "🌍 Export Overseas"],
                  ["PARTNER_GMI", "🤝 Partner GMI"],
                ] as const
              ).map(([chCode, chLabel]) => (
                <button
                  key={chCode}
                  type="button"
                  class={`ap-seg-btn${marketChannelCode === chCode ? " active" : ""}`}
                  onClick={() => setMarketChannelCode(chCode)}
                >
                  {chLabel}
                </button>
              ))}
            </div>
            <span style={{ fontSize: "11.5px", fontWeight: 600, color: "#6E6E73", marginLeft: "6px" }}>EPC Scope:</span>
            <div class="ap-seg" data-testid="epc-triangle-scope-pills">
              {(
                [
                  ["STANDARD", "Standard"],
                  ["EIL", "Consultant: EIL"],
                  ["TOYO", "Consultant: Toyo"],
                  ["IOCL_HALDIA", "Account: IOCL"],
                ] as const
              ).map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  class={`ap-seg-btn${epcScopePill === code ? " active" : ""}`}
                  onClick={() => setEpcScopePill(code)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <select
              aria-label="Brownfield or Spare Intent"
              data-testid="brownfield-intent-select"
              class="ap-select"
              value={brownfieldIntent}
              onChange={(e) =>
                setBrownfieldIntent(
                  (e.target as HTMLSelectElement).value as
                    | "FULL_INSTRUMENT_REPLACEMENT"
                    | "EXACT_1_TO_1_DROP_IN_ONLY"
                    | "CONSUMABLE_SUBKIT_SPARE_ONLY"
                )
              }
              style={{ fontSize: "12px", padding: "4px 9px" }}
            >
              <option value="FULL_INSTRUMENT_REPLACEMENT">Intent: Full Instrument Replacement</option>
              <option value="EXACT_1_TO_1_DROP_IN_ONLY">Intent: Exact 1:1 Drop-In Only</option>
              <option value="CONSUMABLE_SUBKIT_SPARE_ONLY">Intent: Consumable Spare Kit Only</option>
            </select>

            <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontSize: "12px", color: "#424245" }}>
              <input
                type="checkbox"
                checked={hazardousArea}
                onChange={(e) => setHazardousArea((e.target as HTMLInputElement).checked)}
              />
              <span>Hazardous Ex</span>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontSize: "12px", color: "#424245" }}>
              <input
                type="checkbox"
                checked={steamOrBoiler}
                onChange={(e) => setSteamOrBoiler((e.target as HTMLInputElement).checked)}
              />
              <span>Steam / Boiler Duty</span>
            </label>

            <div class="ap-seg" data-testid="progressive-disclosure-depth">
              {(["L0", "L1", "L2"] as const).map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  class={`ap-seg-btn${disclosureDepth === lvl ? " active" : ""}`}
                  onClick={() => setDisclosureDepth(lvl)}
                >
                  {lvl}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {statusToast && (
        <div
          style={{
            padding: "10px 14px",
            borderRadius: "10px",
            background: "#E8F8EE",
            color: "#15803D",
            fontSize: "12.5px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <span>{statusToast}</span>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setStatusToast(null)}>
            Dismiss
          </button>
        </div>
      )}

      {errorMsg && (
        <div style={{ padding: "10px 14px", borderRadius: "10px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12.5px" }}>
          {errorMsg}
        </div>
      )}

      {/* Solved Output & Progressive L0 -> L1 -> L2 Inspector */}
      {solveResult && (
        <section class="ap-card" style={{ padding: "18px 20px" }} data-testid="reference-desk-solve-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "10px" }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <span
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "5px",
                    padding: "3px 10px",
                    borderRadius: "999px",
                    fontSize: "11.5px",
                    fontWeight: 600,
                    background:
                      solveResult.verdict_level === "RED_VETO"
                        ? "#FEF2F2"
                        : solveResult.verdict_level === "AMBER" ||
                            solveResult.verdict_level === "CALIBRATED_AMBER_ABSTAIN"
                          ? "#FFFBEB"
                          : "#E8F8EE",
                    color:
                      solveResult.verdict_level === "RED_VETO"
                        ? "#B91C1C"
                        : solveResult.verdict_level === "AMBER" ||
                            solveResult.verdict_level === "CALIBRATED_AMBER_ABSTAIN"
                          ? "#B45309"
                          : "#15803D",
                  }}
                >
                  {solveResult.verdict_level === "GREEN" ? <CheckCircleIcon size={12} /> : <AlertIcon size={12} />}
                  <span>{solveResult.verdict_level}</span>
                </span>
                <code style={{ fontSize: "15px", fontWeight: 700, fontFamily: "var(--ap-mono)", color: "#1D1D1F" }}>
                  {solveResult.solved_model_code}
                </code>
                <span style={{ fontSize: "12px", color: "#6E6E73" }}>
                  Family: <strong>{solveResult.chosen_family_code}</strong>
                  {solveResult.cited_brochure_pages.length > 0
                    ? ` · Pages: ${solveResult.cited_brochure_pages.join(", ")}`
                    : ""}
                </span>
              </div>

              {solveResult.warnings_and_notes.length > 0 && (
                <ul style={{ margin: "8px 0 0 18px", padding: 0, fontSize: "12px", color: "#424245", lineHeight: 1.5 }}>
                  {solveResult.warnings_and_notes.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              )}
            </div>

            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <button
                type="button"
                data-testid="copy-watermarked-snippet-btn"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                disabled={
                  solveResult.verdict_level === "RED_VETO" ||
                  solveResult.verdict_level === "CALIBRATED_AMBER_ABSTAIN"
                }
                onClick={() => void handleCopyReferenceNote()}
              >
                Copy Reference Note
              </button>
              <button
                type="button"
                data-testid="add-to-scratchpad-cart-btn"
                class="ap-btn ap-btn-primary ap-btn-sm"
                disabled={
                  solveResult.verdict_level === "RED_VETO" ||
                  solveResult.verdict_level === "CALIBRATED_AMBER_ABSTAIN"
                }
                onClick={handleAddToScratchpadCart}
              >
                + Add to Cart
              </button>
              {canSubmitFeedback && (
                <button
                  type="button"
                  data-testid="flag-catalog-issue-btn"
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                  onClick={() => setFeedbackOpen((v) => !v)}
                >
                  🚩 Flag Catalog Issue
                </button>
              )}
            </div>
          </div>

          {disclosureDepth !== "L0" && (
            <div
              style={{
                marginTop: "12px",
                paddingTop: "12px",
                borderTop: "1px solid rgba(0,0,0,0.06)",
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                gap: "10px",
                fontSize: "12px",
              }}
            >
              <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
                <strong>L1 · Effective Slot Choices</strong>
                <div style={{ marginTop: "6px", display: "flex", flexDirection: "column", gap: "3px" }}>
                  {Object.entries(solveResult.effective_slots).map(([k, v]) => (
                    <div key={k} style={{ display: "flex", justifyContent: "space-between" }}>
                      <span style={{ color: "#6E6E73" }}>{k}</span>
                      <code style={{ fontWeight: 600 }}>{v}</code>
                    </div>
                  ))}
                </div>
              </div>

              {solveResult.attached_companions.length > 0 && (
                <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#EBF5FF", color: "#1E3A8A" }}>
                  <strong>L1 · Mandatory Companion Couplings</strong>
                  <div style={{ marginTop: "6px" }}>{solveResult.attached_companions.join(" · ")}</div>
                </div>
              )}

              {disclosureDepth === "L2" && (
                <div style={{ padding: "10px 12px", borderRadius: "10px", background: "#F5F5F7" }}>
                  <strong>L2 · CAD, Pad Tiler &amp; Section Split</strong>
                  <div style={{ marginTop: "6px", color: "#424245" }}>
                    {solveResult.split_summary ?? "Single-body mechanical span within 3000 mm ceiling."}
                  </div>
                </div>
              )}
            </div>
          )}

          {copiedSnippet && (
            <pre
              data-testid="watermarked-snippet-preview"
              style={{
                marginTop: "12px",
                padding: "10px 12px",
                borderRadius: "8px",
                background: "#F5F5F7",
                fontSize: "11px",
                whiteSpace: "pre-wrap",
                fontFamily: "var(--ap-mono)",
              }}
            >
              {copiedSnippet}
            </pre>
          )}

          {feedbackOpen && (
            <div
              style={{
                marginTop: "12px",
                padding: "12px",
                borderRadius: "10px",
                background: "#FFFDF5",
                border: "1px solid #FDE68A",
                display: "flex",
                gap: "8px",
                flexWrap: "wrap",
                alignItems: "center",
              }}
            >
              <select
                class="ap-select"
                value={feedbackKind}
                onChange={(e) => setFeedbackKind((e.target as HTMLSelectElement).value)}
              >
                <option value="SUGGEST_BUYER_SYNONYM">Suggest Buyer Synonym</option>
                <option value="REPORT_BROCHURE_TYPO_OR_CONFLICT">Report Brochure Typo or Conflict</option>
                <option value="FLAG_PHYSICS_OR_CLEARANCE_EDGE_CASE">Flag Physics or Clearance Edge Case</option>
              </select>
              <input
                type="text"
                class="ap-input"
                value={feedbackNote}
                onInput={(e) => setFeedbackNote((e.target as HTMLInputElement).value)}
                placeholder="Describe catalog issue or buyer synonym for Steward review…"
                style={{ flex: "1 1 260px" }}
              />
              <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={() => void handleSubmitFeedback()}>
                Send to Steward Inbox
              </button>
            </div>
          )}
        </section>
      )}

      {/* Multi-Tag Scratchpad Cart -> Screen 2 Official Draft Quote Bridge */}
      {cartItems.length > 0 && (
        <section class="ap-card" style={{ padding: "16px 20px" }} data-testid="scratchpad-cart-panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
            <div style={{ fontSize: "13px" }}>
              <strong>Scratchpad Cart ({cartItems.length} tag{cartItems.length > 1 ? "s" : ""}):</strong>{" "}
              {cartItems.map((c) => `${c.tag}: ${c.modelCode}`).join(" · ")}
            </div>
            <button
              type="button"
              data-testid="bridge-cart-to-screen2-btn"
              class="ap-btn ap-btn-primary ap-btn-sm"
              onClick={() => void handleBridgeCartToScreen2()}
            >
              🚀 Create Official Draft Quote on Screen 2
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
