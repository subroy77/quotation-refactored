/**
 * Block 2 — Real Global Floating Activity Pill (`GlobalActivityPill.tsx` — μ M1-UI).
 *
 * Wired directly to `/api/v1/supply/batches/latest` + `/api/v1/supply/batches/{batch_id}/progress`
 * using `4-Gear` `Weak-ETag 304` + `BroadcastChannel` single-leader tab coordination:
 * - Hidden (`0 px`, `0 req/s`) whenever no real Supply Upload / OCR / Admit job is running.
 * - Survives `F5` refresh by probing `/batches/latest` once on authenticated mount.
 * - Expands to show `In Progress` + `Failed` items first and a collapsed `Completed (N) ›` section.
 * - Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { effect } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import {
  ApiHttpError,
  fetchLatestSupplyUploadBatch,
  fetchSupplyBatchProgressWithEtag,
  postCancelSupplyBatchPending,
} from "../api/client";
import { sessionExpiredSignal, supplyBatchStartedTickSignal } from "../state/coldWakeStore";
import type {
  PersonaLensSelection,
  SupplyBatchProgressSnapshotDto,
  SupplyIngestionJobSummaryDto,
} from "../types/api";

const ACTIVITY_CHANNEL_NAME = "supply-activity-channel-v1";
const GEAR_1_VISIBLE_MS = 1800;
const GEAR_2_HIDDEN_MS = 10000;
const COMPLETED_PREVIEW_CAP = 50;
// How long a tab's claim to be the polling tab lasts without renewal. It is renewed on every
// poll, so it must outlast the slowest poll interval (hidden tab) plus one request.
const LEADER_LEASE_TTL_MS = 25_000;

interface GlobalActivityPillProps {
  authenticated: boolean;
  personaLens: PersonaLensSelection;
}

interface ActivitySyncBroadcast {
  kind: "LEADER_CLAIM" | "SNAPSHOT_SYNC";
  tabId: string;
  leaseUntilMs?: number;
  snapshot?: SupplyBatchProgressSnapshotDto;
  jobs?: SupplyIngestionJobSummaryDto[];
}

function isJobInFlight(status: string): boolean {
  return (
    status === "AWAITING_CLIENT_UPLOAD" ||
    status === "AWAITING_UPLOAD" ||
    status === "QUEUED" ||
    status === "LEASED_RUNNING" ||
    status === "RECEIVED_CLAIM_CHECK" ||
    status === "AIRLOCK_SANITIZING" ||
    status === "EXTRACTING_COORDINATES" ||
    status === "TRIAGING_AUTHORITY" ||
    status === "UPLOADING"
  );
}

function isJobFailed(status: string): boolean {
  return (
    status === "REJECTED_CORRUPT_OR_SECURITY" ||
    status === "QUARANTINED_CORRUPT_OR_SECURITY" ||
    status === "DEAD_LETTER_ERROR" ||
    status === "FAILED"
  );
}

function humanizeJobError(code: string | null): string {
  if (!code) {
    return "Blocked";
  }
  if (code.includes("PASSWORD")) {
    return "Password locked";
  }
  if (code.includes("MAGIC_HEADER")) {
    return "Invalid file signature";
  }
  if (code.includes("SHA256") || code.includes("DIGEST")) {
    return "Checksum mismatch";
  }
  if (code.includes("OVERSIZE")) {
    return "Exceeds 250 MiB limit";
  }
  return code.length > 32 ? `${code.slice(0, 30)}…` : code;
}

export function GlobalActivityPill(props: GlobalActivityPillProps) {
  const { authenticated, personaLens } = props;

  const [snapshot, setSnapshot] = useState<SupplyBatchProgressSnapshotDto | null>(null);
  const [jobsById, setJobsById] = useState<Record<string, SupplyIngestionJobSummaryDto>>({});
  const [expanded, setExpanded] = useState<boolean>(false);
  const [dismissedBatchId, setDismissedBatchId] = useState<string | null>(null);
  const [completionFlashBatchId, setCompletionFlashBatchId] = useState<string | null>(null);
  const [cancelBusy, setCancelBusy] = useState<boolean>(false);
  const [cancelError, setCancelError] = useState<string | null>(null);
  const [completedVisibleCount, setCompletedVisibleCount] = useState<number>(COMPLETED_PREVIEW_CAP);

  const tabIdRef = useRef<string>(`pill-${Math.random().toString(36).slice(2, 10)}`);
  const isLeaderRef = useRef<boolean>(true);
  // Which tab polls, and until when. One tab polls and shares snapshots; the others take over
  // when its lease runs out (the tab was closed or went to sleep).
  const leaderLeaseRef = useRef<{ holder: string | null; untilMs: number }>({ holder: null, untilMs: 0 });
  const activeBatchIdRef = useRef<string | null>(null);
  const snapshotRef = useRef<SupplyBatchProgressSnapshotDto | null>(null);
  const hadInFlightRef = useRef<boolean>(false);
  const flashTimerRef = useRef<number | null>(null);
  const cursorSeqRef = useRef<number>(0);
  const etagRef = useRef<string | null>(null);
  const errCountRef = useRef<number>(0);
  const timerRef = useRef<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const channelRef = useRef<BroadcastChannel | null>(null);

  function stopPolling(): void {
    if (timerRef.current !== null) {
      globalThis.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
  }

  function broadcastLeaderClaim(): void {
    try {
      channelRef.current?.postMessage({
        kind: "LEADER_CLAIM",
        tabId: tabIdRef.current,
        leaseUntilMs: leaderLeaseRef.current.untilMs,
      } satisfies ActivitySyncBroadcast);
    } catch {
      // Channel already closed
    }
  }

  /** Takes or renews the lease unless another tab holds an unexpired one. */
  function claimOrRenewLeadership(force = false): boolean {
    const now = Date.now();
    const lease = leaderLeaseRef.current;
    if (!force && lease.holder && lease.holder !== tabIdRef.current && lease.untilMs > now) {
      isLeaderRef.current = false;
      return false;
    }
    leaderLeaseRef.current = { holder: tabIdRef.current, untilMs: now + LEADER_LEASE_TTL_MS };
    isLeaderRef.current = true;
    broadcastLeaderClaim();
    return true;
  }

  /** As a follower: try to take over once the current leader's lease has run out. */
  function scheduleFollowerTakeover(): void {
    if (timerRef.current !== null) {
      globalThis.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    const snap = snapshotRef.current;
    const batchInFlight = Boolean(activeBatchIdRef.current) && (!snap || (!snap.quiescent && snap.counts.in_flight > 0));
    if (!batchInFlight) {
      return;
    }
    const waitMs = Math.max(0, leaderLeaseRef.current.untilMs - Date.now()) + 250 + Math.floor(Math.random() * 500);
    timerRef.current = globalThis.setTimeout(() => {
      void pollTick(true);
    }, waitMs);
  }

  function applySnapshot(nextSnap: SupplyBatchProgressSnapshotDto, fullReplace: boolean): void {
    const nowIdle = nextSnap.quiescent || nextSnap.counts.in_flight <= 0;
    if (!nowIdle) {
      hadInFlightRef.current = true;
    } else if (hadInFlightRef.current) {
      hadInFlightRef.current = false;
      setCompletionFlashBatchId(nextSnap.batch_id);
      if (flashTimerRef.current !== null) {
        globalThis.clearTimeout(flashTimerRef.current);
      }
      flashTimerRef.current = globalThis.setTimeout(() => {
        setCompletionFlashBatchId((cur) => (cur === nextSnap.batch_id ? null : cur));
      }, 4200);
    }
    activeBatchIdRef.current = nextSnap.batch_id;
    snapshotRef.current = nextSnap;
    cursorSeqRef.current = nextSnap.cursor_seq;
    etagRef.current = nextSnap.weak_etag;
    setSnapshot(nextSnap);
    setJobsById((prev) => {
      const nextMap: Record<string, SupplyIngestionJobSummaryDto> = fullReplace ? {} : { ...prev };
      for (const j of nextSnap.changed_jobs) {
        nextMap[j.job_id] = j;
      }
      return nextMap;
    });
  }

  async function pollTick(forceFull: boolean): Promise<void> {
    const bid = activeBatchIdRef.current;
    if (!authenticated || !bid || sessionExpiredSignal.value?.expired) {
      stopPolling();
      return;
    }
    if (!claimOrRenewLeadership()) {
      stopPolling();
      scheduleFollowerTakeover();
      return;
    }
    if (abortRef.current) {
      abortRef.current.abort();
    }
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      const res = await fetchSupplyBatchProgressWithEtag(bid, {
        sinceSeq: forceFull ? 0 : cursorSeqRef.current,
        ifNoneMatch: forceFull ? null : etagRef.current,
        personaLens,
        signal: ctrl.signal,
      });
      errCountRef.current = 0;

      if (res.kind === "DELTA_200") {
        applySnapshot(res.snapshot, forceFull);
        if (channelRef.current) {
          const msg: ActivitySyncBroadcast = {
            kind: "SNAPSHOT_SYNC",
            tabId: tabIdRef.current,
            leaseUntilMs: leaderLeaseRef.current.untilMs,
            snapshot: res.snapshot,
          };
          channelRef.current.postMessage(msg);
        }
        if (res.snapshot.quiescent || res.snapshot.counts.in_flight <= 0) {
          stopPolling();
          return;
        }
      }
      scheduleNextPoll();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      if ((err instanceof ApiHttpError && err.status === 401) || sessionExpiredSignal.value?.expired) {
        stopPolling();
        return;
      }
      errCountRef.current += 1;
      if (errCountRef.current <= 4) {
        scheduleNextPoll();
      } else {
        stopPolling();
      }
    }
  }

  function scheduleNextPoll(): void {
    if (timerRef.current !== null) {
      globalThis.clearTimeout(timerRef.current);
    }
    const baseMs =
      errCountRef.current > 0
        ? Math.min(12_000, 2000 * errCountRef.current)
        : document.visibilityState === "hidden"
        ? GEAR_2_HIDDEN_MS
        : GEAR_1_VISIBLE_MS;
    timerRef.current = globalThis.setTimeout(() => {
      void pollTick(false);
    }, baseMs);
  }

  async function probeLatestBatch(explicitBatchId?: string | null): Promise<void> {
    if (!authenticated) {
      return;
    }
    try {
      if (explicitBatchId) {
        activeBatchIdRef.current = explicitBatchId;
        setDismissedBatchId(null);
        await pollTick(true);
        return;
      }
      const latest = await fetchLatestSupplyUploadBatch(personaLens);
      const snap = latest.snapshot;
      if (!snap) {
        return;
      }
      if (!snap.quiescent && snap.counts.in_flight > 0) {
        setDismissedBatchId(null);
        applySnapshot(snap, true);
        scheduleNextPoll();
      }
    } catch (probeErr: unknown) {
      // Quietly remain hidden at idle if probe fails, logging diagnostic for gv08
      console.warn("GlobalActivityPill probe failed", probeErr);
    }
  }

  useEffect(() => {
    if (!authenticated) {
      stopPolling();
      setSnapshot(null);
      setJobsById({});
      return;
    }

    if (typeof BroadcastChannel !== "undefined") {
      const ch = new BroadcastChannel(ACTIVITY_CHANNEL_NAME);
      channelRef.current = ch;
      ch.onmessage = (ev: MessageEvent<ActivitySyncBroadcast>) => {
        const data = ev.data;
        if (!data || data.tabId === tabIdRef.current) {
          return;
        }
        const now = Date.now();
        const mine = leaderLeaseRef.current;
        const iHoldLease = mine.holder === tabIdRef.current && mine.untilMs > now;
        if (iHoldLease && tabIdRef.current > data.tabId) {
          // Two tabs claimed at once: the larger id keeps the lease and says so again, so
          // that the other tab stands down.
          broadcastLeaderClaim();
          return;
        }
        leaderLeaseRef.current = {
          holder: data.tabId,
          untilMs: typeof data.leaseUntilMs === "number" ? data.leaseUntilMs : now + LEADER_LEASE_TTL_MS,
        };
        isLeaderRef.current = false;
        stopPolling();
        if (data.kind === "SNAPSHOT_SYNC" && data.snapshot) {
          applySnapshot(data.snapshot, false);
        }
        scheduleFollowerTakeover();
      };
    }

    void probeLatestBatch(null);

    let lastSeenBatchSeq = supplyBatchStartedTickSignal.value.seq;
    const disposeBatchSignal = effect(() => {
      const tick = supplyBatchStartedTickSignal.value;
      if (tick.seq > lastSeenBatchSeq) {
        lastSeenBatchSeq = tick.seq;
        // The tab that started the batch polls for it.
        claimOrRenewLeadership(true);
        void probeLatestBatch(tick.batchId);
      }
    });

    const onVis = (): void => {
      if (sessionExpiredSignal.value?.expired) {
        stopPolling();
        return;
      }
      const curSnap = snapshotRef.current;
      if (document.visibilityState === "visible" && activeBatchIdRef.current && curSnap && !curSnap.quiescent) {
        void pollTick(false);
      }
    };

    document.addEventListener("visibilitychange", onVis);
    return () => {
      stopPolling();
      disposeBatchSignal();
      if (flashTimerRef.current !== null) {
        globalThis.clearTimeout(flashTimerRef.current);
        flashTimerRef.current = null;
      }
      document.removeEventListener("visibilitychange", onVis);
      if (channelRef.current) {
        channelRef.current.close();
        channelRef.current = null;
      }
    };
  }, [authenticated, personaLens]);

  // Hidden (`0 px`, `0 req/s`) at idle or after explicit dismissal (keeps 4s completion confirmation toast!)
  if (!authenticated || !snapshot) {
    return null;
  }
  const isIdleComplete = snapshot.quiescent || snapshot.counts.in_flight <= 0;
  const showingCompletionFlash = completionFlashBatchId === snapshot.batch_id;
  if (dismissedBatchId === snapshot.batch_id) {
    return null;
  }
  if (isIdleComplete && !expanded && !showingCompletionFlash) {
    return null;
  }

  const allJobs = Object.values(jobsById).sort((a, b) => a.item_index - b.item_index);
  const inProgressJobs = allJobs.filter((j) => isJobInFlight(j.status));
  const failedJobs = allJobs.filter((j) => isJobFailed(j.status));
  const completedJobs = allJobs.filter((j) => !isJobInFlight(j.status) && !isJobFailed(j.status));
  const doneCount = Math.max(0, snapshot.counts.total - snapshot.counts.in_flight);

  async function handleCancelPending(): Promise<void> {
    if (!snapshot) {
      return;
    }
    setCancelBusy(true);
    setCancelError(null);
    try {
      await postCancelSupplyBatchPending(personaLens, snapshot.batch_id);
    } catch (err: unknown) {
      setCancelError(err instanceof Error ? err.message : "Could not cancel the pending files.");
    }
    // Show the batch's real state whether or not this tab is the one that polls.
    try {
      const fresh = await fetchSupplyBatchProgressWithEtag(snapshot.batch_id, {
        sinceSeq: 0,
        ifNoneMatch: null,
        personaLens,
      });
      if (fresh.kind === "DELTA_200") {
        applySnapshot(fresh.snapshot, true);
      }
    } catch {
      // The next poll or sync will bring the state.
    } finally {
      setCancelBusy(false);
    }
  }

  return (
    <aside
      data-testid="global-activity-pill"
      aria-label="Live background batch activity"
      class="ap-activity-pill"
    >
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        style={{
          width: "100%",
          background: "transparent",
          border: "none",
          color: "inherit",
          padding: "12px 14px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "12px",
          cursor: "pointer",
          textAlign: "left",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "10px", minWidth: 0 }}>
          <span
            class={isIdleComplete ? "ap-dot ap-dot-green" : "ap-dot ap-dot-blue"}
            style={{ width: "9px", height: "9px" }}
          />
          <div style={{ minWidth: 0 }}>
            <div
              style={{
                fontSize: "12.5px",
                fontWeight: 600,
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
            >
              {isIdleComplete ? "✓ Batch Complete" : snapshot.batch_label || "Processing Supply Batch"}
            </div>
            <div class="ap-tabular" style={{ fontSize: "11.5px", color: "rgba(245,245,247,0.72)" }}>
              {doneCount} / {snapshot.counts.total} done
              {snapshot.counts.in_flight > 0 ? ` · ${snapshot.counts.in_flight} active` : " · Complete"}
            </div>
          </div>
        </div>
        <span style={{ fontSize: "12px", color: "rgba(245,245,247,0.75)" }}>{expanded ? "▾" : "▴"}</span>
      </button>

      {expanded && (
        <div
          style={{
            borderTop: "1px solid rgba(255,255,255,0.10)",
            padding: "10px 14px 12px 14px",
            maxHeight: "280px",
            overflowY: "auto",
            fontSize: "12px",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
          }}
        >
          {failedJobs.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
              <div style={{ fontSize: "11px", fontWeight: 600, color: "#FCA5A5" }}>
                Attention Needed ({failedJobs.length})
              </div>
              {failedJobs.slice(0, 20).map((j) => (
                <div
                  key={j.job_id}
                  style={{ display: "flex", justifyContent: "space-between", gap: "8px", color: "#FECACA" }}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {j.original_filename}
                  </span>
                  <span style={{ flexShrink: 0, fontSize: "11px" }} title={j.error_code ?? undefined}>
                    {humanizeJobError(j.error_code)}
                  </span>
                </div>
              ))}
            </div>
          )}

          {inProgressJobs.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
              <div style={{ fontSize: "11px", fontWeight: 600, color: "#93C5FD" }}>
                In Progress ({inProgressJobs.length})
              </div>
              {inProgressJobs.slice(0, 20).map((j) => (
                <div
                  key={j.job_id}
                  style={{ display: "flex", justifyContent: "space-between", gap: "8px", color: "#E5E7EB" }}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {j.original_filename}
                  </span>
                  <span class="ap-tabular" style={{ flexShrink: 0, fontSize: "11px", color: "#93C5FD" }}>
                    {j.total_units > 0 ? `${j.completed_units}/${j.total_units}p` : "Active"}
                  </span>
                </div>
              ))}
            </div>
          )}

          {completedJobs.length > 0 && (
            <details style={{ color: "rgba(245,245,247,0.78)" }}>
              <summary style={{ cursor: "pointer", fontSize: "11.5px", fontWeight: 600 }}>
                Completed ({completedJobs.length}) ›
              </summary>
              <div style={{ marginTop: "6px", display: "flex", flexDirection: "column", gap: "3px" }}>
                {completedJobs.slice(0, completedVisibleCount).map((j) => (
                  <div
                    key={j.job_id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      gap: "8px",
                      fontSize: "11px",
                      color: "rgba(245,245,247,0.68)",
                    }}
                  >
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {j.original_filename}
                    </span>
                    <span style={{ color: "#86EFAC", flexShrink: 0 }}>Done</span>
                  </div>
                ))}
                {completedJobs.length > completedVisibleCount && (
                  <button
                    type="button"
                    onClick={() => setCompletedVisibleCount((n) => n + COMPLETED_PREVIEW_CAP)}
                    style={{
                      alignSelf: "flex-start",
                      marginTop: "4px",
                      background: "rgba(255,255,255,0.12)",
                      color: "#FFFFFF",
                      border: "none",
                      borderRadius: "6px",
                      padding: "3px 8px",
                      fontSize: "11px",
                      cursor: "pointer",
                    }}
                  >
                    Show more ({completedJobs.length - completedVisibleCount} remaining)
                  </button>
                )}
              </div>
            </details>
          )}

          <div
            style={{
              paddingTop: "6px",
              borderTop: "1px solid rgba(255,255,255,0.10)",
              display: "flex",
              justifyContent: "space-between",
              gap: "8px",
            }}
          >
            {cancelError && (
              <span role="alert" style={{ fontSize: "11px", color: "#FCA5A5" }}>
                Cancel failed: {cancelError}
              </span>
            )}
            {!isIdleComplete ? (
              <button
                type="button"
                disabled={cancelBusy}
                onClick={() => void handleCancelPending()}
                style={{
                  background: "rgba(239,68,68,0.22)",
                  color: "#FCA5A5",
                  border: "1px solid rgba(239,68,68,0.35)",
                  borderRadius: "8px",
                  padding: "4px 10px",
                  fontSize: "11.5px",
                  fontWeight: 600,
                  cursor: cancelBusy ? "wait" : "pointer",
                }}
              >
                {cancelBusy ? "Cancelling…" : "Cancel Pending"}
              </button>
            ) : (
              <span style={{ fontSize: "11px", color: "#86EFAC" }}>All caught up</span>
            )}
            <button
              type="button"
              onClick={() => {
                setDismissedBatchId(snapshot.batch_id);
                setExpanded(false);
              }}
              style={{
                background: "rgba(255,255,255,0.14)",
                color: "#FFFFFF",
                border: "none",
                borderRadius: "8px",
                padding: "4px 10px",
                fontSize: "11.5px",
                cursor: "pointer",
              }}
            >
              Hide
            </button>
          </div>
        </div>
      )}
    </aside>
  );
}
