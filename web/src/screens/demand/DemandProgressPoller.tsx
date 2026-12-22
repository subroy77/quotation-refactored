/**
 * Scale-to-Zero 4-Gear Weak-ETag Demand Revision Progress Poller
 * (`web/src/screens/demand/DemandProgressPoller.tsx`, `<= 280` LOC — `D-06 § 4.5 A`).
 *
 * Reuses pure gear/resync helpers from untouched `AdaptiveBatchPoller.tsx:34-85` over
 * isolated `BroadcastChannel("quotation-demand-progress-v1")` polling Route `#11` with
 * `Weak-ETag 304` and halting completely at `0 req/s` when `quiescent === true`.
 */

import { useEffect, useRef, useState } from "preact/hooks";
import { ApiHttpError } from "../../api/client";
import { fetchDemandRevisionProgressWithEtag } from "../../api/demandRfqApi";
import {
  LEADER_LEASE_TTL_MS,
  computePollerGearAndDelayMs,
  shouldForceFullSweepSinceZero,
} from "../../components/AdaptiveBatchPoller";
import { reportUiDiagnosticError, sessionExpiredSignal } from "../../state/coldWakeStore";
import type { AdaptivePollerGearCode, PersonaLensSelection } from "../../types/api";
import type { JobProgressResponseDto } from "../../types/demandGlassbox";

export const DEMAND_PROGRESS_CHANNEL_NAME = "quotation-demand-progress-v1";

type DemandProgressBroadcastMsg =
  | { readonly type: "LEADER_CLAIM"; readonly tabId: string; readonly scopeKey: string; readonly leaseUntilMs: number }
  | {
      readonly type: "PROGRESS_SYNC";
      readonly tabId: string;
      readonly scopeKey: string;
      readonly latestSeq: number;
      readonly weakEtag: string | null;
      readonly quiescent: boolean;
      readonly events: readonly string[];
      readonly leaseUntilMs: number;
    };

export interface DemandProgressPollerProps {
  readonly personaLens: PersonaLensSelection;
  readonly caseUuid: string;
  readonly revisionLabel: string;
  readonly onProgressAdvanced?: (snapshot: JobProgressResponseDto) => void;
}

