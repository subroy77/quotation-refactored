/**
 * Single Slim `52 px` Frosted Apple HIG Top Header (`TopTelemetryBar.tsx` — μ M1-UI / Fork F2=A).
 *
 * Replaces the 2-row dark telemetry header + separate `<nav>` bar with:
 * - Left: Quotation Workbench brand + concise screen tabs
 * - Right: Quiet green Status & Spend popover (PG16, Blob, Epoch, live ₹ / ₹50,000 wall)
 *          + User Avatar menu (Active Role Lens `X-Active-Role-Filter` + Sign Out)
 * Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  isEphemeralOidcAuthMode,
  isStepUpAuthStale,
  startEntraPkceRedirectLogin,
} from "../auth/pkceOidcClient";
import { reportUiDiagnosticError } from "../state/coldWakeStore";
import type {
  AuthBootstrapConfig,
  FinOpsSummaryPayload,
  HealthzPayload,
  PersonaLensSelection,
  PrincipalProfilePayload,
  SystemRoleCode,
  WorkbenchScreenId,
} from "../types/api";

const ROLE_LABELS: Record<SystemRoleCode, { label: string; short: string }> = {
  QUOTATION_ENGINEER: { label: "Quotation Engineer", short: "Engineer" },
  CATALOG_STEWARD: { label: "Catalog Steward", short: "Steward" },
  SAFETY_APPROVER: { label: "Safety Approver", short: "Safety" },
  FINOPS_ADMIN: { label: "FinOps Admin", short: "FinOps" },
  PLATFORM_DIAGNOSTICS_DEV: { label: "Diagnostics Dev", short: "Diag Dev" },
};

const PURE_ENGINEER_TABS: ReadonlySet<WorkbenchScreenId> = new Set([
  "screen-1-enquiries",
  "screen-2-review",
  "screen-5c-reference-desk",
]);

export interface TopHeaderTabItem {
  id: WorkbenchScreenId;
  shortLabel: string;
  primaryRoles: string;
}

interface TopTelemetryBarProps {
  authConfig: AuthBootstrapConfig | null;
  health: HealthzPayload | null;
  principal: PrincipalProfilePayload | null;
  finopsData: FinOpsSummaryPayload | null;
  personaLens: PersonaLensSelection;
  authBusy: boolean;
  activeScreen: WorkbenchScreenId;
  screenTabs: readonly TopHeaderTabItem[];
  pendingSafetyCount?: number;
  onSelectScreen: (screenId: WorkbenchScreenId) => void;
  onSignInClick: () => void;
  onSignOutClick: () => void;
  onSelectPersonaLens: (lens: PersonaLensSelection) => void;
  onOpenTraceXRay?: () => void;
  onStepUpReauthClick?: () => void;
}

function initialsForName(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) {
    return "QW";
  }
  const first = parts[0]?.[0] ?? "Q";
  const last = parts.length > 1 ? parts[parts.length - 1]?.[0] ?? "" : parts[0]?.[1] ?? "";
  return (first + last).toUpperCase();
}

export function TopTelemetryBar(props: TopTelemetryBarProps) {
  const {
    authConfig,
    health,
    principal,
    finopsData,
    personaLens,
    authBusy,
    activeScreen,
    screenTabs,
    pendingSafetyCount = 0,
    onSelectScreen,
    onSignInClick,
    onSignOutClick,
    onSelectPersonaLens,
    onOpenTraceXRay,
    onStepUpReauthClick,
  } = props;

  const [openMenu, setOpenMenu] = useState<"none" | "status" | "avatar">("none");
  const [brandImgFailed, setBrandImgFailed] = useState<boolean>(false);
  const rightAreaRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function onDocClick(ev: MouseEvent): void {
      if (rightAreaRef.current && !rightAreaRef.current.contains(ev.target as Node)) {
        setOpenMenu("none");
      }
    }
    function onKeyDown(ev: KeyboardEvent): void {
      if (ev.key === "Escape") {
        setOpenMenu("none");
      }
    }
    document.addEventListener("click", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("click", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const dbOk = health?.postgres_pgbouncer_6432 === "CONNECTED_OK";
  const blobOk = health?.blob_storage === "CONNECTED_OK";
  const healthy = dbOk && blobOk;
  const epochId = authConfig?.active_cartridge_epoch_id ?? "AWAITING-FIRST-SEAL";
  const merkleShort = (authConfig?.active_cartridge_merkle_root ?? "").slice(0, 10);
  const finopsSummary = finopsData?.summary ?? null;

  const activeLensLabel =
    personaLens === "ALL"
      ? principal && principal.effective_roles.length === 1
        ? ROLE_LABELS[principal.effective_roles[0]!]?.short ?? "All Roles"
        : "All Roles"
      : ROLE_LABELS[personaLens]?.short ?? personaLens;

  const isPureEngineer =
    Boolean(principal) &&
    principal!.effective_roles.length === 1 &&
    principal!.effective_roles[0] === "QUOTATION_ENGINEER";
  const visibleTabs = isPureEngineer
    ? screenTabs.filter((tab) => PURE_ENGINEER_TABS.has(tab.id))
    : screenTabs;
  const canInspectTraces =
    principal?.can_inspect_workflow_traces === true &&
    principal.effective_roles.includes("PLATFORM_DIAGNOSTICS_DEV");
  const stepUpStale = Boolean(
    principal &&
      !isPureEngineer &&
      isStepUpAuthStale(principal.auth_age_seconds)
  );

  function triggerTopStepUp(): void {
    if (onStepUpReauthClick) {
      onStepUpReauthClick();
      return;
    }
    if (authConfig && !isEphemeralOidcAuthMode(authConfig.auth_mode)) {
      void startEntraPkceRedirectLogin(authConfig, { forceStepUpReauth: true }).catch(
        (err: unknown) => {
          reportUiDiagnosticError("TopTelemetryBar.stepUpReauth", err);
        }
      );
      return;
    }
    setOpenMenu("avatar");
  }

  return (
    <header class="ap-header" data-testid="apple-top-header">
      <div class="ap-header-inner">
        <div class="ap-brand">
          {!brandImgFailed ? (
            <img
              src="/api/v1/branding/mark"
              alt=""
              data-testid="brand-mark-img"
              width={28}
              height={28}
              onError={() => setBrandImgFailed(true)}
              style={{
                width: "28px",
                height: "28px",
                objectFit: "contain",
                borderRadius: "6px",
                display: "block",
                flexShrink: 0,
              }}
            />
          ) : (
            <span class="ap-brand-mark">QW</span>
          )}
          <span class="ap-brand-title">Quotation Workbench</span>
        </div>

        {principal && (
          <nav class="ap-nav" aria-label="Workbench Screens 1 to 5B">
            {visibleTabs.map((tab) => {
              const isSelected = tab.id === activeScreen;
              return (
                <button
                  key={tab.id}
                  type="button"
                  data-testid={`nav-${tab.id}`}
                  class={`ap-nav-tab${isSelected ? " active" : ""}`}
                  onClick={() => onSelectScreen(tab.id)}
                  title={`Primary Role(s): ${tab.primaryRoles}`}
                >
                  {tab.shortLabel}
                </button>
              );
            })}
          </nav>
        )}

        <div class="ap-header-right" ref={rightAreaRef}>
          {principal && stepUpStale && (
            <button
              type="button"
              data-testid="top-step-up-needed-pill"
              class="ap-pill-btn ap-tabular"
              onClick={triggerTopStepUp}
              style={{
                background: "#FEF3C7",
                borderColor: "#F59E0B",
                color: "#92400E",
                fontWeight: 600,
              }}
              title="Sign-in session is older than 15 minutes. Click to verify identity before governance or safety actions."
            >
              <span class="ap-dot ap-dot-amber" />
              <span>Step-Up Needed (&gt;15m)</span>
            </button>
          )}
          {principal && pendingSafetyCount > 0 && (
            <button
              type="button"
              data-testid="safety-shield-pill"
              class="ap-pill-btn ap-tabular"
              onClick={() => onSelectScreen("screen-4-ops-finops")}
              style={{
                background: "#FFFBEB",
                borderColor: "#FCD34D",
                color: "#92400E",
                fontWeight: 600,
              }}
              title="Pending 2-Touch Safety Proposals requiring peer countersign"
            >
              <span>🛡 Safety ({pendingSafetyCount})</span>
            </button>
          )}

          {principal && canInspectTraces && onOpenTraceXRay && (
            <button
              type="button"
              data-testid="dev-trace-xray-trigger"
              class="ap-pill-btn"
              onClick={onOpenTraceXRay}
              title="Dual-Lock Workflow Flight Recorder & Trace X-Ray"
            >
              <span>🔍 Traces</span>
            </button>
          )}
          <div style={{ position: "relative" }}>
            <button
              type="button"
              data-testid="status-popover-trigger"
              class="ap-pill-btn ap-tabular"
              onClick={(e) => {
                e.stopPropagation();
                setOpenMenu((prev) => (prev === "status" ? "none" : "status"));
              }}
              aria-expanded={openMenu === "status"}
              title="View System Health, Epoch & Cloud Spend"
            >
              <span class={`ap-dot ${healthy ? "ap-dot-green" : "ap-dot-amber"}`} />
              <span>{healthy ? "Healthy" : "Connecting"}</span>
              {finopsSummary && (
                <span style={{ color: "#86868B" }}>· ₹{finopsSummary.formatted_total_billed_inr}</span>
              )}
            </button>

            {openMenu === "status" && (
              <div
                class="ap-popover"
                data-testid="status-popover"
                style={{ width: "310px", right: 0, padding: "14px 16px", fontSize: "12.5px" }}
                onClick={(e) => e.stopPropagation()}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    paddingBottom: "10px",
                    borderBottom: "1px solid rgba(0,0,0,0.06)",
                  }}
                >
                  <strong style={{ color: "#1D1D1F" }}>System Health &amp; Spend</strong>
                  <span style={{ color: healthy ? "#16A34A" : "#B45309", fontWeight: 600, fontSize: "11.5px" }}>
                    ● {healthy ? "Operational" : "Warming"}
                  </span>
                </div>

                <div
                  class="ap-tabular"
                  style={{
                    padding: "10px 0",
                    display: "flex",
                    flexDirection: "column",
                    gap: "7px",
                    color: "#424245",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span style={{ color: "#6E6E73" }}>Database</span>
                    <span style={{ fontWeight: 600, color: dbOk ? "#16A34A" : "#B45309" }}>
                      {dbOk ? "Connected" : health?.postgres_pgbouncer_6432 ?? "Checking…"}
                    </span>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span style={{ color: "#6E6E73" }}>Blob Vault Storage</span>
                    <span style={{ fontWeight: 600, color: blobOk ? "#16A34A" : "#B45309" }}>
                      {blobOk ? "Connected" : health?.blob_storage ?? "Checking…"}
                    </span>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: "8px" }}>
                    <span style={{ color: "#6E6E73" }}>Active Epoch</span>
                    <code style={{ fontSize: "11px", fontFamily: "var(--ap-mono)" }}>
                      {epochId}
                      {merkleShort ? ` · ${merkleShort}…` : ""}
                    </code>
                  </div>
                  {health?.git_sha && (
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <span style={{ color: "#6E6E73" }}>Release</span>
                      <code style={{ fontSize: "11px", fontFamily: "var(--ap-mono)" }}>{health.git_sha}</code>
                    </div>
                  )}
                </div>

                <div
                  class="ap-tabular"
                  style={{
                    paddingTop: "10px",
                    borderTop: "1px solid rgba(0,0,0,0.06)",
                    display: "flex",
                    flexDirection: "column",
                    gap: "5px",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px" }}>
                    <span style={{ color: "#6E6E73" }}>Monthly Cloud Wall</span>
                    <strong style={{ color: "#1D1D1F" }}>
                      {finopsSummary
                        ? `₹${finopsSummary.formatted_total_billed_inr} / ₹${finopsSummary.formatted_monthly_wall_cap_inr}`
                        : "≤ ₹50,000 / mo"}
                    </strong>
                  </div>
                  {finopsSummary && (
                    <div style={{ fontSize: "11px", color: "#6E6E73" }}>
                      Cold-Start Seed: ₹{finopsSummary.formatted_cold_start_billed_inr} / ₹
                      {finopsSummary.formatted_cold_start_cap_inr} · Saved ₹{finopsSummary.formatted_cache_avoided_inr}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          {principal ? (
            <div style={{ position: "relative" }}>
              <button
                type="button"
                data-testid="avatar-menu-trigger"
                class="ap-pill-btn"
                onClick={(e) => {
                  e.stopPropagation();
                  setOpenMenu((prev) => (prev === "avatar" ? "none" : "avatar"));
                }}
                aria-expanded={openMenu === "avatar"}
                title={`${principal.display_name} (${principal.upn_snapshot})`}
              >
                <span class="ap-avatar">{initialsForName(principal.display_name)}</span>
                <span style={{ color: "#1D1D1F", fontWeight: 500 }}>{activeLensLabel}</span>
                <span style={{ fontSize: "10px", color: "#86868B" }}>▾</span>
              </button>

              {openMenu === "avatar" && (
                <div
                  class="ap-popover"
                  data-testid="avatar-menu-popover"
                  style={{ width: "268px", right: 0, padding: "12px", fontSize: "12.5px" }}
                  onClick={(e) => e.stopPropagation()}
                >
                  <div style={{ padding: "2px 6px 10px 6px", borderBottom: "1px solid rgba(0,0,0,0.06)" }}>
                    <div style={{ fontWeight: 600, color: "#1D1D1F" }}>{principal.display_name}</div>
                    <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>{principal.upn_snapshot}</div>
                    {typeof principal.auth_age_seconds === "number" && (
                      <div
                        data-testid="oidc-auth-age-badge"
                        style={{
                          marginTop: "4px",
                          fontSize: "11px",
                          color: principal.auth_age_seconds <= 900 ? "#15803D" : "#B45309",
                          fontWeight: 500,
                        }}
                      >
                        OIDC Auth Freshness: {Math.floor(principal.auth_age_seconds / 60)}m{" "}
                        {principal.auth_age_seconds % 60}s{" "}
                        {principal.auth_age_seconds <= 900 ? "(≤15m Safety Ready)" : "(>15m Step-Up Needed)"}
                      </div>
                    )}
                  </div>

                  <div style={{ padding: "8px 0" }}>
                    <div
                      style={{
                        padding: "4px 6px",
                        fontSize: "10.5px",
                        fontWeight: 600,
                        textTransform: "uppercase",
                        letterSpacing: "0.05em",
                        color: "#86868B",
                      }}
                    >
                      Role View
                    </div>

                    <button
                      type="button"
                      onClick={() => {
                        onSelectPersonaLens("ALL");
                        setOpenMenu("none");
                      }}
                      style={{
                        width: "100%",
                        textAlign: "left",
                        border: "none",
                        background: personaLens === "ALL" ? "rgba(0,113,227,0.08)" : "transparent",
                        color: personaLens === "ALL" ? "#0071E3" : "#1D1D1F",
                        padding: "7px 8px",
                        borderRadius: "8px",
                        fontSize: "12.5px",
                        fontWeight: personaLens === "ALL" ? 600 : 500,
                        cursor: "pointer",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                      }}
                    >
                      <span>All Granted Roles ({principal.granted_roles.length})</span>
                      {personaLens === "ALL" && <span>✓</span>}
                    </button>

                    {principal.granted_roles.map((role) => {
                      const active = personaLens === role;
                      const meta = ROLE_LABELS[role];
                      return (
                        <button
                          key={role}
                          type="button"
                          onClick={() => {
                            onSelectPersonaLens(role);
                            setOpenMenu("none");
                          }}
                          style={{
                            width: "100%",
                            textAlign: "left",
                            border: "none",
                            background: active ? "rgba(0,113,227,0.08)" : "transparent",
                            color: active ? "#0071E3" : "#424245",
                            padding: "7px 8px",
                            borderRadius: "8px",
                            fontSize: "12.5px",
                            fontWeight: active ? 600 : 500,
                            cursor: "pointer",
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                          }}
                        >
                          <span>{meta?.label ?? role}</span>
                          {active && <span>✓</span>}
                        </button>
                      );
                    })}
                  </div>

                  <div style={{ paddingTop: "8px", borderTop: "1px solid rgba(0,0,0,0.06)" }}>
                    <button
                      type="button"
                      onClick={() => {
                        setOpenMenu("none");
                        onSignOutClick();
                      }}
                      style={{
                        width: "100%",
                        textAlign: "left",
                        border: "none",
                        background: "transparent",
                        color: "#D70015",
                        padding: "7px 8px",
                        borderRadius: "8px",
                        fontSize: "12.5px",
                        fontWeight: 600,
                        cursor: "pointer",
                      }}
                    >
                      Sign Out
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <button
              type="button"
              disabled={authBusy}
              onClick={onSignInClick}
              class="ap-btn ap-btn-primary ap-btn-sm"
            >
              {authBusy ? "Signing in…" : "Sign In"}
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
