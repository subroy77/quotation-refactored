/**
 * Screen 3 (Tab A) Orchestrator — Proposal Release Gate, Buyer RFI Trickle, WORM Exports,
 * Mode A1 Offline Replay, Stage S9 Revision Fork & Stage S10 PO Gate
 * (`web/src/screens/demand/ProposalReleaseGateWorkspace.tsx`, `<= 420` LOC — `D-06 § 4.3`).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import { makeClientUuidV4 } from "../../utils/clientUuid";
import { ApiHttpError, extractApiErrorCode } from "../../api/client";
import {
  downloadDemandWormExport,
  fetchDemandOfflineReplayVerify,
  fetchDemandTurnGlassbox,
  fetchRevisionAuthorityPins,
  postCountersignRevisionAuthorityPin,
  postDemandStreamArtifact,
  postForkDemandQuoteRevision,
  postIssueFrozenQuote,
  postProposeRevisionAuthorityPin,
  postReconcileWonPo,
  postRejectRevisionAuthorityPin,
  type AuthorityPinRecordDto,
} from "../../api/demandRfqApi";
import { reportUiDiagnosticError } from "../../state/coldWakeStore";
import type { PersonaLensSelection } from "../../types/api";
import type {
  ExportArtifactKind,
  FrozenQuoteIssuanceReceiptDto,
  GlassboxReadResponseDto,
  OfflineReplayVerificationReportDto,
  PoReconciliationHyperedgeResultDto,
} from "../../types/demandGlassbox";
import {
  hashDemandFilesWithWorkerPool,
  normalizeDemandPickedFileList,
} from "./demandFolderPreflight";
import { RfiAndExportReleasePanel } from "./panels/RfiAndExportReleasePanel";

export interface ProposalReleaseGateWorkspaceProps {
  readonly personaLens: PersonaLensSelection;
  readonly caseUuid: string | null;
  readonly revisionLabel: string;
  readonly currentActorOid?: string | null;
  readonly stepUpAuthAgeSeconds: number | null;
  readonly onRequestStepUpReauth: () => void;
  readonly onSelectRevision: (caseUuid: string, revisionLabel: string) => void;
  readonly onBackToInbox: () => void;
  readonly onOpenCopilot: () => void;
}

export function ProposalReleaseGateWorkspace(props: ProposalReleaseGateWorkspaceProps) {
  const {
    personaLens,
    caseUuid,
    revisionLabel,
    currentActorOid = null,
    stepUpAuthAgeSeconds,
    onRequestStepUpReauth,
    onSelectRevision,
    onBackToInbox,
    onOpenCopilot,
  } = props;

  const [glassbox, setGlassbox] = useState<GlassboxReadResponseDto | null>(null);
  const [authorityPins, setAuthorityPins] = useState<readonly AuthorityPinRecordDto[]>([]);
  const [currentPremiseHash, setCurrentPremiseHash] = useState<string | null>(null);
  const [groupPremiseHashes, setGroupPremiseHashes] = useState<ReadonlyArray<readonly [string, string]>>([]);
  const [issuanceReceipt, setIssuanceReceipt] = useState<FrozenQuoteIssuanceReceiptDto | null>(null);
  const [replayReport, setReplayReport] = useState<OfflineReplayVerificationReportDto | null>(null);
  const [poResult, setPoResult] = useState<PoReconciliationHyperedgeResultDto | null>(null);
  const [forkRationale, setForkRationale] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [stepUpBanner, setStepUpBanner] = useState<string | null>(null);

  // Latest glassbox request; a slower response for an earlier case or revision is ignored.
  const glassboxRequestSeqRef = useRef(0);

  async function refreshGlassbox(
    targetCaseUuid: string,
    targetRev: string,
    options?: { readonly keepErrorMessage?: boolean }
  ): Promise<void> {
    const requestSeq = ++glassboxRequestSeqRef.current;
    setBusy(true);
    if (!options?.keepErrorMessage) {
      setErrorMessage(null);
    }
    try {
      const [res, pinsRes] = await Promise.all([
        fetchDemandTurnGlassbox(personaLens, targetCaseUuid, targetRev),
        fetchRevisionAuthorityPins(personaLens, targetCaseUuid, targetRev).catch((err: unknown) => {
          reportUiDiagnosticError("ProposalReleaseGate.fetchPins", err, { quietConsoleOnly: true });
          return {
            quote_case_uuid: targetCaseUuid,
            revision_label: targetRev,
            pins: [] as AuthorityPinRecordDto[],
            current_premise_constraint_hash: null,
            group_premise_hashes: [] as [string, string][],
          };
        }),
      ]);
      if (requestSeq !== glassboxRequestSeqRef.current) {
        return;
      }
      if (res.data) {
        setGlassbox(res.data);
      }
      setAuthorityPins(pinsRes.pins);
      setCurrentPremiseHash(pinsRes.current_premise_constraint_hash ?? null);
      setGroupPremiseHashes(pinsRes.group_premise_hashes ?? []);
    } catch (err) {
      if (requestSeq !== glassboxRequestSeqRef.current) {
        return;
      }
      reportUiDiagnosticError("ProposalReleaseGate.refreshGlassbox", err);
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      if (requestSeq === glassboxRequestSeqRef.current) {
        setBusy(false);
      }
    }
  }

  useEffect(() => {
    // Receipts, reports and banners belong to one case and revision; never carry them over.
    setReplayReport(null);
    setPoResult(null);
    setIssuanceReceipt(null);
    setStatusMessage(null);
    setStepUpBanner(null);
    if (!caseUuid) {
      // Supersede any request still in flight; it will not clear the busy flag itself.
      glassboxRequestSeqRef.current += 1;
      setBusy(false);
      setGlassbox(null);
      setAuthorityPins([]);
      setCurrentPremiseHash(null);
      setGroupPremiseHashes([]);
      return;
    }
    setGlassbox(null);
    setAuthorityPins([]);
    setCurrentPremiseHash(null);
    setGroupPremiseHashes([]);
    void refreshGlassbox(caseUuid, revisionLabel);
  }, [personaLens, caseUuid, revisionLabel]);

  function handleMutationError(opName: string, err: unknown): void {
    reportUiDiagnosticError(opName, err);
    if (err instanceof ApiHttpError) {
      const code = extractApiErrorCode(err.detailPayload);
      if (err.status === 401 && (code === "STEP_UP_REAUTH_REQUIRED" || err.detail.includes("STEP_UP_REAUTH_REQUIRED"))) {
        setStepUpBanner(
          "Fresh Entra step-up authentication (<= 900s) is required for this high-risk release action. Your session remains active."
        );
        return;
      }
      if (err.status === 503 && code === "AUTH_REVOCATION_STORE_UNAVAILABLE") {
        setErrorMessage("Fail-closed 503: Auth revocation store unavailable. Release action aborted without retry.");
        return;
      }
      if (err.status === 409 && caseUuid) {
        setErrorMessage("409 OCC version conflict detected. Reloaded latest revision state; inspect before retrying.");
        // The reload normally clears the message; here it must stay so the user sees why.
        void refreshGlassbox(caseUuid, revisionLabel, { keepErrorMessage: true });
        return;
      }
    }
    setErrorMessage(err instanceof Error ? err.message : String(err));
  }

  async function handleIssueFrozenQuote(): Promise<void> {
    if (!caseUuid || !glassbox) {
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    setStepUpBanner(null);
    setStatusMessage(null);
    try {
      const receipt = await postIssueFrozenQuote(
        personaLens,
        caseUuid,
        revisionLabel,
        glassbox.strong_etag,
        {
          approval_pins: [],
          client_view_lsn: glassbox.committed_wal_lsn,
          expected_preemption_epoch: glassbox.preemption_epoch,
          idempotency_key: makeClientUuidV4(),
        }
      );
      setIssuanceReceipt(receipt);
      setStatusMessage(
        `Frozen proposal sealed (${receipt.revision_label} · Snapshot ${receipt.snapshot_id.slice(0, 8)} · WORM ${receipt.worm_chain_sha256.slice(0, 12)}…).`
      );
      await refreshGlassbox(caseUuid, revisionLabel);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.issueFrozenQuote", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleProposeAuthorityPin(params: {
    readonly pinKind:
      | "SAFETY_WAIVER_PIN"
      | "STATUTORY_DEVIATION_PIN"
      | "SENIOR_TECHNICAL_REVIEW_PIN"
      | "COMMERCIAL_HOLD_PIN";
    readonly rationaleText: string;
    readonly targetSpecGroupId?: string | null;
  }): Promise<void> {
    if (!caseUuid || !glassbox) {
      return;
    }
    const normalizedGroupId = params.targetSpecGroupId?.trim() || null;
    const matchedGroupHash = normalizedGroupId
      ? groupPremiseHashes.find(([gid]) => gid === normalizedGroupId)?.[1] ?? null
      : null;
    const candidateHash = (matchedGroupHash ?? currentPremiseHash ?? "").trim().toLowerCase();
    if (!/^[0-9a-f]{64}$/.test(candidateHash)) {
      setErrorMessage(
        "Cannot propose authority pin: canonical revision premise constraint hash is not yet available. Refresh Release Gate."
      );
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      await postProposeRevisionAuthorityPin(personaLens, caseUuid, revisionLabel, {
        pin_kind: params.pinKind,
        target_spec_group_id: normalizedGroupId,
        premise_constraint_hash: candidateHash,
        rationale_text: params.rationaleText,
      });
      setStatusMessage(`Proposed ${params.pinKind} — awaiting distinct peer countersign.`);
      await refreshGlassbox(caseUuid, revisionLabel);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.proposePin", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleCountersignAuthorityPin(
    pinId: string,
    expectedPremiseHash: string
  ): Promise<void> {
    if (!caseUuid) {
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      await postCountersignRevisionAuthorityPin(personaLens, caseUuid, revisionLabel, pinId, {
        expected_premise_constraint_hash: expectedPremiseHash,
        countersign_note: "Peer verified technical premises and countersigned.",
      });
      setStatusMessage("Authority pin countersigned and ratified.");
      await refreshGlassbox(caseUuid, revisionLabel);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.countersignPin", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleRejectAuthorityPin(pinId: string, reason: string): Promise<void> {
    if (!caseUuid) {
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      await postRejectRevisionAuthorityPin(personaLens, caseUuid, revisionLabel, pinId, reason);
      setStatusMessage("Authority pin returned for revision.");
      await refreshGlassbox(caseUuid, revisionLabel);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.rejectPin", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleDownloadExport(artifactKind: ExportArtifactKind): Promise<void> {
    if (!caseUuid) {
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      const { blob, filename } = await downloadDemandWormExport(
        personaLens,
        caseUuid,
        revisionLabel,
        artifactKind
      );
      const url = URL.createObjectURL(blob);
      try {
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = filename;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
      } finally {
        // Revoking in the same tick can cancel the download before the browser starts it.
        window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
      }
      setStatusMessage(`Downloaded WORM export ${filename} (${blob.size.toLocaleString("en-IN")} bytes).`);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.downloadExport", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleTriggerOfflineReplay(): Promise<void> {
    if (!caseUuid) {
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      const report = await fetchDemandOfflineReplayVerify(personaLens, caseUuid, revisionLabel);
      setReplayReport(report);
      setStatusMessage(
        `Mode A1 offline replay verified in ${report.elapsed_ms_int} ms (Signature=${report.signature_valid ? "PASS" : "FAIL"}).`
      );
    } catch (err) {
      handleMutationError("ProposalReleaseGate.offlineReplay", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmitPoReconciliation(
    poReferenceNo: string,
    artifactIds: readonly string[]
  ): Promise<void> {
    if (!caseUuid || !glassbox) {
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      const result = await postReconcileWonPo(
        personaLens,
        caseUuid,
        revisionLabel,
        glassbox.strong_etag,
        {
          po_reference_no: poReferenceNo,
          po_artifact_ids: [...artifactIds],
        }
      );
      setPoResult(result);
      setStatusMessage(`Stage S10 PO Reconciliation completed: ${result.verdict}.`);
      await refreshGlassbox(caseUuid, revisionLabel);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.reconcilePo", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleUploadRfiReply(fileList: FileList | null): Promise<void> {
    if (!caseUuid || !fileList || fileList.length === 0) {
      return;
    }
    const { accepted, ignoredNoiseCount, oversizeRejected } = normalizeDemandPickedFileList(fileList);
    if (accepted.length === 0) {
      setErrorMessage(
        `Skipped ${ignoredNoiseCount} unsupported/noise file(s) and ${oversizeRejected.length} oversize file(s) (> 250 MiB).`
      );
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      const hashed = await hashDemandFilesWithWorkerPool(accepted);
      let admittedTotal = 0;
      for (const item of hashed) {
        const receipt = await postDemandStreamArtifact(personaLens, {
          caseUuid,
          rev: revisionLabel,
          file: item.file,
          clientSha256: item.sha256Hex,
          relativePath: item.relativePath,
          isBuyerRfiTrickleReply: true,
        });
        admittedTotal += receipt.admitted_count;
      }
      setStatusMessage(`Uploaded ${hashed.length} Buyer RFI reply file(s) (${admittedTotal} admitted to revision ${revisionLabel}).`);
      await refreshGlassbox(caseUuid, revisionLabel);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.uploadRfiReply", err);
    } finally {
      setBusy(false);
    }
  }

  async function handleForkRevision(): Promise<void> {
    if (!caseUuid || !glassbox) {
      return;
    }
    setBusy(true);
    setErrorMessage(null);
    try {
      const receipt = await postForkDemandQuoteRevision(
        personaLens,
        caseUuid,
        revisionLabel,
        glassbox.strong_etag,
        {
          addendum_artifacts: [],
          fork_rationale: forkRationale.trim() || "Buyer addendum revision fork from Screen 3 Release Gate",
        }
      );
      setForkRationale("");
      setStatusMessage(
        `Stage S9 forked ${receipt.source_revision_label} -> ${receipt.target_revision_label} (carried ${receipt.carried_forward_group_ids.length}, invalidated ${receipt.invalidated_group_ids.length}).`
      );
      onSelectRevision(caseUuid, receipt.target_revision_label);
    } catch (err) {
      handleMutationError("ProposalReleaseGate.forkRevision", err);
    } finally {
      setBusy(false);
    }
  }

  if (!caseUuid) {
    return (
      <section class="ap-card" style={{ padding: "24px", textAlign: "center" }}>
        <h3 style={{ margin: "0 0 8px", fontSize: "15px" }}>No Active Quotation Case Selected</h3>
        <p style={{ margin: "0 0 14px", fontSize: "12.5px", color: "#6E6E73" }}>
          Open an enquiry from Screen 1 (Inbox) to inspect its Proposal Release Gate, WORM exports, Mode A1 replay, and PO reconciliation.
        </p>
        <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={onBackToInbox}>
          Open Screen 1: Enquiries Inbox
        </button>
      </section>
    );
  }

  return (
    <div data-testid="proposal-release-gate-workspace" style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
        <div style={{ fontSize: "12.5px", color: "#6E6E73" }}>
          Active Quote Case <code>{caseUuid.slice(0, 8)}…</code> · Revision <code>{revisionLabel}</code>
        </div>
        <div style={{ display: "flex", gap: "8px" }}>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onOpenCopilot}>
            Back to Screen 2 Co-Pilot
          </button>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" disabled={busy} onClick={() => void refreshGlassbox(caseUuid, revisionLabel)}>
            {busy ? "Syncing…" : "Refresh Release Gate"}
          </button>
        </div>
      </div>

      {stepUpBanner && (
        <div role="alert" style={{ padding: "10px 14px", borderRadius: "10px", background: "#FFFBEB", border: "1px solid #FDE68A", color: "#92400E", fontSize: "12.5px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
          <span>{stepUpBanner}</span>
          <button type="button" class="ap-btn ap-btn-primary ap-btn-sm" onClick={onRequestStepUpReauth}>
            Step-Up Re-Auth Now
          </button>
        </div>
      )}

      {errorMessage && (
        <div role="alert" style={{ padding: "10px 14px", borderRadius: "10px", background: "#FEF2F2", border: "1px solid rgba(215,0,21,0.25)", color: "#B91C1C", fontSize: "12.5px" }}>
          {errorMessage}
        </div>
      )}

      {statusMessage && (
        <div style={{ padding: "10px 14px", borderRadius: "10px", background: "#E8F8EE", border: "1px solid rgba(22,163,74,0.24)", color: "#15803D", fontSize: "12.5px" }}>
          {statusMessage}
        </div>
      )}

      {issuanceReceipt && (
        <div class="ap-card ap-tabular" style={{ padding: "12px 16px", background: "#F0FDF4", fontSize: "12px", color: "#166534" }}>
          <strong>Issued Snapshot:</strong> <code>{issuanceReceipt.snapshot_id}</code> · Key <code>{issuanceReceipt.notary_key_id}</code> · Reproducibility Vector{" "}
          <code>{issuanceReceipt.reproducibility_vector_sha256.slice(0, 16)}…</code> · Issued <code>{issuanceReceipt.issued_at_utc}</code>
        </div>
      )}

      {glassbox && (
        <RfiAndExportReleasePanel
          quoteCaseUuid={caseUuid}
          revisionLabel={revisionLabel}
          lifecycleStage={glassbox.lifecycle_stage}
          committedWalLsn={glassbox.committed_wal_lsn}
          replayReport={replayReport}
          poResult={poResult}
          authorityPins={authorityPins}
          currentPremiseHash={currentPremiseHash}
          groupPremiseHashes={groupPremiseHashes}
          currentActorOid={currentActorOid}
          stepUpAuthAgeSeconds={stepUpAuthAgeSeconds}
          busy={busy}
          onRequestStepUpReauth={onRequestStepUpReauth}
          onIssueFrozenQuote={() => void handleIssueFrozenQuote()}
          onProposeAuthorityPin={(p) => void handleProposeAuthorityPin(p)}
          onCountersignAuthorityPin={(pinId, hash) => void handleCountersignAuthorityPin(pinId, hash)}
          onRejectAuthorityPin={(pinId, reason) => void handleRejectAuthorityPin(pinId, reason)}
          onDownloadExport={(kind) => void handleDownloadExport(kind)}
          onTriggerOfflineReplay={() => void handleTriggerOfflineReplay()}
          onSubmitPoReconciliation={(poRef, ids) => void handleSubmitPoReconciliation(poRef, ids)}
        />
      )}

      {/* Buyer RFI Trickle Reply Upload & Stage S9 Addendum Revision Fork */}
      <section class="ap-card" style={{ padding: "16px 18px", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))", gap: "14px" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          <h4 style={{ margin: 0, fontSize: "13.5px", fontWeight: 600 }}>Buyer RFI Trickle Reply Upload</h4>
          <div style={{ fontSize: "12px", color: "#6E6E73" }}>
            Attach buyer RFI clarifications (<code>is_buyer_rfi_trickle_reply=true</code>) directly into revision <code>{revisionLabel}</code> without invalidating clean SpecGroups.
          </div>
          <input
            type="file"
            multiple
            disabled={busy}
            onChange={(e) => {
              const input = e.target as HTMLInputElement;
              void handleUploadRfiReply(input.files);
              input.value = "";
            }}
          />
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          <h4 style={{ margin: 0, fontSize: "13.5px", fontWeight: 600 }}>Stage S9 Addendum Revision Fork</h4>
          <div style={{ fontSize: "12px", color: "#6E6E73" }}>
            Fork an immutable revision (<code>R0 → R1</code>) preserving unaffected SpecGroups via DAG carry-forward.
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <input
              type="text"
              class="ap-input"
              placeholder="Addendum rationale (e.g. Revised buyer flange rating)"
              value={forkRationale}
              disabled={busy}
              onInput={(e) => setForkRationale((e.target as HTMLInputElement).value)}
              style={{ flex: "1 1 200px", fontSize: "12px" }}
            />
            <button type="button" class="ap-btn ap-btn-secondary ap-btn-sm" disabled={busy || !glassbox} onClick={() => void handleForkRevision()}>
              Fork Next Revision
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