export function DemandProgressPoller(props: DemandProgressPollerProps) {
  const { personaLens, caseUuid, revisionLabel, onProgressAdvanced } = props;
  // The polling effect outlives many renders; it must call the parent's current callback,
  // not the one from the render in which the effect started.
  const onProgressAdvancedRef = useRef(onProgressAdvanced);
  onProgressAdvancedRef.current = onProgressAdvanced;
  const scopeKey = `${caseUuid}:${revisionLabel}`;

  const [latestSeq, setLatestSeq] = useState<number>(0);
  const [quiescent, setQuiescent] = useState<boolean>(false);
  const [events, setEvents] = useState<string[]>([]);
  const [gear, setGear] = useState<AdaptivePollerGearCode>("GEAR_1_ACTIVE_1500MS");
  const [isLeader, setIsLeader] = useState<boolean>(true);
  const [notModifiedCount, setNotModifiedCount] = useState<number>(0);
  const [pollError, setPollError] = useState<string | null>(null);

  const tabIdRef = useRef<string>(`dem-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`);
  const channelRef = useRef<BroadcastChannel | null>(null);
  const leaderRef = useRef<{ holder: string | null; untilMs: number }>({ holder: null, untilMs: 0 });
  const hiddenSinceRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const stateRef = useRef({
    hasInitial: false,
    latestSeq: 0,
    weakEtag: null as string | null,
    quiescent: false,
    terminalReconciled: false,
    consecutiveErrors: 0,
    events: [] as string[],
  });

  useEffect(() => {
    let mounted = true;
    stateRef.current = {
      hasInitial: false,
      latestSeq: 0,
      weakEtag: null,
      quiescent: false,
      terminalReconciled: false,
      consecutiveErrors: 0,
      events: [],
    };
    setLatestSeq(0);
    setQuiescent(false);
    setEvents([]);
    setPollError(null);

    const clearTimer = (): void => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
    const abortActive = (): void => {
      abortRef.current?.abort();
      abortRef.current = null;
    };
    const broadcast = (msg: DemandProgressBroadcastMsg, label: string): void => {
      try {
        channelRef.current?.postMessage(msg);
      } catch (err: unknown) {
        reportUiDiagnosticError(label, err, { quietConsoleOnly: true });
      }
    };

    const claimLeader = (): boolean => {
      const now = Date.now();
      if (leaderRef.current.holder && leaderRef.current.holder !== tabIdRef.current && leaderRef.current.untilMs > now) {
        setIsLeader(false);
        return false;
      }
      const leaseUntilMs = now + LEADER_LEASE_TTL_MS;
      leaderRef.current = { holder: tabIdRef.current, untilMs: leaseUntilMs };
      setIsLeader(true);
      broadcast({ type: "LEADER_CLAIM", tabId: tabIdRef.current, scopeKey, leaseUntilMs }, "demandProgressBroadcastClaim");
      return true;
    };

    const tick = async (opts?: { forceFull?: boolean; reconnected?: boolean; hiddenMs?: number }): Promise<void> => {
      clearTimer();
      const cur = stateRef.current;
      if (!mounted || (cur.quiescent && cur.terminalReconciled) || sessionExpiredSignal.value?.expired) {
        setGear("GEAR_3_QUIESCENT_HALTED_0RPS");
        return;
      }
      const visible = typeof document === "undefined" ? true : document.visibilityState === "visible";
      if (!claimLeader()) {
        timerRef.current = window.setTimeout(() => void tick(), LEADER_LEASE_TTL_MS + 250);
        return;
      }
      const forceFull =
        Boolean(opts?.forceFull) ||
        shouldForceFullSweepSinceZero({
          hasInitialSnapshot: cur.hasInitial,
          hiddenDurationMs: opts?.hiddenMs ?? 0,
          reconnectedOnline: Boolean(opts?.reconnected),
          enteringTerminalQuiescence: cur.quiescent && !cur.terminalReconciled,
          terminalReconciled: cur.terminalReconciled,
        });

      abortActive();
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      try {
        const res = await fetchDemandRevisionProgressWithEtag(personaLens, caseUuid, revisionLabel, {
          sinceSeq: forceFull ? 0 : cur.latestSeq,
          ifNoneMatch: forceFull ? null : cur.weakEtag,
          signal: ctrl.signal,
        });
        if (!mounted) return;
        cur.consecutiveErrors = 0;
        if (res.status === 304) {
          cur.weakEtag = res.etag ?? cur.weakEtag;
          setNotModifiedCount((n) => n + 1);
        } else if (res.data) {
          const snap = res.data;
          cur.hasInitial = true;
          cur.latestSeq = snap.latest_progress_seq;
          cur.weakEtag = res.etag ?? snap.weak_etag ?? cur.weakEtag;
          cur.events = forceFull ? [...snap.events] : [...cur.events, ...snap.events].slice(-24);
          cur.quiescent = snap.quiescent;
          cur.terminalReconciled = snap.quiescent && forceFull;
          setLatestSeq(cur.latestSeq);
          setQuiescent(cur.quiescent);
          setEvents(cur.events);
          setPollError(null);
          onProgressAdvancedRef.current?.(snap);
          if (snap.quiescent && !forceFull) {
            await tick({ forceFull: true });
            return;
          }
        }
        const leaseUntilMs = Date.now() + LEADER_LEASE_TTL_MS;
        leaderRef.current = { holder: tabIdRef.current, untilMs: leaseUntilMs };
        broadcast(
          { type: "PROGRESS_SYNC", tabId: tabIdRef.current, scopeKey, latestSeq: cur.latestSeq, weakEtag: cur.weakEtag, quiescent: cur.quiescent, events: cur.events, leaseUntilMs },
          "demandProgressBroadcastSync"
        );
        const { gear: nextGear, delayMs } = computePollerGearAndDelayMs(cur.quiescent && cur.terminalReconciled, visible, 0);
        setGear(nextGear);
        if (delayMs > 0) timerRef.current = window.setTimeout(() => void tick(), delayMs);
      } catch (err: unknown) {
        if (ctrl.signal.aborted || !mounted) return;
        if ((err instanceof ApiHttpError && err.status === 401) || sessionExpiredSignal.value?.expired) {
          clearTimer();
          setGear("GEAR_3_QUIESCENT_HALTED_0RPS");
          setPollError(err instanceof Error ? err.message : String(err));
          return;
        }
        cur.consecutiveErrors += 1;
        setPollError(reportUiDiagnosticError("demandProgressPoll", err, { quietConsoleOnly: true }));
        const { gear: nextGear, delayMs } = computePollerGearAndDelayMs(false, visible, cur.consecutiveErrors);
        setGear(nextGear);
        timerRef.current = window.setTimeout(() => void tick(), delayMs);
      }
    };

    if (typeof BroadcastChannel !== "undefined") {
      const ch = new BroadcastChannel(DEMAND_PROGRESS_CHANNEL_NAME);
      channelRef.current = ch;
      ch.onmessage = (ev: MessageEvent<DemandProgressBroadcastMsg>) => {
        const msg = ev.data;
        if (!msg || msg.tabId === tabIdRef.current || msg.scopeKey !== scopeKey) return;
        leaderRef.current = { holder: msg.tabId, untilMs: msg.leaseUntilMs };
        setIsLeader(false);
        if (msg.type === "PROGRESS_SYNC") {
          const advanced =
            msg.latestSeq !== stateRef.current.latestSeq || msg.quiescent !== stateRef.current.quiescent;
          Object.assign(stateRef.current, {
            hasInitial: true,
            latestSeq: msg.latestSeq,
            weakEtag: msg.weakEtag,
            quiescent: msg.quiescent,
            terminalReconciled: msg.quiescent,
            events: [...msg.events],
          });
          setLatestSeq(msg.latestSeq);
          setQuiescent(msg.quiescent);
          setEvents([...msg.events]);
          if (msg.quiescent) {
            clearTimer();
            setGear("GEAR_3_QUIESCENT_HALTED_0RPS");
          }
          // A follower tab learns of progress only through this message, so its parent has
          // to be told here; otherwise only the leader tab's screen refreshes.
          if (advanced && caseUuid && revisionLabel) {
            onProgressAdvancedRef.current?.({
              quote_case_uuid: caseUuid,
              revision_label: revisionLabel,
              latest_progress_seq: msg.latestSeq,
              quiescent: msg.quiescent,
              weak_etag: msg.weakEtag,
              events: [...msg.events],
            });
          }
        }
      };
    }

    const onVisibility = (): void => {
      if (document.visibilityState === "hidden") {
        hiddenSinceRef.current = Date.now();
        if (!stateRef.current.quiescent) setGear("GEAR_2_HIDDEN_10000MS");
      } else {
        const hiddenMs = hiddenSinceRef.current !== null ? Math.max(0, Date.now() - hiddenSinceRef.current) : 0;
        hiddenSinceRef.current = null;
        if (!sessionExpiredSignal.value?.expired && !(stateRef.current.quiescent && stateRef.current.terminalReconciled)) void tick({ hiddenMs });
      }
    };
    const onOnline = (): void => {
      if (!sessionExpiredSignal.value?.expired && !(stateRef.current.quiescent && stateRef.current.terminalReconciled)) void tick({ forceFull: true, reconnected: true });
    };

    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("online", onOnline);
    void tick({ forceFull: true });

    return () => {
      mounted = false;
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("online", onOnline);
      clearTimer();
      abortActive();
      channelRef.current?.close();
      channelRef.current = null;
    };
  }, [personaLens, caseUuid, revisionLabel]);

  return (
    <div
      data-testid="demand-progress-poller"
      style={{ padding: "10px 14px", borderRadius: "10px", background: "#F5F5F7", border: "1px solid var(--ap-border)", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", fontSize: "11.5px" }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
        <span class={`ap-dot ${quiescent ? "ap-dot-green" : "ap-dot-blue"}`} />
        <strong>{quiescent ? "Idle (0 req/s · Scale-to-Zero)" : gear}</strong>
        <span style={{ color: "#6E6E73" }}>
          · {isLeader ? "Leader Tab" : "Follower (BroadcastChannel)"} · seq={latestSeq} · 304={notModifiedCount}
        </span>
      </div>
      <div style={{ color: pollError ? "#B91C1C" : "#424245" }}>
        {pollError ?? (events.length > 0 ? events[events.length - 1] : "Awaiting worker progress events")}
      </div>
    </div>
  );
}
