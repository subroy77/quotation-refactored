/**
 * Screen 1 Orchestrator — Customer Enquiry Inbox, Dual-Lane 18-Ext Dropzone,
 * 5-Tab Queue Triage, WORM Call Notes & Gate-0 Airlock (`EnquiryInboxWorkspace.tsx`).
 */

import { useEffect, useMemo, useState } from "preact/hooks";
import { fetchManualQuoteDrafts, putBlobSasBlocksDirect } from "../../api/client";
import {
  fetchCaseCallNotes,
  fetchDemandTurnGlassbox,
  fetchQuoteCasesList,
  postAppendCaseCallNote,
  postApproveOcrOverflow,
  postBulkTriageCases,
  postCreateQuoteCase,
  postDemandCheckHashes,
  postDemandSasCommit,
  postDemandSasMint,
  postDemandStreamArtifact,
  postEscalateQuoteCase,
  postOverrideArtifactMisfile,
  type CallNoteRecordDto,
} from "../../api/demandRfqApi";
import { setActiveQuoteContext } from "../../state/activeQuoteContextStore";
import { reportUiDiagnosticError } from "../../state/coldWakeStore";
import type { ManualQuoteDraftDto, PersonaLensSelection } from "../../types/api";
import type {
  ArtifactAirlockSummaryDto,
  DualLaneUploadItem,
  QuoteCaseHeadDto,
} from "../../types/demandGlassbox";
import {
  DEMAND_SAS_UPLOAD_CHUNK_BYTES,
  harvestDemandDroppedEntries,
  hashDemandFilesWithWorkerPool,
  normalizeDemandPickedFileList,
  selectDemandUploadLane,
} from "./demandFolderPreflight";

export interface EnquiryInboxWorkspaceProps {
  readonly personaLens: PersonaLensSelection;
  readonly canAuthorQuotations: boolean;
  readonly activeCaseUuid: string | null;
  readonly activeRevisionLabel: string;
  readonly onOpenQuoteCase: (caseUuid: string, revisionLabel: string) => void;
  readonly onOpenReferenceDesk: () => void;
}

type InboxQueueFilterTab =
  | "NEEDS_MY_REVIEW"
  | "UNASSIGNED"
  | "WAITING_ON_BUYER"
  | "ISSUED"
  | "ALL";

class DemandChunkSemaphore {
  private permits: number;
  private readonly waiters: Array<() => void> = [];
  public constructor(maxPermits: number) {
    this.permits = maxPermits;
  }
  public async acquire(): Promise<() => void> {
    if (this.permits > 0) {
      this.permits -= 1;
      return () => this.release();
    }
    await new Promise<void>((resolve) => this.waiters.push(resolve));
    return () => this.release();
  }
  private release(): void {
    const next = this.waiters.shift();
    if (next) next();
    else this.permits += 1;
  }
}

function buildQuarantineBlobUri(stagingBlobName: string): string {
  const clean = stagingBlobName.replace(/^\/+/, "");
  if (clean.startsWith("blob://")) {
    return clean;
  }
  if (clean.startsWith("demand-rfq-quarantine/")) {
    return `blob://${clean}`;
  }
  return `blob://demand-rfq-quarantine/${clean}`;
}

