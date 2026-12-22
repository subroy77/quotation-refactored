/**
 * `Screen 5A` Watched Folders (`Door D3` — `Screen5ADiscoveryTray.tsx` — μ M1-UI).
 *
 * Apple HIG Redesign:
 * - Primary human workflow = SharePoint / OneDrive Watched Library (grey placeholder only; rejects `{...}` / `<...>` templates)
 * - Azure Blob Drop-Zone tucked neatly inside collapsible `Advanced / Automated Drop-Zone ›`
 *   (fixed non-editable `supply-airlock-quarantine/drop-zone/` root + optional subfolder + AzCopy/Portal guide)
 * - Apple Settings On/Off `is_enabled` switch on every saved folder + `Show paused folders` toggle (`006.sql` `REVOKE DELETE` safe)
 * - Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import { hasActiveWorkbenchAuth } from "../auth/pkceOidcClient";
import {
  ApiHttpError,
  fetchDiscoveryTray,
  notifySupplyBatchActivityStarted,
  postAdmitDiscoveryCandidates,
  postDismissDiscoveryCandidate,
  postPollDiscoveryConnectors,
  postUpsertDiscoveryConnector,
} from "../api/client";
import type {
  DiscoveredExternalCandidateDto,
  DiscoveryTrayResponseDto,
  ExternalConnectorDto,
  PersonaLensSelection,
} from "../types/api";
import { ChevronRightIcon, CloseIcon, LockIcon } from "./AppleIcons";
import { GlossarySup } from "./GlossaryTerm";
import {
  evaluateSupplyEpochOccConflict,
  SupplyOccRebaseBanner,
} from "../screens/Screen5SupplyStudio/panels/SupplyOccRebaseBanner";
import type { OccRebaseConflictSnapshot } from "../types/api";

interface Screen5ADiscoveryTrayProps {
  personaLens: PersonaLensSelection;
  tenantId?: string;
  canUploadCatalog: boolean;
  canUploadStatutoryCert: boolean;
  onCandidatesAdmitted?: (batchId: string, admittedCount: number) => void;
}

const BASE_DROP_ZONE_PREFIX = "supply-airlock-quarantine/drop-zone/";
const DISCOVERY_PAGE_SIZE = 50;
const ADMIT_WAVE_CHUNK_SIZE = 25;

const ARTIFACT_CLASS_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "CATALOG_OR_IOM_PDF", label: "Product Brochures & Manuals" },
  { value: "QA_STATUTORY_CERT_PDF", label: "Statutory / Safety Certificates" },
  { value: "CORPORATE_OUTPUT_TEMPLATE", label: "Offer Stationery Templates" },
  { value: "NORMATIVE_STANDARD_SEED", label: "Engineering Standards" },
];

function formatBytesShort(bytes: number): string {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }
  if (bytes >= 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${bytes} B`;
}

function formatArtifactClassPlain(cls: string): string {
  return ARTIFACT_CLASS_OPTIONS.find((o) => o.value === cls)?.label ?? cls;
}

function formatStabilityBadge(c: DiscoveredExternalCandidateDto): {
  label: string;
  bg: string;
  color: string;
} {
  switch (c.stability_state) {
    case "READY_FOR_STEWARD_ADMIT":
      return { label: "Ready", bg: "#E8F8EE", color: "#15803D" };
    case "FLAGGED_DRAFT_UNCHECKED":
      return { label: "Draft / WIP", bg: "#FEF3C7", color: "#B45309" };
    case "COOLING_DOWN_ACTIVE_EDIT":
      return {
        label: `Settling (${Math.max(1, c.seconds_until_ready)}s)`,
        bg: "#F5F5F7",
        color: "#6E6E73",
      };
    case "ADMITTED_TO_STAGE_W1":
      return { label: "Admitted", bg: "#EBF5FF", color: "#0071E3" };
    case "DISMISSED_BY_STEWARD":
      return { label: "Dismissed", bg: "#F5F5F7", color: "#86868B" };
  }
}

export function Screen5ADiscoveryTray(props: Screen5ADiscoveryTrayProps) {
  const { personaLens, tenantId, canUploadCatalog, canUploadStatutoryCert, onCandidatesAdmitted } = props;
  const canManageConnectors = canUploadCatalog || canUploadStatutoryCert;
  const normalizedTenantId = (tenantId ?? "").trim().toLowerCase();
  const tenantDropZonePrefix = normalizedTenantId
    ? `${BASE_DROP_ZONE_PREFIX}${normalizedTenantId}/`
    : BASE_DROP_ZONE_PREFIX;

  const [tray, setTray] = useState<DiscoveryTrayResponseDto | null>(null);
  const [includeResolved, setIncludeResolved] = useState<boolean>(false);
  const [showPausedFolders, setShowPausedFolders] = useState<boolean>(false);
  const [trayOffset, setTrayOffset] = useState<number>(0);
  const [traySearch, setTraySearch] = useState<string>("");
  const [debouncedTraySearch, setDebouncedTraySearch] = useState<string>("");
  const [stateFilter, setStateFilter] = useState<string>("ALL");
  const [loading, setLoading] = useState<boolean>(false);
  const [polling, setPolling] = useState<boolean>(false);
  const [admitting, setAdmitting] = useState<boolean>(false);
  const [admitProgressMsg, setAdmitProgressMsg] = useState<string | null>(null);
  const [savingConnector, setSavingConnector] = useState<boolean>(false);
  const [togglingConnectorId, setTogglingConnectorId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({});
  const [allowDraftOverride, setAllowDraftOverride] = useState<boolean>(false);

  // Primary Human Workflow: SharePoint / OneDrive Watched Folder (empty values, grey placeholders only!)
  const [spDisplayName, setSpDisplayName] = useState<string>("");
  const [spLocator, setSpLocator] = useState<string>("");
  const [spDefaultClass, setSpDefaultClass] = useState<string>("CATALOG_OR_IOM_PDF");

  // Collapsible Advanced / Automated Drop-Zone (ERP/PLM scripts & IT exports only!)
  const [dzDisplayName, setDzDisplayName] = useState<string>("");
  const [dzSubfolder, setDzSubfolder] = useState<string>("");
  const [dzDefaultClass, setDzDefaultClass] = useState<string>("CATALOG_OR_IOM_PDF");

  const [toast, setToast] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [occConflict, setOccConflict] = useState<OccRebaseConflictSnapshot | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedTraySearch(traySearch.trim());
      setTrayOffset(0);
    }, 200);
    return () => window.clearTimeout(t);
  }, [traySearch]);

  useEffect(() => {
    if (!toast) {
      return;
    }
    const t = window.setTimeout(() => setToast(null), 6_000);
    return () => window.clearTimeout(t);
  }, [toast]);

  // Which list the current selection was seeded for, and the candidates already shown in it.
  const selectionViewKeyRef = useRef<string | null>(null);
  const seenCandidateIdsRef = useRef<Set<string>>(new Set());

  function currentTrayViewKey(
    showResolved: boolean = includeResolved,
    offsetVal: number = trayOffset,
    qVal: string = debouncedTraySearch,
    stVal: string = stateFilter
  ): string {
    return [personaLens, showResolved, offsetVal, qVal, stVal].join("|");
  }

  /**
   * Ready files are pre-selected when a list is first shown (first load, another page, another
   * filter). A refresh of the same list keeps the steward's ticks: a file they unchecked stays
   * unchecked. Only files that appear for the first time get the default.
   */
  function seedSelectionFromTray(data: DiscoveryTrayResponseDto, viewKey: string): void {
    const sameView = selectionViewKeyRef.current === viewKey;
    const seenBefore = sameView ? seenCandidateIdsRef.current : new Set<string>();
    selectionViewKeyRef.current = viewKey;
    seenCandidateIdsRef.current = new Set(data.candidates.map((c) => c.candidate_id));
    setSelectedIds((prev) => {
      const nextSel: Record<string, boolean> = {};
      for (const c of data.candidates) {
        const ready = c.stability_state === "READY_FOR_STEWARD_ADMIT";
        if (seenBefore.has(c.candidate_id)) {
          if (prev[c.candidate_id] && ready) {
            nextSel[c.candidate_id] = true;
          }
        } else if (ready) {
          nextSel[c.candidate_id] = true;
        }
      }
      return nextSel;
    });
  }

  async function refreshTray(
    showResolved: boolean = includeResolved,
    offsetVal: number = trayOffset,
    qVal: string = debouncedTraySearch,
    stVal: string = stateFilter
  ): Promise<void> {
    if (!hasActiveWorkbenchAuth()) {
      return;
    }
    setLoading(true);
    setErrorBanner(null);
    try {
      const data = await fetchDiscoveryTray(personaLens, {
        includeResolved: showResolved,
        limit: DISCOVERY_PAGE_SIZE,
        offset: offsetVal,
        q: qVal,
        state: stVal,
      });
      setTray(data);
      seedSelectionFromTray(data, currentTrayViewKey(showResolved, offsetVal, qVal, stVal));
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refreshTray(includeResolved, trayOffset, debouncedTraySearch, stateFilter);
  }, [personaLens, includeResolved, trayOffset, debouncedTraySearch, stateFilter]);

  async function handleSaveSharePointFolder(): Promise<void> {
    const name = spDisplayName.trim();
    const loc = spLocator.trim();
    if (!name) {
      setErrorBanner("Enter a friendly name for your SharePoint or OneDrive library.");
      return;
    }
    if (!loc || loc.includes("{") || loc.includes("}") || loc.includes("<") || loc.includes(">")) {
      setErrorBanner(
        "Replace placeholder tokens like {site_id} or <site-id> with your real SharePoint site and drive IDs."
      );
      return;
    }
    setSavingConnector(true);
    setErrorBanner(null);
    setToast(null);
    try {
      await postUpsertDiscoveryConnector(personaLens, {
        connector_kind: "SHAREPOINT_GRAPH_SITE_DRIVE",
        connector_display_name: name,
        remote_scope_locator: loc,
        default_artifact_class: spDefaultClass,
        is_enabled: true,
      });
      setSpDisplayName("");
      setSpLocator("");
      setToast(`Connected SharePoint folder "${name}".`);
      await refreshTray(includeResolved);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingConnector(false);
    }
  }

  async function handleSaveAutomatedDropZone(): Promise<void> {
    if (!normalizedTenantId) {
      setErrorBanner("Active tenant context required before registering an automated drop-zone.");
      return;
    }
    let cleanSub = dzSubfolder.trim().replace(/^\/+/, "").replace(/\/+$/, "");
    if (cleanSub.toLowerCase().startsWith("supply-airlock-quarantine/drop-zone/")) {
      cleanSub = cleanSub.slice("supply-airlock-quarantine/drop-zone/".length).replace(/^\/+/, "");
    } else if (cleanSub.toLowerCase().startsWith("drop-zone/")) {
      cleanSub = cleanSub.slice("drop-zone/".length).replace(/^\/+/, "");
    }
    if (cleanSub.toLowerCase() === normalizedTenantId) {
      cleanSub = "";
    } else if (cleanSub.toLowerCase().startsWith(`${normalizedTenantId}/`)) {
      cleanSub = cleanSub.slice(normalizedTenantId.length + 1).replace(/^\/+/, "");
    }
    const fullLocator = cleanSub ? `${tenantDropZonePrefix}${cleanSub}/` : tenantDropZonePrefix;
    const name = dzDisplayName.trim() || (cleanSub ? `Automated Drop-Zone (${cleanSub})` : "Automated Drop-Zone");
    setSavingConnector(true);
    setErrorBanner(null);
    setToast(null);
    try {
      await postUpsertDiscoveryConnector(personaLens, {
        connector_kind: "AZURE_BLOB_DROP_ZONE_PREFIX",
        connector_display_name: name,
        remote_scope_locator: fullLocator,
        default_artifact_class: dzDefaultClass,
        is_enabled: true,
      });
      setDzDisplayName("");
      setDzSubfolder("");
      setToast(`Registered automated drop-zone "${name}".`);
      await refreshTray(includeResolved);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingConnector(false);
    }
  }

  async function handleToggleConnectorEnabled(conn: ExternalConnectorDto): Promise<void> {
    if (!canManageConnectors) {
      return;
    }
    setTogglingConnectorId(conn.connector_id);
    setErrorBanner(null);
    setToast(null);
    try {
      const nextEnabled = !conn.is_enabled;
      await postUpsertDiscoveryConnector(personaLens, {
        connector_kind: conn.connector_kind,
        connector_display_name: conn.connector_display_name,
        remote_scope_locator: conn.remote_scope_locator,
        default_artifact_class: conn.default_artifact_class,
        is_enabled: nextEnabled,
      });
      setToast(
        nextEnabled
          ? `Resumed watching "${conn.connector_display_name}".`
          : `Paused "${conn.connector_display_name}" (audit record retained).`
      );
      await refreshTray(includeResolved);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setTogglingConnectorId(null);
    }
  }

  async function handleScanNow(): Promise<void> {
    setPolling(true);
    setErrorBanner(null);
    setToast(null);
    try {
      const data = await postPollDiscoveryConnectors(personaLens, null, includeResolved);
      setTray(data);
      seedSelectionFromTray(data, currentTrayViewKey());
      const rep = data.report;
      setToast(
        `Scanned ${rep.connectors_polled_count} active folder(s) at ₹0 · ${rep.observed_count} file(s) observed · ${rep.dedup_existing_count} unchanged skipped.`
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setPolling(false);
    }
  }

  async function handleAdmitSelected(): Promise<void> {
    const ids = Object.entries(selectedIds)
      .filter(([, checked]) => checked)
      .map(([cid]) => cid);
    if (ids.length === 0) {
      setErrorBanner("Select at least one ready file to admit.");
      return;
    }
    setAdmitting(true);
    setAdmitProgressMsg(null);
    setErrorBanner(null);
    setToast(null);
    let totalAdmitted = 0;
    let firstBatchId = "";
    try {
      const totalWaves = Math.ceil(ids.length / ADMIT_WAVE_CHUNK_SIZE);
      for (let i = 0; i < ids.length; i += ADMIT_WAVE_CHUNK_SIZE) {
        const wave = ids.slice(i, i + ADMIT_WAVE_CHUNK_SIZE);
        const waveNum = Math.floor(i / ADMIT_WAVE_CHUNK_SIZE) + 1;
        if (totalWaves > 1) {
          setAdmitProgressMsg(`Admitting wave ${waveNum} of ${totalWaves} (${totalAdmitted}/${ids.length})…`);
        }
        const res = await postAdmitDiscoveryCandidates(personaLens, {
          candidate_ids: wave,
          allow_draft_override: allowDraftOverride,
        });
        const adm = res.admission;
        totalAdmitted += adm.admitted_count;
        if (!firstBatchId && adm.batch_id) {
          firstBatchId = adm.batch_id;
          notifySupplyBatchActivityStarted(adm.batch_id);
        }
      }
      setToast(
        `Admitted ${totalAdmitted} file(s) into Library${firstBatchId ? ` (batch ${firstBatchId.slice(0, 8)}…)` : ""}.`
      );
      if (onCandidatesAdmitted && firstBatchId) {
        onCandidatesAdmitted(firstBatchId, totalAdmitted);
      }
      await refreshTray(includeResolved, 0, debouncedTraySearch, stateFilter);
      setTrayOffset(0);
    } catch (err) {
      // Earlier waves may already be admitted. Say so, tell the parent about the batch that
      // started, and reload the list so those files are no longer shown as selected.
      const partial =
        totalAdmitted > 0 ? ` ${totalAdmitted} of ${ids.length} file(s) were admitted before the failure.` : "";
      const occ = evaluateSupplyEpochOccConflict(err, "Watched Folder Admit");
      let failureText: string | null = null;
      if (occ) {
        setOccConflict(occ);
        failureText = partial ? `Admit stopped part-way.${partial}` : null;
      } else if (err instanceof ApiHttpError && err.status === 409) {
        failureText = `${err.message}${partial}`;
      } else {
        failureText = `${err instanceof Error ? err.message : String(err)}${partial}`;
      }
      if (totalAdmitted > 0) {
        if (onCandidatesAdmitted && firstBatchId) {
          onCandidatesAdmitted(firstBatchId, totalAdmitted);
        }
        // `refreshTray` clears the banner when it starts, so the message is set after it.
        await refreshTray(includeResolved, trayOffset, debouncedTraySearch, stateFilter);
      }
      if (failureText) {
        setErrorBanner(failureText);
      }
    } finally {
      setAdmitting(false);
      setAdmitProgressMsg(null);
    }
  }

  async function handleDismiss(cand: DiscoveredExternalCandidateDto): Promise<void> {
    setErrorBanner(null);
    setToast(null);
    try {
      await postDismissDiscoveryCandidate(personaLens, cand.candidate_id, "STEWARD_DISMISSED_FROM_WATCHED_FOLDERS");
      setToast(`Dismissed "${cand.original_filename}".`);
      await refreshTray(includeResolved);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    }
  }

  const allConnectors = tray?.connectors ?? [];
  const activeCount = allConnectors.filter((c) => c.is_enabled).length;
  const pausedCount = allConnectors.length - activeCount;
  const visibleConnectors = showPausedFolders ? allConnectors : allConnectors.filter((c) => c.is_enabled);
  const candidates = tray?.candidates ?? [];
  const summary = tray?.summary;

  const selectedCandidateList = candidates.filter((c) => Boolean(selectedIds[c.candidate_id]));
  const selectedDraftCount = selectedCandidateList.filter(
    (c) => c.stability_state === "FLAGGED_DRAFT_UNCHECKED"
  ).length;

  return (
    <div data-testid="watched-folders-view" style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
      {/* Alerts (Auto-dismissing Toast + Dismissible Error Banner) */}
      {toast && (
        <div
          style={{
            padding: "11px 14px",
            borderRadius: "12px",
            background: "#E8F8EE",
            color: "#15803D",
            fontSize: "13px",
            fontWeight: 500,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
          }}
        >
          <span>{toast}</span>
          <button
            type="button"
            aria-label="Dismiss notice"
            onClick={() => setToast(null)}
            style={{ background: "transparent", border: "none", color: "#15803D", cursor: "pointer", display: "inline-flex", padding: "2px" }}
          >
            <CloseIcon size={14} />
          </button>
        </div>
      )}

      {occConflict && (
        <SupplyOccRebaseBanner
          conflict={occConflict}
          isReloading={loading}
          onReloadSnapshot={() => {
            setOccConflict(null);
            void refreshTray(includeResolved, trayOffset, debouncedTraySearch, stateFilter);
          }}
          onDismiss={() => setOccConflict(null)}
        />
      )}

      {errorBanner && (
        <div
          role="alert"
          style={{
            padding: "11px 14px",
            borderRadius: "12px",
            background: "#FEF2F2",
            border: "1px solid rgba(215,0,21,0.2)",
            color: "#D70015",
            fontSize: "13px",
            fontWeight: 500,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
          }}
        >
          <span>{errorBanner}</span>
          <button
            type="button"
            aria-label="Dismiss alert"
            onClick={() => setErrorBanner(null)}
            style={{ background: "transparent", border: "none", color: "#D70015", cursor: "pointer", display: "inline-flex", padding: "2px" }}
          >
            <CloseIcon size={14} />
          </button>
        </div>
      )}

      {/* 1. Primary Human Workflow: SharePoint / OneDrive Watched Folder */}
      <section class="ap-card" style={{ padding: "20px", display: "flex", flexDirection: "column", gap: "14px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600, color: "#1D1D1F" }}>
              Connect SharePoint or OneDrive Folder
              <GlossarySup term="DISCOVERY_TRAY_D3" />
            </h2>
            <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
              Watches engineering document libraries at ₹0 OCR. Waits a 120s quiet window
              <GlossarySup term="QUIET_WINDOW_DEBOUNCE" /> and flags draft filenames before you admit files.
            </p>
          </div>
          <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
            {!canManageConnectors && (
              <span style={{ display: "inline-flex", alignItems: "center", gap: "5px", fontSize: "12px", color: "#6E6E73", background: "#F5F5F7", padding: "5px 10px", borderRadius: "999px" }}>
                <LockIcon size={12} />
                <span>Read-Only Lens</span>
              </span>
            )}
            <button
              type="button"
              data-testid="scan-now-btn"
              disabled={polling || !canManageConnectors}
              onClick={() => void handleScanNow()}
              class="ap-btn ap-btn-ghost ap-btn-sm"
            >
              {polling ? "Scanning…" : "Scan Now · ₹0"}
            </button>
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "12px", alignItems: "end" }}>
          <label style={{ display: "flex", flexDirection: "column", gap: "5px", fontSize: "12px", fontWeight: 500, color: "#424245" }}>
            Folder Display Name
            <input
              type="text"
              class="ap-input"
              value={spDisplayName}
              placeholder="e.g. Engineering Catalog Library"
              disabled={!canManageConnectors}
              onInput={(e) => setSpDisplayName((e.target as HTMLInputElement).value)}
            />
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: "5px", fontSize: "12px", fontWeight: 500, color: "#424245" }}>
            SharePoint Library Locator
            <input
              type="text"
              data-testid="sharepoint-locator-input"
              class="ap-input"
              style={{ fontFamily: "var(--ap-mono)", fontSize: "12px" }}
              value={spLocator}
              placeholder="sites/<site-id>/drives/<drive-id>"
              disabled={!canManageConnectors}
              onInput={(e) => setSpLocator((e.target as HTMLInputElement).value)}
            />
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: "5px", fontSize: "12px", fontWeight: 500, color: "#424245" }}>
            Document Type
            <select
              class="ap-select"
              value={spDefaultClass}
              disabled={!canManageConnectors}
              onChange={(e) => setSpDefaultClass((e.target as HTMLSelectElement).value)}
            >
              {ARTIFACT_CLASS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
          <span style={{ fontSize: "12px", color: "#6E6E73" }}>
            Requires IT Microsoft Graph <code style={{ fontFamily: "var(--ap-mono)", fontSize: "11px" }}>Sites.Selected</code> read permission on the target site.
          </span>
          <button
            type="button"
            data-testid="add-sharepoint-folder-btn"
            disabled={savingConnector || !canManageConnectors}
            onClick={() => void handleSaveSharePointFolder()}
            class="ap-btn ap-btn-primary ap-btn-sm"
          >
            {savingConnector ? "Saving…" : "Add Watched Folder"}
          </button>
        </div>
      </section>

      {/* 2. Configured Folders with Apple Settings On/Off Switches */}
      <section class="ap-list" data-testid="configured-folders-list">
        <div
          style={{
            padding: "12px 16px",
            background: "#FBFBFD",
            borderBottom: "1px solid rgba(0,0,0,0.06)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
            fontSize: "12.5px",
          }}
        >
          <span class="ap-tabular" style={{ fontWeight: 600, color: "#1D1D1F" }}>
            Configured Folders ({activeCount} active{pausedCount > 0 ? ` · ${pausedCount} paused` : ""})
          </span>
          {pausedCount > 0 && (
            <div style={{ display: "inline-flex", alignItems: "center", gap: "8px", color: "#6E6E73", fontSize: "12px" }}>
              <button
                type="button"
                role="switch"
                aria-checked={showPausedFolders}
                aria-label="Show paused folders"
                onClick={() => setShowPausedFolders((v) => !v)}
                class={`ap-switch ap-switch-sm${showPausedFolders ? " on" : ""}`}
              />
              <span>Show paused folders ({pausedCount})</span>
            </div>
          )}
        </div>

        {visibleConnectors.length === 0 ? (
          <div style={{ padding: "18px 16px", fontSize: "13px", color: "#6E6E73" }}>
            {allConnectors.length === 0
              ? "No folders watched yet. Connect a SharePoint library above to discover brochure updates automatically."
              : "All configured folders are currently paused. Check 'Show paused folders' to re-enable one."}
          </div>
        ) : (
          visibleConnectors.map((conn) => {
            const isSharePoint = conn.connector_kind === "SHAREPOINT_GRAPH_SITE_DRIVE";
            const busy = togglingConnectorId === conn.connector_id;
            return (
              <div
                key={conn.connector_id}
                class="ap-list-row"
                style={{ opacity: conn.is_enabled ? 1 : 0.62 }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <span style={{ fontSize: "13.5px", fontWeight: 600, color: "#1D1D1F" }}>
                      {conn.connector_display_name}
                    </span>
                    <span
                      style={{
                        fontSize: "11px",
                        fontWeight: 600,
                        padding: "2px 8px",
                        borderRadius: "999px",
                        background: isSharePoint ? "#EBF5FF" : "#F5F5F7",
                        color: isSharePoint ? "#0071E3" : "#6E6E73",
                      }}
                    >
                      {isSharePoint ? "SharePoint" : "Automated Drop-Zone"}
                    </span>
                  </div>
                  <div
                    style={{
                      fontSize: "11.5px",
                      color: "#6E6E73",
                      fontFamily: "var(--ap-mono)",
                      marginTop: "3px",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {conn.remote_scope_locator}
                    {conn.last_polled_at_utc ? ` · Last scan ${conn.last_polled_at_utc.slice(0, 16).replace("T", " ")}Z` : ""}
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: "10px", flexShrink: 0 }}>
                  <span style={{ fontSize: "12px", fontWeight: 600, color: conn.is_enabled ? "#16A34A" : "#86868B" }}>
                    {conn.is_enabled ? "Active" : "Paused"}
                  </span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={conn.is_enabled}
                    aria-label={`Toggle ${conn.connector_display_name}`}
                    disabled={!canManageConnectors || busy}
                    onClick={() => void handleToggleConnectorEnabled(conn)}
                    class={`ap-switch${conn.is_enabled ? " on" : ""}`}
                    title={conn.is_enabled ? "Pause watching this folder" : "Resume watching this folder"}
                  />
                </div>
              </div>
            );
          })
        )}
      </section>

      {/* 3. Discovered Files Staging Tray */}
      <section class="ap-card" style={{ padding: "20px", display: "flex", flexDirection: "column", gap: "14px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "15.5px", fontWeight: 600 }}>Discovered Updates</h2>
            <div class="ap-tabular" style={{ fontSize: "12.5px", color: "#6E6E73", marginTop: "2px" }}>
              {summary?.ready_count ?? 0} ready · {summary?.flagged_draft_count ?? 0} drafts ·{" "}
              {summary?.cooling_down_count ?? 0} settling (&lt;120s) · {summary?.admitted_count ?? 0} admitted
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            <div style={{ display: "inline-flex", alignItems: "center", gap: "7px", fontSize: "12px", color: "#6E6E73" }}>
              <button
                type="button"
                role="switch"
                aria-checked={includeResolved}
                aria-label="Show history"
                onClick={() => {
                  setIncludeResolved((v) => !v);
                  setTrayOffset(0);
                }}
                class={`ap-switch ap-switch-sm${includeResolved ? " on" : ""}`}
              />
              <span>Show history</span>
            </div>
            {candidates.some((c) => c.stability_state === "READY_FOR_STEWARD_ADMIT") && canManageConnectors && (
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                onClick={() => {
                  const nextSel: Record<string, boolean> = {};
                  for (const c of candidates) {
                    if (c.stability_state === "READY_FOR_STEWARD_ADMIT") {
                      nextSel[c.candidate_id] = true;
                    }
                  }
                  setSelectedIds(nextSel);
                }}
              >
                Select All Ready
              </button>
            )}
            {selectedCandidateList.length > 0 && canManageConnectors && (
              <button
                type="button"
                disabled={admitting || (selectedDraftCount > 0 && !allowDraftOverride)}
                onClick={() => void handleAdmitSelected()}
                class="ap-btn ap-btn-green ap-btn-sm"
              >
                {admitting ? (admitProgressMsg ?? "Admitting…") : `Admit Selected (${selectedCandidateList.length})`}
              </button>
            )}
          </div>
        </div>

        {/* Search & State Filter Bar (Server-Paginated Part 2D) */}
        {((summary?.total_count ?? 0) > 0 || traySearch || stateFilter !== "ALL") && (
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "10px" }}>
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              {(
                [
                  { id: "ALL", label: "All" },
                  { id: "READY_FOR_STEWARD_ADMIT", label: `Ready (${summary?.ready_count ?? 0})` },
                  { id: "FLAGGED_DRAFT_UNCHECKED", label: `Drafts (${summary?.flagged_draft_count ?? 0})` },
                  { id: "COOLING_DOWN_ACTIVE_EDIT", label: `Settling (${summary?.cooling_down_count ?? 0})` },
                ] as const
              ).map((pill) => (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => {
                    setStateFilter(pill.id);
                    setTrayOffset(0);
                  }}
                  class="ap-tabular"
                  style={{
                    border: "none",
                    borderRadius: "999px",
                    padding: "4px 11px",
                    fontSize: "12px",
                    fontWeight: 600,
                    cursor: "pointer",
                    background: stateFilter === pill.id ? "#1D1D1F" : "rgba(0,0,0,0.06)",
                    color: stateFilter === pill.id ? "#FFFFFF" : "#424245",
                  }}
                >
                  {pill.label}
                </button>
              ))}
            </div>
            <input
              type="search"
              data-search-input="true"
              class="ap-input"
              value={traySearch}
              placeholder="Search filename or folder… (/)"
              onInput={(e) => setTraySearch((e.target as HTMLInputElement).value)}
              style={{ width: "min(250px, 100%)", fontSize: "12px", padding: "5px 10px", background: "#FFFFFF" }}
            />
          </div>
        )}

        {selectedDraftCount > 0 && (
          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: "8px",
              padding: "10px 12px",
              borderRadius: "10px",
              background: "#FEF3C7",
              color: "#92400E",
              fontSize: "12.5px",
              fontWeight: 500,
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={allowDraftOverride}
              onChange={(e) => setAllowDraftOverride((e.target as HTMLInputElement).checked)}
            />
            Confirm admitting {selectedDraftCount} draft/WIP filename(s) anyway
          </label>
        )}

        {loading && !tray ? (
          <div style={{ padding: "18px", fontSize: "13px", color: "#6E6E73" }}>Loading watched folders…</div>
        ) : candidates.length === 0 ? (
          <div style={{ padding: "20px", borderRadius: "12px", background: "#F5F5F7", fontSize: "13px", color: "#6E6E73", textAlign: "center" }}>
            No new files waiting in watched folders. Click <strong>Scan Now · ₹0</strong> after adding files.
          </div>
        ) : (
          <>
            <div style={{ borderTop: "1px solid rgba(0,0,0,0.06)", margin: "0 -20px" }}>
              {candidates.map((cand) => {
                const badge = formatStabilityBadge(cand);
                const selectable =
                  cand.stability_state === "READY_FOR_STEWARD_ADMIT" ||
                  cand.stability_state === "FLAGGED_DRAFT_UNCHECKED";
                const dismissable = selectable || cand.stability_state === "COOLING_DOWN_ACTIVE_EDIT";
                const checked = Boolean(selectedIds[cand.candidate_id]);

                return (
                  <div key={cand.candidate_id} class="ap-list-row" style={{ padding: "12px 20px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "12px", minWidth: 0 }}>
                      <input
                        type="checkbox"
                        disabled={!selectable || !canManageConnectors}
                        checked={checked}
                        onChange={(e) => {
                          const isChecked = (e.target as HTMLInputElement).checked;
                          setSelectedIds((prev) => ({ ...prev, [cand.candidate_id]: isChecked }));
                        }}
                      />
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: "13.5px", fontWeight: 500, color: "#1D1D1F", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {cand.original_filename}
                        </div>
                        <div class="ap-tabular" style={{ fontSize: "12px", color: "#6E6E73" }}>
                          {formatArtifactClassPlain(cand.artifact_class)} · {formatBytesShort(cand.declared_byte_size)} ·{" "}
                          {cand.relative_folder_path || "/"}
                        </div>
                      </div>
                    </div>

                    <div style={{ display: "flex", alignItems: "center", gap: "10px", flexShrink: 0 }}>
                      <span
                        style={{
                          fontSize: "11.5px",
                          fontWeight: 600,
                          padding: "3px 9px",
                          borderRadius: "999px",
                          background: badge.bg,
                          color: badge.color,
                        }}
                      >
                        {badge.label}
                      </span>
                      {dismissable && canManageConnectors && (
                        <button
                          type="button"
                          class="ap-btn ap-btn-ghost ap-btn-sm"
                          onClick={() => void handleDismiss(cand)}
                        >
                          Dismiss
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {((tray?.filtered_count ?? candidates.length) > DISCOVERY_PAGE_SIZE || trayOffset > 0) && (
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: "8px", borderTop: "1px solid rgba(0,0,0,0.06)", fontSize: "12px", color: "#6E6E73" }}>
                <span class="ap-tabular">
                  Showing {trayOffset + 1}–{trayOffset + candidates.length} of {tray?.filtered_count ?? candidates.length}
                </span>
                <div style={{ display: "flex", gap: "8px" }}>
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={trayOffset <= 0 || loading}
                    onClick={() => setTrayOffset((o) => Math.max(0, o - DISCOVERY_PAGE_SIZE))}
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    class="ap-btn ap-btn-ghost ap-btn-sm"
                    disabled={!tray?.has_more || loading}
                    onClick={() => setTrayOffset((o) => o + DISCOVERY_PAGE_SIZE)}
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </section>

      {/* 4. EXPLICIT USER RULE: Azure Blob Drop-Zone tucked neatly under Advanced / Automated Drop-Zone */}
      <details class="ap-details" data-testid="advanced-automated-dropzone-disclosure">
        <summary>
          <span>Advanced / Automated Drop-Zone (ERP, PLM &amp; IT Exports Only)</span>
          <span class="ap-chevron" style={{ color: "#6E6E73" }}>
            <ChevronRightIcon size={14} />
          </span>
        </summary>
        <div
          style={{
            marginTop: "12px",
            paddingTop: "12px",
            borderTop: "1px solid rgba(0,0,0,0.06)",
            display: "flex",
            flexDirection: "column",
            gap: "12px",
            fontSize: "12.5px",
            color: "#424245",
          }}
        >
          <p style={{ margin: 0, lineHeight: 1.5, color: "#6E6E73" }}>
            Use an Azure Blob Drop-Zone only for automated ERP/PLM exports, AzCopy jobs, or Managed Identity pipelines —
            not for day-to-day human uploads (use <strong>Library</strong> drag-and-drop or <strong>SharePoint</strong> above).
          </p>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "10px", alignItems: "end" }}>
            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px", fontWeight: 500 }}>
              Label
              <input
                type="text"
                class="ap-input"
                value={dzDisplayName}
                placeholder="e.g. ERP Nightly QA Certs"
                disabled={!canManageConnectors}
                onInput={(e) => setDzDisplayName((e.target as HTMLInputElement).value)}
              />
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px", fontWeight: 500 }}>
              Drop-Zone Folder Path (Fixed Quarantine Root)
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  border: "1px solid rgba(0,0,0,0.14)",
                  borderRadius: "10px",
                  overflow: "hidden",
                  background: "#FFFFFF",
                }}
              >
                <span
                  style={{
                    background: "#F5F5F7",
                    color: "#6E6E73",
                    fontFamily: "var(--ap-mono)",
                    fontSize: "11.5px",
                    padding: "8px 10px",
                    borderRight: "1px solid rgba(0,0,0,0.08)",
                    whiteSpace: "nowrap",
                  }}
                >
                  {tenantDropZonePrefix}
                </span>
                <input
                  type="text"
                  value={dzSubfolder}
                  placeholder="optional-subfolder"
                  disabled={!canManageConnectors}
                  onInput={(e) => setDzSubfolder((e.target as HTMLInputElement).value)}
                  style={{
                    border: "none",
                    outline: "none",
                    padding: "7px 10px",
                    fontSize: "12.5px",
                    width: "100%",
                    fontFamily: "var(--ap-mono)",
                  }}
                />
              </div>
            </label>

            <label style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "12px", fontWeight: 500 }}>
              Document Type
              <select
                class="ap-select"
                value={dzDefaultClass}
                disabled={!canManageConnectors}
                onChange={(e) => setDzDefaultClass((e.target as HTMLSelectElement).value)}
              >
                {ARTIFACT_CLASS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
            <span style={{ fontSize: "11.5px", color: "#6E6E73" }}>
              IT upload path: Azure Storage Explorer / <code style={{ fontFamily: "var(--ap-mono)" }}>azcopy copy</code> to container{" "}
              <code style={{ fontFamily: "var(--ap-mono)" }}>supply-airlock-quarantine</code> under{" "}
              <code style={{ fontFamily: "var(--ap-mono)" }}>{`drop-zone/${normalizedTenantId || "<tenant-id>"}/`}</code>.
            </span>
            <button
              type="button"
              data-testid="register-dropzone-btn"
              disabled={savingConnector || !canManageConnectors}
              onClick={() => void handleSaveAutomatedDropZone()}
              class="ap-btn ap-btn-ghost ap-btn-sm"
            >
              {savingConnector ? "Saving…" : "Register Automated Drop-Zone"}
            </button>
          </div>
        </div>
      </details>
    </div>
  );
}
