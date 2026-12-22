/**
 * Scale-to-Zero `4-Gear` `Weak-ETag` (`304`) + `since_seq` Batch Progress Strip (`AdaptiveBatchPoller.tsx` — CA-03).
 *
 * Hardened Guardrails (`G-Test 4` & `FG-15`):
 * 1. `4-Gear` State Machine (`Q-S1P-12`):
 *    - `GEAR_1_ACTIVE_1500MS` (`1,500 ms` when `document.visibilityState === "visible"` & `in_flight > 0`)
 *    - `GEAR_2_HIDDEN_10000MS` (`10,000 ms` when tab hidden & `in_flight > 0`)
 *    - `GEAR_3_QUIESCENT_HALTED_0RPS` (`0 req/s` timer disarmed completely once terminal `since_seq = 0` sweep confirms `quiescent`)
 *    - `GEAR_4_FAULT_BACKOFF` (`1.5s -> 3s -> 6s -> 12s` exponential backoff on transient blips)
 * 2. Visibility / Reconnect & MVCC Out-of-Order Sequence Reconciliation:
 *    - Listens to `visibilitychange` and `online`, cancels overlapping fetches via `AbortController`, and runs a full
 *      `since_seq = 0` (`If-None-Match` omitted) pass after `>= 30s` sleep/offline AND on the single terminal transition
 *      to `quiescent === true` so out-of-order commits (`seq=11` committed `1 ms` before `seq=10`) never drop a row.
 * 3. Multi-Tab Single-Leader Polling (`BroadcastChannel("quotation-batch-progress-v1")` + Server `/batches/latest`):
 *    - Zero browser disk storage (`100%` compliant with `FG-15`).
 *    - Elects `1` leader tab (`3,500 ms` heartbeat lease) so `N` open tabs share `1x` HTTP rate and halt at `0 req/s` together.
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  ApiHttpError,
  fetchLatestPlatformBatch,
  fetchPlatformBatchProgressWithEtag,
  postStartTestHeartbeatBatch,
} from "../api/client";
import { sessionExpiredSignal } from "../state/coldWakeStore";
import type {
  AdaptivePollerGearCode,
  BatchExecutionModeCode,
  BatchProgressCountsDto,
  BatchProgressSnapshotDto,
  FencedJobItemDto,
  PersonaLensSelection,
} from "../types/api";

export const BATCH_BROADCAST_CHANNEL_NAME = "quotation-batch-progress-v1";
export const LEADER_LEASE_TTL_MS = 3500;
export const SLEEP_FULL_RESYNC_THRESHOLD_MS = 30000;

export function computePollerGearAndDelayMs(
  quiescent: boolean,
  tabVisible: boolean,
  consecutiveErrors: number
): { gear: AdaptivePollerGearCode; delayMs: number } {
  if (consecutiveErrors > 0) {
    const shift = Math.min(consecutiveErrors - 1, 3);
    return {
      gear: "GEAR_4_FAULT_BACKOFF",
      delayMs: 1500 * Math.pow(2, shift),
    };
  }
  if (quiescent) {
    return {
      gear: "GEAR_3_QUIESCENT_HALTED_0RPS",
      delayMs: 0,
    };
  }
  if (!tabVisible) {
    return {
      gear: "GEAR_2_HIDDEN_10000MS",
      delayMs: 10000,
    };
  }
  return {
    gear: "GEAR_1_ACTIVE_1500MS",
    delayMs: 1500,
  };
}

export function shouldForceFullSweepSinceZero(params: {
  hasInitialSnapshot: boolean;
  hiddenDurationMs: number;
  reconnectedOnline: boolean;
  enteringTerminalQuiescence: boolean;
  terminalReconciled: boolean;
}): boolean {
  if (!params.hasInitialSnapshot) {
    return true;
  }
  if (params.reconnectedOnline || params.hiddenDurationMs >= SLEEP_FULL_RESYNC_THRESHOLD_MS) {
    return true;
  }
  if (params.enteringTerminalQuiescence && !params.terminalReconciled) {
    return true;
  }
  return false;
}

export function mergeBatchDeltaRows(
  existingJobs: readonly FencedJobItemDto[],
  changedJobs: readonly FencedJobItemDto[]
): FencedJobItemDto[] {
  const byId = new Map<string, FencedJobItemDto>();
  for (const job of existingJobs) {
    byId.set(job.job_id, job);
  }
  for (const delta of changedJobs) {
    byId.set(delta.job_id, delta);
  }
  return Array.from(byId.values()).sort((a, b) => a.item_index - b.item_index);
}

type CrossTabBatchMessage =
  | {
      type: "LEADER_CLAIM";
      tabId: string;
      batchId: string;
      leaseUntilEpochMs: number;
    }
  | {
      type: "LEADER_RESIGN";
      tabId: string;
      batchId: string;
    }
  | {
      type: "BATCH_SYNC";
      tabId: string;
      batchId: string;
      batchLabel: string;
      executionMode: string;
      cursorSeq: number;
      weakEtag: string;
      quiescent: boolean;
      terminalReconciled: boolean;
      counts: BatchProgressCountsDto;
      jobs: FencedJobItemDto[];
      delta200Count: number;
      notModified304Count: number;
      leaseUntilEpochMs: number;
    };

interface AdaptiveBatchPollerProps {
  personaLens: PersonaLensSelection;
  surfaceLabel: string;
}

function createTabId(): string {
  const rand = Math.random().toString(36).slice(2, 10);
  return `tab-${Date.now().toString(36)}-${rand}`;
}

export function AdaptiveBatchPoller(props: AdaptiveBatchPollerProps) {
  const { personaLens, surfaceLabel } = props;

  const [batchId, setBatchId] = useState<string | null>(null);
  const [batchLabel, setBatchLabel] = useState<string>("");
  const [executionMode, setExecutionMode] = useState<string>("INSTANT_DRAIN");
  const [cursorSeq, setCursorSeq] = useState<number>(0);
  const [weakEtag, setWeakEtag] = useState<string | null>(null);
  const [quiescent, setQuiescent] = useState<boolean>(true);
  const [terminalReconciled, setTerminalReconciled] = useState<boolean>(true);
  const [counts, setCounts] = useState<BatchProgressCountsDto | null>(null);
  const [jobs, setJobs] = useState<FencedJobItemDto[]>([]);
  const [gear, setGear] = useState<AdaptivePollerGearCode>("GEAR_3_QUIESCENT_HALTED_0RPS");
  const [isLeaderTab, setIsLeaderTab] = useState<boolean>(true);
  const [delta200Count, setDelta200Count] = useState<number>(0);
  const [notModified304Count, setNotModified304Count] = useState<number>(0);
  const [includePoisonItem, setIncludePoisonItem] = useState<boolean>(false);
  const [enqueueBusy, setEnqueueBusy] = useState<boolean>(false);
  const [pollError, setPollError] = useState<string | null>(null);

  const tabIdRef = useRef<string>(createTabId());
  const channelRef = useRef<BroadcastChannel | null>(null);
  const leaderStateRef = useRef<{ holderTabId: string | null; leaseUntilMs: number }>({
    holderTabId: null,
    leaseUntilMs: 0,
  });
  const hiddenSinceMsRef = useRef<number | null>(null);
  const abortCtrlRef = useRef<AbortController | null>(null);
  const timerIdRef = useRef<number | null>(null);
  const stateRef = useRef({
    batchId: null as string | null,
    batchLabel: "",
    executionMode: "INSTANT_DRAIN",
    cursorSeq: 0,
    weakEtag: null as string | null,
    quiescent: true,
    terminalReconciled: true,
    counts: null as BatchProgressCountsDto | null,
    jobs: [] as FencedJobItemDto[],
    delta200Count: 0,
    notModified304Count: 0,
    consecutiveErrors: 0,
  });

  function clearScheduledTimer(): void {
    if (timerIdRef.current !== null) {
      window.clearTimeout(timerIdRef.current);
      timerIdRef.current = null;
    }
  }

  function abortInFlightFetch(): void {
    if (abortCtrlRef.current !== null) {
      abortCtrlRef.current.abort();
      abortCtrlRef.current = null;
    }
  }

  function applySnapshotToState(
    snap: BatchProgressSnapshotDto,
    options: { fullReplace: boolean; markTerminalReconciled: boolean; bumpDeltaCounter: boolean }
  ): void {
    const mergedJobs = options.fullReplace
      ? [...snap.changed_jobs].sort((a, b) => a.item_index - b.item_index)
      : mergeBatchDeltaRows(stateRef.current.jobs, snap.changed_jobs);

    const nextDelta200 = options.bumpDeltaCounter
      ? stateRef.current.delta200Count + 1
      : stateRef.current.delta200Count;
    const isQuiescent = snap.quiescent;
    const isReconciled = isQuiescent ? options.markTerminalReconciled : false;

    stateRef.current = {
      ...stateRef.current,
      batchId: snap.batch_id,
      batchLabel: snap.batch_label,
      executionMode: snap.execution_mode,
      cursorSeq: snap.cursor_seq,
      weakEtag: snap.weak_etag,
      quiescent: isQuiescent,
      terminalReconciled: isReconciled,
      counts: snap.counts,
      jobs: mergedJobs,
      delta200Count: nextDelta200,
      consecutiveErrors: 0,
    };

    setBatchId(snap.batch_id);
    setBatchLabel(snap.batch_label);
    setExecutionMode(snap.execution_mode);
    setCursorSeq(snap.cursor_seq);
    setWeakEtag(snap.weak_etag);
    setQuiescent(isQuiescent);
    setTerminalReconciled(isReconciled);
    setCounts(snap.counts);
    setJobs(mergedJobs);
    setDelta200Count(nextDelta200);
    setPollError(null);
  }

  function broadcastSyncFrame(leaseUntilMs: number): void {
    const ch = channelRef.current;
    const cur = stateRef.current;
    if (!ch || !cur.batchId || !cur.counts) {
      return;
    }
    const msg: CrossTabBatchMessage = {
      type: "BATCH_SYNC",
      tabId: tabIdRef.current,
      batchId: cur.batchId,
      batchLabel: cur.batchLabel,
      executionMode: cur.executionMode,
      cursorSeq: cur.cursorSeq,
      weakEtag: cur.weakEtag ?? "",
      quiescent: cur.quiescent,
      terminalReconciled: cur.terminalReconciled,
      counts: cur.counts,
      jobs: cur.jobs,
      delta200Count: cur.delta200Count,
      notModified304Count: cur.notModified304Count,
      leaseUntilEpochMs: leaseUntilMs,
    };
    try {
      ch.postMessage(msg);
    } catch {
      // Channel closed during unmount
    }
  }

  function tryAcquireTabLeadership(targetBatchId: string): boolean {
    const now = Date.now();
    const holder = leaderStateRef.current.holderTabId;
    const exp = leaderStateRef.current.leaseUntilMs;
    const myId = tabIdRef.current;

    if (holder && holder !== myId && exp > now) {
      setIsLeaderTab(false);
      return false;
    }

    const nextExp = now + LEADER_LEASE_TTL_MS;
    leaderStateRef.current = { holderTabId: myId, leaseUntilMs: nextExp };
    setIsLeaderTab(true);

    const ch = channelRef.current;
    if (ch) {
      const claim: CrossTabBatchMessage = {
        type: "LEADER_CLAIM",
        tabId: myId,
        batchId: targetBatchId,
        leaseUntilEpochMs: nextExp,
      };
      try {
        ch.postMessage(claim);
      } catch {
        // Ignore closed channel
      }
    }
    return true;
  }

  async function executePollTick(options?: {
    forceFullSweep?: boolean;
    reconnectedOnline?: boolean;
    hiddenDurationMs?: number;
  }): Promise<void> {
    clearScheduledTimer();
    const cur = stateRef.current;
    if (!cur.batchId) {
      return;
    }

    if ((cur.quiescent && cur.terminalReconciled) || sessionExpiredSignal.value?.expired) {
      clearScheduledTimer();
      setGear("GEAR_3_QUIESCENT_HALTED_0RPS");
      return;
    }

    const tabVisible = typeof document === "undefined" ? true : document.visibilityState === "visible";

    // Follower tabs wait passively on BroadcastChannel unless leader lease expires
    if (!tryAcquireTabLeadership(cur.batchId)) {
      timerIdRef.current = window.setTimeout(() => {
        void executePollTick();
      }, LEADER_LEASE_TTL_MS + 250);
      return;
    }

    const forceSweep =
      Boolean(options?.forceFullSweep) ||
      shouldForceFullSweepSinceZero({
        hasInitialSnapshot: cur.counts !== null && cur.jobs.length > 0,
        hiddenDurationMs: options?.hiddenDurationMs ?? 0,
        reconnectedOnline: Boolean(options?.reconnectedOnline),
        enteringTerminalQuiescence: cur.quiescent && !cur.terminalReconciled,
        terminalReconciled: cur.terminalReconciled,
      });

    abortInFlightFetch();
    const ctrl = new AbortController();
    abortCtrlRef.current = ctrl;

    try {
      const res = await fetchPlatformBatchProgressWithEtag(cur.batchId, {
        sinceSeq: forceSweep ? 0 : cur.cursorSeq,
        ifNoneMatch: forceSweep ? null : cur.weakEtag,
        personaLens,
        signal: ctrl.signal,
      });

      if (res.kind === "NOT_MODIFIED_304") {
        const next304 = stateRef.current.notModified304Count + 1;
        stateRef.current.notModified304Count = next304;
        stateRef.current.weakEtag = res.etag;
        stateRef.current.consecutiveErrors = 0;
        setNotModified304Count(next304);
        setWeakEtag(res.etag);
      } else {
        const snap = res.snapshot;
        if (snap.quiescent && !forceSweep) {
          // MVCC Out-of-Order Commit Guard: run 1 terminal `since_seq = 0` reconciliation sweep before halting!
          applySnapshotToState(snap, {
            fullReplace: false,
            markTerminalReconciled: false,
            bumpDeltaCounter: true,
          });
          await executePollTick({ forceFullSweep: true });
          return;
        }
        applySnapshotToState(snap, {
          fullReplace: forceSweep,
          markTerminalReconciled: snap.quiescent,
          bumpDeltaCounter: true,
        });
      }

      const nextLease = Date.now() + LEADER_LEASE_TTL_MS;
      leaderStateRef.current = { holderTabId: tabIdRef.current, leaseUntilMs: nextLease };
      broadcastSyncFrame(nextLease);

      const { gear: nextGear, delayMs } = computePollerGearAndDelayMs(
        stateRef.current.quiescent && stateRef.current.terminalReconciled,
        tabVisible,
        0
      );
      setGear(nextGear);
      if (delayMs > 0) {
        timerIdRef.current = window.setTimeout(() => {
          void executePollTick();
        }, delayMs);
      }
    } catch (err) {
      if (ctrl.signal.aborted) {
        return;
      }
      if ((err instanceof ApiHttpError && err.status === 401) || sessionExpiredSignal.value?.expired) {
        clearScheduledTimer();
        setGear("GEAR_3_QUIESCENT_HALTED_0RPS");
        setPollError(err instanceof Error ? err.message : String(err));
        return;
      }
      const nextErrCount = stateRef.current.consecutiveErrors + 1;
      stateRef.current.consecutiveErrors = nextErrCount;
      setPollError(err instanceof Error ? err.message : String(err));
      const { gear: backoffGear, delayMs } = computePollerGearAndDelayMs(false, tabVisible, nextErrCount);
      setGear(backoffGear);
      timerIdRef.current = window.setTimeout(() => {
        void executePollTick();
      }, delayMs);
    }
  }

  useEffect(() => {
    let mounted = true;

    // 1. Open Cross-Tab BroadcastChannel (`0` disk storage, `1` leader tab across N open windows)
    if (typeof BroadcastChannel !== "undefined") {
      const ch = new BroadcastChannel(BATCH_BROADCAST_CHANNEL_NAME);
      channelRef.current = ch;
      ch.onmessage = (ev: MessageEvent<CrossTabBatchMessage>) => {
        const msg = ev.data;
        if (!msg || msg.tabId === tabIdRef.current) {
          return;
        }
        if (msg.type === "LEADER_CLAIM") {
          leaderStateRef.current = { holderTabId: msg.tabId, leaseUntilMs: msg.leaseUntilEpochMs };
          setIsLeaderTab(false);
        } else if (msg.type === "LEADER_RESIGN") {
          if (leaderStateRef.current.holderTabId === msg.tabId) {
            leaderStateRef.current = { holderTabId: null, leaseUntilMs: 0 };
          }
          // The leader left. If a batch is still running, one of the remaining tabs has to
          // take over polling; the small random delay keeps them from all claiming at once.
          const st = stateRef.current;
          if (st.batchId && !(st.quiescent && st.terminalReconciled)) {
            clearScheduledTimer();
            timerIdRef.current = window.setTimeout(() => {
              void executePollTick({ forceFullSweep: true });
            }, 250 + Math.floor(Math.random() * 500));
          }
        } else if (msg.type === "BATCH_SYNC") {
          leaderStateRef.current = { holderTabId: msg.tabId, leaseUntilMs: msg.leaseUntilEpochMs };
          setIsLeaderTab(false);
          stateRef.current = {
            ...stateRef.current,
            batchId: msg.batchId,
            batchLabel: msg.batchLabel,
            executionMode: msg.executionMode,
            cursorSeq: msg.cursorSeq,
            weakEtag: msg.weakEtag,
            quiescent: msg.quiescent,
            terminalReconciled: msg.terminalReconciled,
            counts: msg.counts,
            jobs: msg.jobs,
            delta200Count: msg.delta200Count,
            notModified304Count: msg.notModified304Count,
            consecutiveErrors: 0,
          };
          setBatchId(msg.batchId);
          setBatchLabel(msg.batchLabel);
          setExecutionMode(msg.executionMode);
          setCursorSeq(msg.cursorSeq);
          setWeakEtag(msg.weakEtag);
          setQuiescent(msg.quiescent);
          setTerminalReconciled(msg.terminalReconciled);
          setCounts(msg.counts);
          setJobs(msg.jobs);
          setDelta200Count(msg.delta200Count);
          setNotModified304Count(msg.notModified304Count);

          const tabVis = typeof document === "undefined" ? true : document.visibilityState === "visible";
          const { gear: syncedGear } = computePollerGearAndDelayMs(
            msg.quiescent && msg.terminalReconciled,
            tabVis,
            0
          );
          setGear(syncedGear);
          clearScheduledTimer();
          if (!(msg.quiescent && msg.terminalReconciled)) {
            // Watchdog: if the leader goes silent (tab closed without resigning), this tab
            // tries to take over once the lease has run out. Each sync re-arms it.
            timerIdRef.current = window.setTimeout(() => {
              void executePollTick();
            }, LEADER_LEASE_TTL_MS + 250);
          }
        }
      };
    }

    // Resume after an in-place re-authentication. An expired session stops the poller without
    // arming a timer, so something has to restart it when the session comes back.
    let sessionWasExpired = Boolean(sessionExpiredSignal.value?.expired);
    const unsubscribeSessionExpiry = sessionExpiredSignal.subscribe((notice) => {
      const expiredNow = Boolean(notice?.expired);
      if (sessionWasExpired && !expiredNow && mounted) {
        const st = stateRef.current;
        if (st.batchId && !(st.quiescent && st.terminalReconciled)) {
          void executePollTick({ forceFullSweep: true });
        }
      }
      sessionWasExpired = expiredNow;
    });

    // 2. Server-backed F5 / New-Tab Discovery (`GET /api/v1/platform/batches/latest`)
    fetchLatestPlatformBatch(personaLens)
      .then((res) => {
        if (!mounted || !res.snapshot) {
          return;
        }
        applySnapshotToState(res.snapshot, {
          fullReplace: true,
          markTerminalReconciled: res.snapshot.quiescent,
          bumpDeltaCounter: true,
        });
        const tabVis = typeof document === "undefined" ? true : document.visibilityState === "visible";
        const { gear: initGear, delayMs } = computePollerGearAndDelayMs(res.snapshot.quiescent, tabVis, 0);
        setGear(initGear);
        if (!res.snapshot.quiescent && delayMs > 0) {
          timerIdRef.current = window.setTimeout(() => {
            void executePollTick();
          }, 400);
        }
      })
      .catch((err: unknown) => {
        if (mounted) {
          setPollError(err instanceof Error ? err.message : String(err));
        }
      });

    // 3. Visibility & Online Wake-Up Handlers (`Gear 1 <-> Gear 2` + Sleep Full-Sweep Resync)
    const onVisibilityChange = () => {
      if (document.visibilityState === "hidden") {
        hiddenSinceMsRef.current = Date.now();
        if (!stateRef.current.quiescent) {
          setGear("GEAR_2_HIDDEN_10000MS");
        }
      } else {
        const hidStart = hiddenSinceMsRef.current;
        const hiddenMs = hidStart !== null ? Math.max(0, Date.now() - hidStart) : 0;
        hiddenSinceMsRef.current = null;
        if (!sessionExpiredSignal.value?.expired && stateRef.current.batchId && !(stateRef.current.quiescent && stateRef.current.terminalReconciled)) {
          void executePollTick({ hiddenDurationMs: hiddenMs });
        }
      }
    };

    const onOnline = () => {
      if (!sessionExpiredSignal.value?.expired && stateRef.current.batchId && !(stateRef.current.quiescent && stateRef.current.terminalReconciled)) {
        void executePollTick({ forceFullSweep: true, reconnectedOnline: true });
      }
    };

    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("online", onOnline);

    return () => {
      mounted = false;
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.removeEventListener("online", onOnline);
      unsubscribeSessionExpiry();
      clearScheduledTimer();
      abortInFlightFetch();
      if (channelRef.current) {
        // Resign only when there is a batch to resign from, but always close the channel.
        if (stateRef.current.batchId) {
          try {
            const resign: CrossTabBatchMessage = {
              type: "LEADER_RESIGN",
              tabId: tabIdRef.current,
              batchId: stateRef.current.batchId,
            };
            channelRef.current.postMessage(resign);
          } catch {
            // Ignore
          }
        }
        try {
          channelRef.current.close();
        } catch {
          // Ignore
        }
        channelRef.current = null;
      }
    };
  }, [personaLens]);

  async function handleStartBatch(mode: BatchExecutionModeCode): Promise<void> {
    if (enqueueBusy || !stateRef.current.quiescent) {
      return;
    }
    setEnqueueBusy(true);
    setPollError(null);
    clearScheduledTimer();
    abortInFlightFetch();

    try {
      const res = await postStartTestHeartbeatBatch(personaLens, {
        executionMode: mode,
        includePoisonItem,
        stepDelayMs: 320,
      });

      if (!res.already_in_flight_attached) {
        stateRef.current.delta200Count = 0;
        stateRef.current.notModified304Count = 0;
        setDelta200Count(0);
        setNotModified304Count(0);
      }

      const nextLease = Date.now() + LEADER_LEASE_TTL_MS;
      leaderStateRef.current = { holderTabId: tabIdRef.current, leaseUntilMs: nextLease };
      setIsLeaderTab(true);

      applySnapshotToState(res.snapshot, {
        fullReplace: true,
        markTerminalReconciled: res.snapshot.quiescent,
        bumpDeltaCounter: true,
      });
      broadcastSyncFrame(nextLease);

      const tabVis = typeof document === "undefined" ? true : document.visibilityState === "visible";
      const { gear: startGear, delayMs } = computePollerGearAndDelayMs(res.snapshot.quiescent, tabVis, 0);
      setGear(startGear);
      if (!res.snapshot.quiescent && delayMs > 0) {
        timerIdRef.current = window.setTimeout(() => {
          void executePollTick();
        }, 650);
      }
    } catch (err) {
      setPollError(err instanceof Error ? err.message : String(err));
    } finally {
      setEnqueueBusy(false);
    }
  }

  const gearBadgeStyle = (() => {
    if (gear === "GEAR_3_QUIESCENT_HALTED_0RPS") {
      return { bg: "#dafbe1", fg: "#1a7f37", border: "#2da44e", text: "GEAR 3: HALTED (0 req/s · Scale-to-Zero Ready)" };
    }
    if (gear === "GEAR_1_ACTIVE_1500MS") {
      return { bg: "#ddf4ff", fg: "#0969da", border: "#54aeff", text: "GEAR 1: ACTIVE (1.5s Weak-ETag Poll)" };
    }
    if (gear === "GEAR_2_HIDDEN_10000MS") {
      return { bg: "#fff8c5", fg: "#7d4e00", border: "#d4a72c", text: "GEAR 2: HIDDEN TAB (10s Coalesced)" };
    }
    return { bg: "#ffebe9", fg: "#cf222e", border: "#ff8182", text: "GEAR 4: FAULT BACKOFF" };
  })();

  const controlsLocked = enqueueBusy || !quiescent;
  const waitingForKedaColdStart =
    !quiescent &&
    executionMode === "KEDA_ACA_JOB" &&
    counts !== null &&
    counts.leased_running === 0 &&
    counts.succeeded === 0 &&
    counts.dead_letter_errors === 0;

  return (
    <section class="ap-card" style={{ padding: "18px 20px" }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "12px",
          marginBottom: "14px",
        }}
      >
        <div>
          <h3 style={{ margin: 0, fontSize: "14.5px", fontWeight: 600, color: "#1D1D1F" }}>
            Fenced SKIP LOCKED Work Queue &amp; 4-Gear Weak-ETag Poller ({surfaceLabel})
          </h3>
          <div style={{ fontSize: "12px", color: "#6E6E73", marginTop: "3px" }}>
            Sliding <code>lease_token</code> pre-I/O fencing + <code>progress_seq</code> delta cursor +{" "}
            <code>BroadcastChannel</code> single-leader multi-tab sync.
          </div>
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
          <label
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "5px",
              fontSize: "12px",
              color: "#6E6E73",
              marginRight: "4px",
              cursor: controlsLocked ? "not-allowed" : "pointer",
              opacity: controlsLocked ? 0.65 : 1,
            }}
          >
            <input
              type="checkbox"
              checked={includePoisonItem}
              disabled={controlsLocked}
              onChange={(e) => {
                setIncludePoisonItem((e.target as HTMLInputElement).checked);
              }}
            />
            Include 3x Poison Dead-Letter Item
          </label>

          <button
            type="button"
            onClick={() => {
              void handleStartBatch("INSTANT_DRAIN");
            }}
            disabled={controlsLocked}
            class="ap-btn ap-btn-green ap-btn-sm"
          >
            {enqueueBusy
              ? "Queueing..."
              : !quiescent
                ? "Batch In Flight..."
                : "Run 5-Item Test Batch (Instant Drain)"}
          </button>

          <button
            type="button"
            onClick={() => {
              void handleStartBatch("KEDA_ACA_JOB");
            }}
            disabled={controlsLocked}
            class="ap-btn ap-btn-primary ap-btn-sm"
            title="Queues 5 items in PostgreSQL 16 so Azure KEDA wakes supply-ingestion-worker-job from 0 -> 1 -> 0"
          >
            {!quiescent && executionMode === "KEDA_ACA_JOB"
              ? "KEDA Job Active (0 -> 1 -> 0)..."
              : "Queue KEDA Cloud Job (0 -> 1 -> 0)"}
          </button>
        </div>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", alignItems: "center", marginBottom: "14px" }}>
        <span
          style={{
            padding: "4px 10px",
            borderRadius: "999px",
            fontSize: "12px",
            fontWeight: 700,
            background: gearBadgeStyle.bg,
            color: gearBadgeStyle.fg,
            border: `1px solid ${gearBadgeStyle.border}`,
          }}
        >
          {gearBadgeStyle.text}
        </span>

        <span
          style={{
            padding: "4px 10px",
            borderRadius: "999px",
            fontSize: "11px",
            fontWeight: 600,
            background: "#f6f8fa",
            color: "#57606a",
            border: "1px solid #d0d7de",
          }}
        >
          {isLeaderTab ? "Tab Role: LEADER (1x Poll)" : "Tab Role: FOLLOWER (0 HTTP · BroadcastChannel)"}
        </span>

        {batchId && (
          <span style={{ fontSize: "12px", color: "#57606a" }}>
            Batch: <code>{batchId.slice(0, 8)}...</code> ({executionMode}) | <code>cursor_seq={cursorSeq}</code> |{" "}
            <code>200 Delta={delta200Count}</code> | <code>304 Same={notModified304Count}</code>
            {weakEtag ? (
              <>
                {" "}
                | ETag: <code>{weakEtag.slice(0, 22)}...</code>
              </>
            ) : null}
          </span>
        )}
      </div>

      {waitingForKedaColdStart && (
        <div
          style={{
            padding: "10px 12px",
            borderRadius: "8px",
            background: "#ddf4ff",
            border: "1px solid #54aeff66",
            color: "#0969da",
            fontSize: "12px",
            fontWeight: 600,
            marginBottom: "12px",
          }}
        >
          Azure KEDA 30s PostgreSQL scaler polling queue — waking scale-to-zero container{" "}
          <code>supply-ingestion-worker-job</code> (0 -&gt; 1, ~15–30s cold start; Weak-ETag returning 0-byte{" "}
          <code>304</code> meanwhile)...
        </div>
      )}

      {pollError && (
        <div
          style={{
            padding: "10px 12px",
            borderRadius: "8px",
            background: "#ffebe9",
            border: "1px solid #ff818266",
            color: "#cf222e",
            fontSize: "12px",
            marginBottom: "12px",
          }}
        >
          Queue poll notice: {pollError}
        </div>
      )}

      {!batchId || !counts ? (
        <div
          style={{
            padding: "14px",
            borderRadius: "8px",
            background: "#f6f8fa",
            border: "1px dashed #d0d7de",
            fontSize: "13px",
            color: "#57606a",
          }}
        >
          Poller idle at <strong>0 req/s</strong>. Click <strong>Run 5-Item Test Batch</strong> above to watch 5 mixed
          Supply items claim rising <code>lease_token</code> tickets, recover a simulated stall on{" "}
          <code>lease_token=2</code>, and lock back into <code>GEAR 3: HALTED (0 req/s)</code> when{" "}
          <code>in_flight == 0</code>.
        </div>
      ) : (
        <>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
              gap: "10px",
              marginBottom: "12px",
            }}
          >
            <div style={{ padding: "10px", border: "1px solid #d0d7de", borderRadius: "8px", background: "#f6f8fa" }}>
              <div style={{ fontSize: "11px", color: "#57606a" }}>Batch Label</div>
              <div style={{ fontSize: "12px", fontWeight: 600, marginTop: "3px" }}>{batchLabel}</div>
            </div>
            <div style={{ padding: "10px", border: "1px solid #d0d7de", borderRadius: "8px", background: "#f6f8fa" }}>
              <div style={{ fontSize: "11px", color: "#57606a" }}>In-Flight (Queued / Leased)</div>
              <div style={{ fontSize: "15px", fontWeight: 700, marginTop: "3px", color: "#0969da" }}>
                {counts.in_flight} ({counts.queued}Q / {counts.leased_running}R)
              </div>
            </div>
            <div style={{ padding: "10px", border: "1px solid #d0d7de", borderRadius: "8px", background: "#f0fff4" }}>
              <div style={{ fontSize: "11px", color: "#1a7f37" }}>Succeeded</div>
              <div style={{ fontSize: "15px", fontWeight: 700, marginTop: "3px", color: "#1a7f37" }}>
                {counts.succeeded} / {counts.total}
              </div>
            </div>
            <div style={{ padding: "10px", border: "1px solid #d0d7de", borderRadius: "8px", background: "#fff8f8" }}>
              <div style={{ fontSize: "11px", color: "#cf222e" }}>Dead-Letter (3-Try Guard)</div>
              <div style={{ fontSize: "15px", fontWeight: 700, marginTop: "3px", color: "#cf222e" }}>
                {counts.dead_letter_errors}
              </div>
            </div>
          </div>

          <div style={{ overflowX: "auto" }}>
            <table
              style={{
                width: "100%",
                borderCollapse: "collapse",
                fontSize: "12px",
                border: "1px solid #d0d7de",
              }}
            >
              <thead>
                <tr style={{ background: "#f6f8fa", textAlign: "left" }}>
                  <th style={{ padding: "8px 10px", borderBottom: "1px solid #d0d7de" }}>#</th>
                  <th style={{ padding: "8px 10px", borderBottom: "1px solid #d0d7de" }}>Supply Item &amp; Kind</th>
                  <th style={{ padding: "8px 10px", borderBottom: "1px solid #d0d7de" }}>Fenced Ticket</th>
                  <th style={{ padding: "8px 10px", borderBottom: "1px solid #d0d7de" }}>Units</th>
                  <th style={{ padding: "8px 10px", borderBottom: "1px solid #d0d7de" }}>Seq</th>
                  <th style={{ padding: "8px 10px", borderBottom: "1px solid #d0d7de" }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => {
                  const isDone = j.status === "SUCCEEDED";
                  const isDead = j.status === "DEAD_LETTER_STEWARD_ALERT";
                  return (
                    <tr key={j.job_id} style={{ borderBottom: "1px solid #eaeef2" }}>
                      <td style={{ padding: "8px 10px", fontWeight: 700 }}>{j.item_index}</td>
                      <td style={{ padding: "8px 10px" }}>
                        <div style={{ fontWeight: 600 }}>{j.item_label}</div>
                        <div style={{ fontSize: "11px", color: "#57606a" }}>
                          <code>{j.source_kind}</code> · sha256=<code>{j.file_sha256.slice(0, 12)}...</code>
                          {j.last_error_code ? ` · note=${j.last_error_code.slice(0, 44)}` : ""}
                        </div>
                      </td>
                      <td style={{ padding: "8px 10px" }}>
                        <code>lease_token={j.lease_token}</code>{" "}
                        <span style={{ color: "#57606a", fontSize: "11px" }}>
                          (try {j.attempt_count}/{j.max_attempts})
                        </span>
                      </td>
                      <td style={{ padding: "8px 10px", fontWeight: 600 }}>
                        {j.completed_units} / {j.total_units}
                      </td>
                      <td style={{ padding: "8px 10px" }}>
                        <code>#{j.progress_seq}</code>
                      </td>
                      <td style={{ padding: "8px 10px" }}>
                        <span
                          style={{
                            padding: "2px 8px",
                            borderRadius: "999px",
                            fontSize: "11px",
                            fontWeight: 600,
                            background: isDone ? "#dafbe1" : isDead ? "#ffebe9" : "#ddf4ff",
                            color: isDone ? "#1a7f37" : isDead ? "#cf222e" : "#0969da",
                          }}
                        >
                          {j.status}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {quiescent && terminalReconciled && (
            <div style={{ marginTop: "8px", fontSize: "11px", color: "#1a7f37", fontWeight: 600 }}>
              Terminal since_seq=0 reconciliation complete — timer disarmed (0 req/s) across all tabs.
            </div>
          )}
        </>
      )}
    </section>
  );
}