export function EnquiryInboxWorkspace(props: EnquiryInboxWorkspaceProps) {
  const {
    personaLens,
    canAuthorQuotations,
    activeCaseUuid,
    activeRevisionLabel,
    onOpenQuoteCase,
    onOpenReferenceDesk,
  } = props;

  const [cases, setCases] = useState<QuoteCaseHeadDto[]>([]);
  const [casesEtag, setCasesEtag] = useState<string | null>(null);
  const [queueTab, setQueueTab] = useState<InboxQueueFilterTab>("NEEDS_MY_REVIEW");
  const [selectedBulkIds, setSelectedBulkIds] = useState<readonly string[]>([]);
  const [manualDrafts, setManualDrafts] = useState<ManualQuoteDraftDto[]>([]);
  const [selectedCaseUuid, setSelectedCaseUuid] = useState<string | null>(activeCaseUuid);
  const [selectedRev, setSelectedRev] = useState<string>(activeRevisionLabel);
  const [airlockItems, setAirlockItems] = useState<ArtifactAirlockSummaryDto[]>([]);
  const [callNotes, setCallNotes] = useState<readonly CallNoteRecordDto[]>([]);
  const [callNoteText, setCallNoteText] = useState<string>("");
  const [callNoteChannel, setCallNoteChannel] = useState<"PHONE" | "EMAIL" | "WHATSAPP" | "MEETING">("PHONE");
  const [escalateReason, setEscalateReason] = useState<string>("");
  const [uploadItems, setUploadItems] = useState<DualLaneUploadItem[]>([]);
  const [uploadNoiseNotice, setUploadNoiseNotice] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [externalRef, setExternalRef] = useState<string>("");
  const [customerName, setCustomerName] = useState<string>("");
  const [enquiryTitle, setEnquiryTitle] = useState<string>("");
  const [channelCode, setChannelCode] = useState<string>("DOMESTIC_INDIA");

  const filteredCases = useMemo(() => {
    return cases.filter((c) => {
      const stage = String(c.lifecycle_stage ?? "");
      if (queueTab === "ALL") return true;
      if (queueTab === "ISSUED") {
        return stage === "S8_FROZEN_PROPOSAL_ISSUED" || stage === "S10_CLOSED_WON_PO_RECONCILED";
      }
      if (queueTab === "WAITING_ON_BUYER") {
        return stage === "S5_RFI_CLARIFICATION_LOOP" || stage === "S6_BUYER_CLARIFICATION_PENDING";
      }
      if (queueTab === "UNASSIGNED") {
        return stage === "S1_ENQUIRY_INTAKE_OPEN" || c.turn_seq === 0;
      }
      // NEEDS_MY_REVIEW: open technical cases not yet issued
      return stage !== "S8_FROZEN_PROPOSAL_ISSUED" && stage !== "S10_CLOSED_WON_PO_RECONCILED";
    });
  }, [cases, queueTab]);

  async function refreshInbox(minWalLsn?: string | null): Promise<void> {
    setErrorMsg(null);
    try {
      const [caseRes, draftRes] = await Promise.all([
        fetchQuoteCasesList(personaLens, {
          limit: 50,
          minWalLsn: minWalLsn ?? undefined,
          ifNoneMatch: minWalLsn ? null : casesEtag,
        }),
        fetchManualQuoteDrafts(personaLens).catch((err: unknown) => {
          reportUiDiagnosticError("fetchManualQuoteDrafts", err, { quietConsoleOnly: true });
          return { drafts: [] as ManualQuoteDraftDto[] };
        }),
      ]);
      if (caseRes.status !== 304 && caseRes.data) {
        setCases(caseRes.data.items);
        setCasesEtag(caseRes.etag ?? caseRes.data.weak_etag);
        const first = caseRes.data.items[0];
        if (!selectedCaseUuid && first) {
          setSelectedCaseUuid(first.quote_case_uuid);
          setSelectedRev(first.revision_label);
          setActiveQuoteContext({
            quoteCaseUuid: first.quote_case_uuid,
            revisionLabel: first.revision_label,
            externalCaseRef: first.external_case_ref,
          });
        }
      }
      setManualDrafts(draftRes.drafts);
    } catch (err: unknown) {
      setErrorMsg(reportUiDiagnosticError("refreshEnquiryInbox", err, { quietConsoleOnly: true }));
    }
  }

  useEffect(() => {
    void refreshInbox(null);
  }, [personaLens]);

  useEffect(() => {
    if (!selectedCaseUuid) {
      setAirlockItems([]);
      setCallNotes([]);
      return;
    }
    let active = true;
    // The previous case's artifacts and notes must not stay on screen while this one loads,
    // or if its load fails.
    setAirlockItems([]);
    setCallNotes([]);
    void Promise.all([
      fetchDemandTurnGlassbox(personaLens, selectedCaseUuid, selectedRev).catch((err: unknown) => {
        if (active) {
          reportUiDiagnosticError("fetchInboxAirlockSummaries", err, { quietConsoleOnly: true });
        }
        return null;
      }),
      fetchCaseCallNotes(personaLens, selectedCaseUuid).catch((err: unknown) => {
        if (active) {
          reportUiDiagnosticError("fetchCaseCallNotes", err, { quietConsoleOnly: true });
        }
        return { notes: [] as CallNoteRecordDto[] };
      }),
    ]).then(([gb, notesRes]) => {
      if (!active) return;
      setAirlockItems(gb?.data?.artifact_airlock_summaries ?? []);
      setCallNotes(notesRes.notes);
    });
    return () => {
      active = false;
    };
  }, [personaLens, selectedCaseUuid, selectedRev]);

  async function handleCreateCase(sourceSandboxDraftId?: string): Promise<void> {
    const cleanRef = externalRef.trim();
    const cleanCust = customerName.trim();
    const cleanTitle = enquiryTitle.trim();
    if (!sourceSandboxDraftId && (!cleanRef || !cleanCust)) {
      setErrorMsg("Enter an External Case Ref and Customer / EPC Name before creating a case.");
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await postCreateQuoteCase(personaLens, {
        external_case_ref: cleanRef || "RFQ-SANDBOX-PROMOTE",
        customer_name_display: cleanCust || "Customer Enquiry",
        enquiry_title: cleanTitle || "Technical Instrumentation Enquiry",
        market_channel_lens_code: channelCode || null,
        pace_mode: "GUIDED_COPILOT",
        source_sandbox_draft_id: sourceSandboxDraftId ?? null,
      });
      setSelectedCaseUuid(created.quote_case_uuid);
      setSelectedRev(created.revision_label);
      setActiveQuoteContext({
        quoteCaseUuid: created.quote_case_uuid,
        revisionLabel: created.revision_label,
        externalCaseRef: created.external_case_ref,
      });
      setExternalRef("");
      setCustomerName("");
      setEnquiryTitle("");
      setStatusMsg(`Created enquiry ${created.external_case_ref} (${created.revision_label}).`);
      await refreshInbox(created.committed_wal_lsn);
    } catch (err: unknown) {
      setErrorMsg(reportUiDiagnosticError("postCreateQuoteCase", err));
    } finally {
      setBusy(false);
    }
  }

  async function handleAppendCallNote(): Promise<void> {
    if (!selectedCaseUuid || !callNoteText.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const created = await postAppendCaseCallNote(personaLens, selectedCaseUuid, {
        note_text: callNoteText.trim(),
        caller_channel: callNoteChannel,
      });
      setCallNotes((prev) => [created, ...prev]);
      setCallNoteText("");
      setStatusMsg("Appended immutable WORM call note.");
    } catch (err: unknown) {
      setErrorMsg(reportUiDiagnosticError("postAppendCaseCallNote", err));
    } finally {
      setBusy(false);
    }
  }

  async function handleEscalateSelected(): Promise<void> {
    if (!selectedCaseUuid || escalateReason.trim().length < 3) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      await postEscalateQuoteCase(personaLens, selectedCaseUuid, {
        reason_text: escalateReason.trim(),
      });
      setEscalateReason("");
      setStatusMsg("Escalated enquiry for senior engineering review.");
    } catch (err: unknown) {
      setErrorMsg(reportUiDiagnosticError("postEscalateQuoteCase", err));
    } finally {
      setBusy(false);
    }
  }

  async function handleBulkTriage(action: "CLAIM" | "PARK_P3"): Promise<void> {
    if (selectedBulkIds.length === 0) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await postBulkTriageCases(personaLens, {
        case_uuids: selectedBulkIds,
        action,
        reason_note: action === "CLAIM" ? "Claimed from Enquiry Queue" : "Parked as P3 budgetary",
      });
      setSelectedBulkIds([]);
      setStatusMsg(`Bulk triage (${res.action}) updated ${res.updated_case_uuids.length} enquiry case(s).`);
      await refreshInbox(null);
    } catch (err: unknown) {
      setErrorMsg(reportUiDiagnosticError("postBulkTriageCases", err));
    } finally {
      setBusy(false);
    }
  }

  async function processHarvestedFiles(
    accepted: ReadonlyArray<{ readonly file: File; readonly relativePath: string }>,
    ignoredCount: number,
    oversizeCount: number
  ): Promise<void> {
    if (!selectedCaseUuid) {
      setErrorMsg("Create or select a quote case before dropping buyer RFQ files.");
      return;
    }
    if (accepted.length === 0) {
      setUploadNoiseNotice(`Skipped ${ignoredCount} OS/unsupported file(s) and ${oversizeCount} file(s) > 250 MiB.`);
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    setUploadNoiseNotice(
      ignoredCount > 0 || oversizeCount > 0
        ? `Preflight filtered ${ignoredCount} noise/unsupported and ${oversizeCount} oversize file(s).`
        : null
    );
    try {
      const hashed = await hashDemandFilesWithWorkerPool(accepted, 4);
      setUploadItems(
        hashed.map((h) => ({
          relativePath: h.relativePath,
          originalFilename: h.file.name,
          byteSize: h.file.size,
          sha256Hex: h.sha256Hex,
          lane: selectDemandUploadLane(h.file.size),
          status: "HASHING",
          disposition: null,
          detailMessage: null,
        }))
      );
      const pf = await postDemandCheckHashes(personaLens, selectedCaseUuid, selectedRev, {
        candidates: hashed.map((h) => ({
          normalized_relative_path: h.relativePath,
          client_sha256: h.sha256Hex,
          byte_size: h.file.size,
          declared_mime_type: h.file.type || "application/octet-stream",
        })),
      });
      const fileByRel = new Map(hashed.map((h) => [h.relativePath, h]));
      const chunkSem = new DemandChunkSemaphore(6);
      const nextItems: DualLaneUploadItem[] = [];

      for (const dec of pf.decisions) {
        const match = fileByRel.get(dec.normalized_relative_path);
        if (!match) continue;
        const mime = match.file.type || "application/octet-stream";
        const base = {
          relativePath: match.relativePath,
          originalFilename: match.file.name,
          byteSize: match.file.size,
          sha256Hex: match.sha256Hex,
          lane: dec.recommended_lane,
          disposition: dec.disposition,
        };
        if (dec.disposition === "SKIP_ALREADY_COMMITTED" || dec.disposition === "DEDUP_ALIAS_LINKED_NO_UPLOAD") {
          nextItems.push({ ...base, status: "DEDUP_SKIPPED", detailMessage: "0 bytes uploaded (SHA-256 deduplicated)" });
          continue;
        }
        if (dec.disposition === "BLOCKED_PREVIOUSLY_SECURITY_REJECTED") {
          nextItems.push({ ...base, lane: "NONE", status: "BLOCKED_SECURITY", detailMessage: "Previously security-rejected by airlock" });
          continue;
        }
        try {
          if (dec.recommended_lane === "H1B_PRESIGNED_BLOB_SAS") {
            const minted = await postDemandSasMint(personaLens, selectedCaseUuid, selectedRev, {
              original_filename: match.file.name,
              normalized_relative_path: match.relativePath,
              declared_mime_type: mime,
              declared_byte_size: match.file.size,
              client_sha256: match.sha256Hex,
            });
            await putBlobSasBlocksDirect(
              minted.upload_sas_url,
              match.file,
              minted.max_block_bytes ?? DEMAND_SAS_UPLOAD_CHUNK_BYTES,
              { acquireChunkSlot: () => chunkSem.acquire() }
            );
            await postDemandSasCommit(personaLens, selectedCaseUuid, selectedRev, {
              upload_session_id: minted.upload_session_id,
              is_buyer_rfi_trickle_reply: false,
              artifacts: [
                {
                  upload_id: minted.upload_session_id,
                  original_filename: match.file.name,
                  normalized_relative_path: match.relativePath,
                  declared_mime_type: mime,
                  declared_byte_size: match.file.size,
                  sha256: match.sha256Hex,
                  quarantine_blob_uri: buildQuarantineBlobUri(minted.staging_blob_name),
                },
              ],
            });
          } else {
            await postDemandStreamArtifact(personaLens, {
              caseUuid: selectedCaseUuid,
              rev: selectedRev,
              file: match.file,
              clientSha256: match.sha256Hex,
              relativePath: match.relativePath,
            });
          }
          nextItems.push({ ...base, status: "ADMITTED", detailMessage: "Staged in quarantine & admitted" });
        } catch (err: unknown) {
          nextItems.push({
            ...base,
            status: "FAILED",
            detailMessage: reportUiDiagnosticError("demandDualLaneUploadItem", err, { quietConsoleOnly: true }),
          });
        }
      }
      setUploadItems(nextItems);
      const gb = await fetchDemandTurnGlassbox(personaLens, selectedCaseUuid, selectedRev);
      if (gb.data) setAirlockItems(gb.data.artifact_airlock_summaries ?? []);
    } catch (err: unknown) {
      setErrorMsg(reportUiDiagnosticError("processDemandFolderDrop", err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div data-testid="screen1-enquiries-panel" style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
      {errorMsg && (
        <div role="alert" style={{ padding: "10px 14px", borderRadius: "10px", background: "#FEF2F2", color: "#B91C1C", fontSize: "12.5px" }}>
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div role="status" style={{ padding: "10px 14px", borderRadius: "10px", background: "#E8F8EE", color: "#15803D", fontSize: "12.5px" }}>
          {statusMsg}
        </div>
      )}

      {/* Inverted Queue-First Triage Section (`5` Queue Filter Tabs + Bulk Triage) */}
      <section class="ap-card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: "10px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
          <strong style={{ fontSize: "14.5px" }}>Enquiry Queue ({filteredCases.length} / {cases.length})</strong>
          <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
            {(
              [
                ["NEEDS_MY_REVIEW", "Needs My Review"],
                ["UNASSIGNED", "Unassigned"],
                ["WAITING_ON_BUYER", "Waiting on Buyer"],
                ["ISSUED", "Issued"],
                ["ALL", "All"],
              ] as const
            ).map(([tabId, label]) => (
              <button
                key={tabId}
                type="button"
                data-testid={`inbox-tab-${tabId.toLowerCase()}`}
                class={`ap-btn ap-btn-sm ${queueTab === tabId ? "ap-btn-primary" : "ap-btn-ghost"}`}
                onClick={() => setQueueTab(tabId)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {selectedBulkIds.length > 0 && canAuthorQuotations && (
          <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "8px 10px", borderRadius: "8px", background: "#EFF6FF", fontSize: "12px" }}>
            <span><strong>{selectedBulkIds.length}</strong> selected</span>
            <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" disabled={busy} onClick={() => void handleBulkTriage("CLAIM")}>
              Claim Selected
            </button>
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={busy} onClick={() => void handleBulkTriage("PARK_P3")}>
              Park as P3 Budgetary
            </button>
            <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={() => setSelectedBulkIds([])}>
              Clear
            </button>
          </div>
        )}

        {filteredCases.length === 0 ? (
          <div style={{ fontSize: "12.5px", color: "#6E6E73" }}>
            No enquiries in this queue view yet. Create an enquiry below or drop a buyer RFQ folder.
          </div>
        ) : (
          filteredCases.map((c) => {
            const checked = selectedBulkIds.includes(c.quote_case_uuid);
            const isSelected = selectedCaseUuid === c.quote_case_uuid;
            return (
              <div
                key={`${c.quote_case_uuid}-${c.revision_label}`}
                class="ap-list-row"
                style={{
                  border: isSelected ? "1.5px solid #0071E3" : "1px solid var(--ap-border)",
                  borderRadius: "10px",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "10px", fontSize: "12.5px" }}>
                  {canAuthorQuotations && (
                    <input
                      type="checkbox"
                      aria-label={`Select ${c.external_case_ref}`}
                      checked={checked}
                      onChange={(e) => {
                        const isChecked = (e.target as HTMLInputElement).checked;
                        setSelectedBulkIds((prev) =>
                          isChecked
                            ? [...prev, c.quote_case_uuid]
                            : prev.filter((id) => id !== c.quote_case_uuid)
                        );
                      }}
                    />
                  )}
                  <div>
                    <strong>{c.external_case_ref}</strong> — {c.customer_name_display} ({c.enquiry_title})
                    <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                      Rev <code>{c.revision_label}</code> · Stage <code>{c.lifecycle_stage}</code> · Turn #{c.turn_seq} · {c.turn_exec_status}
                    </div>
                  </div>
                </div>
                <div style={{ display: "flex", gap: "6px" }}>
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    onClick={() => {
                      setSelectedCaseUuid(c.quote_case_uuid);
                      setSelectedRev(c.revision_label);
                      setActiveQuoteContext({
                        quoteCaseUuid: c.quote_case_uuid,
                        revisionLabel: c.revision_label,
                        externalCaseRef: c.external_case_ref,
                      });
                    }}
                  >
                    {isSelected ? "Active Target" : "Select Target"}
                  </button>
                  <button
                    type="button"
                    class="ap-btn ap-btn-primary ap-btn-sm"
                    onClick={() => {
                      setActiveQuoteContext({
                        quoteCaseUuid: c.quote_case_uuid,
                        revisionLabel: c.revision_label,
                        externalCaseRef: c.external_case_ref,
                      });
                      onOpenQuoteCase(c.quote_case_uuid, c.revision_label);
                    }}
                  >
                    Open Co-Pilot
                  </button>
                </div>
              </div>
            );
          })
        )}
      </section>

      <section class="ap-card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: "10px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
          <strong style={{ fontSize: "14.5px" }}>Create Customer Technical Enquiry Case (S1 Intake)</strong>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onOpenReferenceDesk}>
            Open Product Lookup
          </button>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: "8px" }}>
          <input type="text" class="ap-input" placeholder="External Case Ref (e.g. RFQ-2026-0412)" value={externalRef} disabled={busy || !canAuthorQuotations} onInput={(e) => setExternalRef((e.target as HTMLInputElement).value)} />
          <input type="text" class="ap-input" placeholder="Customer / EPC Name" value={customerName} disabled={busy || !canAuthorQuotations} onInput={(e) => setCustomerName((e.target as HTMLInputElement).value)} />
          <input type="text" class="ap-input" placeholder="Enquiry Title" value={enquiryTitle} disabled={busy || !canAuthorQuotations} onInput={(e) => setEnquiryTitle((e.target as HTMLInputElement).value)} />
          <select aria-label="Market channel lens" class="ap-select" value={channelCode} disabled={busy || !canAuthorQuotations} onChange={(e) => setChannelCode((e.target as HTMLSelectElement).value)}>
            <option value="DOMESTIC_INDIA">DOMESTIC_INDIA</option>
            <option value="EXPORT_OVERSEAS">EXPORT_OVERSEAS</option>
            <option value="PARTNER_GMI">PARTNER_GMI</option>
          </select>
          <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" disabled={busy || !canAuthorQuotations} onClick={() => void handleCreateCase()}>
            {busy ? "Working…" : "Create Case (R0)"}
          </button>
        </div>
      </section>

      <section
        class="ap-card"
        data-testid="demand-18ext-dropzone"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (e.dataTransfer?.items) {
            void harvestDemandDroppedEntries(e.dataTransfer.items)
              .then((res) => processHarvestedFiles(res.accepted, res.ignoredNoiseCount, res.oversizeRejected.length))
              .catch((err: unknown) => setErrorMsg(reportUiDiagnosticError("harvestDemandDrop", err)));
          }
        }}
        style={{ padding: "16px 18px", border: "1.5px dashed rgba(0, 113, 227, 0.36)", background: "#FBFBFD" }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
          <div>
            <strong style={{ fontSize: "14px" }}>Drop Buyer RFQ Folder (18 Supported Formats · Off-Main-Thread SHA-256)</strong>
            <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "3px" }}>
              PDF, DOCX/DOC, XLSX/XLS/CSV, EML/MSG, TXT/RTF/HTML, PNG/JPG/TIFF, DXF · ≤ 25 MiB Stream / &gt; 25..250 MiB Azure SAS
            </div>
          </div>
          <label class="ap-btn ap-btn-primary ap-btn-sm" style={{ cursor: busy || !selectedCaseUuid ? "not-allowed" : "pointer" }}>
            Select RFQ Files
            <input
              type="file"
              multiple
              disabled={busy || !selectedCaseUuid || !canAuthorQuotations}
              style={{ display: "none" }}
              onChange={(e) => {
                const fl = (e.target as HTMLInputElement).files;
                if (fl) {
                  const res = normalizeDemandPickedFileList(fl);
                  void processHarvestedFiles(res.accepted, res.ignoredNoiseCount, res.oversizeRejected.length);
                }
              }}
            />
          </label>
        </div>
        {uploadNoiseNotice && <div style={{ marginTop: "8px", fontSize: "12px", color: "#6E6E73" }}>{uploadNoiseNotice}</div>}
        {uploadItems.length > 0 && (
          <div style={{ marginTop: "10px", display: "flex", flexDirection: "column", gap: "5px", fontSize: "12px" }}>
            {uploadItems.map((it) => (
              <div key={it.relativePath} style={{ display: "flex", justifyContent: "space-between", gap: "8px" }}>
                <span>{it.relativePath} ({it.lane})</span>
                <strong>{it.status}</strong>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* WORM Call Notes & Senior Escalation Drawer for Active Enquiry */}
      {selectedCaseUuid && (
        <section class="ap-card" data-testid="enquiry-call-notes-and-escalate" style={{ padding: "16px 18px", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))", gap: "14px" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            <strong style={{ fontSize: "13.5px" }}>WORM Buyer Call &amp; Clarification Notes ({callNotes.length})</strong>
            {canAuthorQuotations && (
              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                <select
                  aria-label="Call note channel"
                  class="ap-select"
                  value={callNoteChannel}
                  disabled={busy}
                  onChange={(e) => setCallNoteChannel((e.target as HTMLSelectElement).value as "PHONE" | "EMAIL" | "WHATSAPP" | "MEETING")}
                  style={{ fontSize: "12px" }}
                >
                  <option value="PHONE">Phone</option>
                  <option value="EMAIL">Email</option>
                  <option value="WHATSAPP">WhatsApp</option>
                  <option value="MEETING">Meeting</option>
                </select>
                <input
                  type="text"
                  class="ap-input"
                  placeholder="Log technical clarification (Wall-1 clean, no prices)…"
                  value={callNoteText}
                  disabled={busy}
                  onInput={(e) => setCallNoteText((e.target as HTMLInputElement).value)}
                  style={{ flex: "1 1 180px", fontSize: "12px" }}
                />
                <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" disabled={busy || !callNoteText.trim()} onClick={() => void handleAppendCallNote()}>
                  Log Note
                </button>
              </div>
            )}
            {callNotes.slice(0, 5).map((n) => (
              <div key={n.note_id} style={{ padding: "7px 9px", borderRadius: "8px", background: "#F5F5F7", fontSize: "12px" }}>
                <strong>{n.caller_channel}</strong> · {n.author_display_name}
                <div style={{ color: "#424245", marginTop: "2px" }}>{n.note_text}</div>
              </div>
            ))}
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            <strong style={{ fontSize: "13.5px" }}>Escalate to Senior Engineering Reviewer</strong>
            <div style={{ fontSize: "12px", color: "#6E6E73" }}>
              Flags this enquiry for senior review while preserving your current work-in-progress.
            </div>
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              <input
                type="text"
                class="ap-input"
                placeholder="Reason for senior escalation (e.g. NACE sour gas metallurgy check)…"
                value={escalateReason}
                disabled={busy || !canAuthorQuotations}
                onInput={(e) => setEscalateReason((e.target as HTMLInputElement).value)}
                style={{ flex: "1 1 190px", fontSize: "12px" }}
              />
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                disabled={busy || !canAuthorQuotations || escalateReason.trim().length < 3}
                onClick={() => void handleEscalateSelected()}
              >
                Escalate
              </button>
            </div>
          </div>
        </section>
      )}

      {airlockItems.length > 0 && selectedCaseUuid && (
        <section class="ap-card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: "8px" }}>
          <strong style={{ fontSize: "14px" }}>Gate-0 Airlock Dispositions ({airlockItems.length})</strong>
          {airlockItems.map((art) => (
            <div key={art.artifact_id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", fontSize: "12px", padding: "8px 10px", borderRadius: "8px", background: "#F5F5F7" }}>
              <div><strong>{art.original_filename}</strong> · <code>{art.airlock_disposition}</code> · {art.page_count}p</div>
              <div style={{ display: "flex", gap: "6px" }}>
                {art.airlock_disposition === "QUARANTINE_CROSS_CASE_MISFILE" && canAuthorQuotations && (
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={busy}
                    onClick={() => {
                      setBusy(true);
                      void postOverrideArtifactMisfile(personaLens, selectedCaseUuid, selectedRev, art.artifact_id, {
                        target_disposition: "ADMIT_TECHNICAL_EVIDENCE",
                        justification_note: "Engineer verified attachment belongs to active technical RFQ scope.",
                      })
                        .then(() => fetchDemandTurnGlassbox(personaLens, selectedCaseUuid, selectedRev))
                        .then((gb) => gb.data && setAirlockItems(gb.data.artifact_airlock_summaries ?? []))
                        .catch((err: unknown) => setErrorMsg(reportUiDiagnosticError("overrideMisfile", err)))
                        .finally(() => setBusy(false));
                    }}
                  >
                    Override Misfile
                  </button>
                )}
                {art.page_count > 100 && canAuthorQuotations && (
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={busy}
                    onClick={() => {
                      setBusy(true);
                      void postApproveOcrOverflow(personaLens, selectedCaseUuid, {
                        artifact_id: art.artifact_id,
                        approved_page_indices: [1],
                        estimated_micro_inr: 1_000_000,
                      })
                        .catch((err: unknown) => setErrorMsg(reportUiDiagnosticError("approveOcrOverflow", err)))
                        .finally(() => setBusy(false));
                    }}
                  >
                    Approve OCR Overflow
                  </button>
                )}
              </div>
            </div>
          ))}
        </section>
      )}

      {manualDrafts.length > 0 && (
        <section class="ap-card" style={{ padding: "14px 18px", display: "flex", flexDirection: "column", gap: "6px" }}>
          <strong style={{ fontSize: "13.5px" }}>Promote Reference Desk Manual Drafts ({manualDrafts.length})</strong>
          {manualDrafts.map((d) => (
            <div key={d.draft_quote_id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "12px" }}>
              <span><strong>{d.root_enquiry_id}</strong> (rev {d.revision_seq}) · {d.line_items_and_deltas_json.length} item(s)</span>
              <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={busy || !canAuthorQuotations} onClick={() => void handleCreateCase(d.draft_quote_id)}>
                Promote to Case
              </button>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
