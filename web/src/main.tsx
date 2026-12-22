import { render } from "preact";
import type { FunctionComponent } from "preact";
import { effect, signal } from "@preact/signals";
import "./styles/apple-workbench.css";
import {
  clearWorkbenchClientRamCaches,
  fetchAdminMigrations,
  fetchAuthBootstrapConfig,
  fetchFinOpsSummary,
  fetchGovernanceWormPins,
  fetchHealthz,
  fetchLegacyCartridgeSummary,
  fetchPrincipalMe,
  postLogoutAuthSession,
  postSignTestGovernancePin,
} from "./api/client";
import { fetchUnifiedSafetyCockpit } from "./api/demandGovernanceApi";
import { clearDemandRamPagePngCache } from "./api/demandRfqApi";
import { formatSupportReferenceId } from "./observability/supportId";
import {
  lastClientTraceIdSignal,
  subscribeSafetyRevocationFence,
} from "./observability/traceContext";
import type { WorkflowTraceXRayDrawerProps } from "./components/WorkflowTraceXRayDrawer";
import {
  clearInMemoryAccessToken,
  completeEntraPkcePopupAuth,
  consumeEntraPkceCallbackIfPresent,
  handlePopupAuthCallbackIfPopup,
  hasActiveWorkbenchAuth,
  isEphemeralOidcAuthMode,
  openStepUpPopupWindow,
  setInMemoryEntraBootstrapConfig,
  setSessionCookieAuthenticated,
  startEntraPkceRedirectLogin,
  startLocalDevPersonaSession,
} from "./auth/pkceOidcClient";
import {
  clearSessionExpiredNotice,
  coldWakeActiveSignal,
  epochSyncTickSignal,
  reportUiDiagnosticError,
  sessionExpiredSignal,
  uiDiagnosticNoticeSignal,
} from "./state/coldWakeStore";
import { ConfigurationAndPhysicsWorkbench } from "./components/ConfigurationAndPhysicsWorkbench";
import { GlobalActivityPill } from "./components/GlobalActivityPill";
import { ScreenErrorBoundary } from "./components/ScreenErrorBoundary";
import { TopTelemetryBar } from "./components/TopTelemetryBar";
import { WORKBENCH_SCREEN_TABS, WorkbenchScreenBody } from "./screens/WorkbenchScreens";
import type {
  AdminMigrationsPayload,
  AuthBootstrapConfig,
  FinOpsSummaryPayload,
  GovernanceWormPinsPayload,
  HealthzPayload,
  LegacySummaryPayload,
  PersonaLensSelection,
  PrincipalProfilePayload,
  WorkbenchScreenId,
} from "./types/api";

// Q-S1P-15: Single-shot version-skew recovery across rolling ACA replica updates
window.addEventListener("vite:preloadError", () => {
  const key = "quotation_vite_skew_reloaded";
  if (!window.sessionStorage.getItem(key)) {
    window.sessionStorage.setItem(key, "1");
    window.location.reload();
  }
});

// Global `/` shortcut focuses the active view's visible search input (Audit #16)
window.addEventListener("keydown", (ev: KeyboardEvent) => {
  if (ev.key !== "/" || ev.ctrlKey || ev.metaKey || ev.altKey) {
    return;
  }
  const activeEl = document.activeElement as HTMLElement | null;
  if (
    activeEl &&
    (activeEl.tagName === "INPUT" ||
      activeEl.tagName === "TEXTAREA" ||
      activeEl.tagName === "SELECT" ||
      activeEl.isContentEditable)
  ) {
    return;
  }
  const searchEl = document.querySelector<HTMLInputElement>('input[data-search-input="true"]');
  if (searchEl && searchEl.offsetParent !== null) {
    ev.preventDefault();
    searchEl.focus();
    searchEl.select();
  }
});

const healthSignal = signal<HealthzPayload | null>(null);
const authConfigSignal = signal<AuthBootstrapConfig | null>(null);
const principalSignal = signal<PrincipalProfilePayload | null>(null);
const personaLensSignal = signal<PersonaLensSelection>("ALL");
const localDevPersonaKeySignal = signal<string>("");
const activeScreenSignal = signal<WorkbenchScreenId>("screen-5a-intake-triage");
const migrationsSignal = signal<AdminMigrationsPayload | null>(null);
const finopsSignal = signal<FinOpsSummaryPayload | null>(null);
const wormPinsSignal = signal<GovernanceWormPinsPayload | null>(null);
const migrationsLoadingSignal = signal<boolean>(false);
const signingPinBusySignal = signal<boolean>(false);
const migrationsErrorSignal = signal<string | null>(null);
const legacySummarySignal = signal<LegacySummaryPayload | null>(null);
const authBusySignal = signal<boolean>(false);
const bannerErrorSignal = signal<string | null>(null);
const cmdKDrawerOpenSignal = signal<boolean>(false);
const pendingSafetyCountSignal = signal<number>(0);
const traceDrawerOpenSignal = signal<boolean>(false);
const lazyTraceDrawerComponentSignal = signal<FunctionComponent<WorkflowTraceXRayDrawerProps> | null>(null);
const popupBlockedFallbackSignal = signal<boolean>(false);
const initialOpsSectionSignal = signal<"SAFETY_AUTONOMY" | undefined>(undefined);
let hasAutoSelectedLandingScreen = false;
const isPopupAuthCallback = handlePopupAuthCallbackIfPopup();

function parseInitialDeepLinkFromUrl(): {
  screen: WorkbenchScreenId | null;
  opsSection?: "SAFETY_AUTONOMY";
} {
  if (typeof window === "undefined") {
    return { screen: null };
  }
  if (window.location.pathname.startsWith("/auth/callback")) {
    return { screen: null };
  }
  const sp = new URLSearchParams(window.location.search);
  if (sp.has("code") || sp.has("state")) {
    return { screen: null };
  }
  const rawScreen = (sp.get("screen") ?? "").trim().toLowerCase();
  const rawStage = (sp.get("stage") ?? "").trim();
  if (
    rawScreen === "5b" ||
    rawScreen === "screen-5b-compiler-epochs" ||
    (!rawScreen && /^[1-5]$/.test(rawStage))
  ) {
    return { screen: "screen-5b-compiler-epochs" };
  }
  if (rawScreen === "4" || rawScreen === "screen-4-ops-finops") {
    const sec = (sp.get("section") ?? "").trim().toLowerCase();
    return {
      screen: "screen-4-ops-finops",
      opsSection: sec === "safety" || sec === "safety_autonomy" ? "SAFETY_AUTONOMY" : undefined,
    };
  }
  return { screen: null };
}

subscribeSafetyRevocationFence(() => {
  if (principalSignal.value && !sessionExpiredSignal.value?.expired) {
    void refreshAuthenticatedViews(personaLensSignal.value);
  }
});

// Global `Cmd+K / Ctrl+K` Quick Reference Desk slide-over drawer (`Q-SS-24`)
window.addEventListener("keydown", (ev: KeyboardEvent) => {
  // Some synthetic key events (browser autofill, for example) carry no `key`.
  const pressedKey = typeof ev.key === "string" ? ev.key : "";
  if ((ev.metaKey || ev.ctrlKey) && pressedKey.toLowerCase() === "k") {
    ev.preventDefault();
    if (principalSignal.value) {
      cmdKDrawerOpenSignal.value = !cmdKDrawerOpenSignal.value;
    }
  } else if (pressedKey === "Escape" && cmdKDrawerOpenSignal.value) {
    cmdKDrawerOpenSignal.value = false;
  }
});

let lastHandledEpochSeq = epochSyncTickSignal.value.seq;
effect(() => {
  const tick = epochSyncTickSignal.value;
  if (tick.seq > lastHandledEpochSeq) {
    lastHandledEpochSeq = tick.seq;
    if (sessionExpiredSignal.value?.expired) {
      return;
    }
    void fetchAuthBootstrapConfig()
      .then((cfg) => {
        authConfigSignal.value = cfg;
        setInMemoryEntraBootstrapConfig(cfg);
      })
      .catch((err: unknown) => {
        bannerErrorSignal.value = reportUiDiagnosticError("epochBootstrapSync", err);
      });
    void refreshAuthenticatedViews(personaLensSignal.value);
  }
});

effect(() => {
  const diag = uiDiagnosticNoticeSignal.value;
  if (diag && !bannerErrorSignal.value) {
    bannerErrorSignal.value = diag.message;
  }
});

function selectRoleAwareLandingScreen(me: PrincipalProfilePayload): WorkbenchScreenId {
  const deepLink = parseInitialDeepLinkFromUrl();
  if (deepLink.opsSection) {
    initialOpsSectionSignal.value = deepLink.opsSection;
  }
  if (deepLink.screen) {
    return deepLink.screen;
  }
  const roles = new Set(me.effective_roles);
  if (roles.has("CATALOG_STEWARD") || roles.has("SAFETY_APPROVER")) {
    return "screen-5a-intake-triage";
  }
  if (roles.has("QUOTATION_ENGINEER")) {
    return "screen-1-enquiries";
  }
  return "screen-4-ops-finops";
}

// Each refresh gets a number. Calls can overlap (a lens switch, the epoch effect, a safety
// revocation); only the newest one may write its results, so the screen never ends up showing
// one lens's data under another lens.
let refreshAuthenticatedViewsSeq = 0;

async function refreshAuthenticatedViews(lens: PersonaLensSelection): Promise<void> {
  const refreshSeq = ++refreshAuthenticatedViewsSeq;
  const superseded = (): boolean => refreshSeq !== refreshAuthenticatedViewsSeq;
  if (!hasActiveWorkbenchAuth()) {
    if (sessionExpiredSignal.value?.expired) {
      // Preserve principalSignal mounted on screen so unsaved drafts are never wiped while waiting for 1-click re-sign-in
      return;
    }
    principalSignal.value = null;
    migrationsSignal.value = null;
    finopsSignal.value = null;
    wormPinsSignal.value = null;
    return;
  }
  migrationsLoadingSignal.value = true;
  migrationsErrorSignal.value = null;
  try {
    const me = await fetchPrincipalMe(lens);
    if (superseded()) {
      return;
    }
    principalSignal.value = me;
    if (!hasAutoSelectedLandingScreen) {
      hasAutoSelectedLandingScreen = true;
      activeScreenSignal.value = selectRoleAwareLandingScreen(me);
    }
    const canReadAdminMigrations = me.effective_permissions.includes(
      "INSPECT_SCHEMA_AND_WORM_AUDIT"
    );
    const canReadSafetyCockpit =
      me.effective_permissions.includes("RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE") ||
      me.effective_permissions.includes("COSIGN_EPOCH_SAFETY_SEAL");
    const [mig, fin, worm, cockpit] = await Promise.all([
      canReadAdminMigrations ? fetchAdminMigrations(lens) : Promise.resolve(null),
      fetchFinOpsSummary(lens),
      fetchGovernanceWormPins(lens),
      canReadSafetyCockpit
        ? fetchUnifiedSafetyCockpit(lens).catch((err: unknown) => {
            reportUiDiagnosticError("safetyCockpitPoll", err, { quietConsoleOnly: true });
            return null;
          })
        : Promise.resolve(null),
    ]);
    if (superseded()) {
      return;
    }
    migrationsSignal.value = mig;
    finopsSignal.value = fin;
    wormPinsSignal.value = worm;
    pendingSafetyCountSignal.value = cockpit ? cockpit.actionable_items.length : 0;
  } catch (err) {
    if (superseded()) {
      return;
    }
    const msg = err instanceof Error ? err.message : String(err);
    migrationsErrorSignal.value = msg;
    bannerErrorSignal.value = msg;
  } finally {
    if (!superseded()) {
      migrationsLoadingSignal.value = false;
    }
  }
}

async function initializeWorkbenchApp(): Promise<void> {
  authBusySignal.value = true;
  try {
    const [healthRes, cfgRes] = await Promise.all([
      fetchHealthz().catch((err: unknown) => {
        reportUiDiagnosticError("healthzStartupProbe", err, { quietConsoleOnly: true });
        return null;
      }),
      fetchAuthBootstrapConfig(),
    ]);
    if (healthRes) {
      healthSignal.value = healthRes;
    }
    authConfigSignal.value = cfgRes;
    setInMemoryEntraBootstrapConfig(cfgRes);

    if (cfgRes.auth_mode !== "ENTRA_OIDC_V2") {
      fetchLegacyCartridgeSummary()
        .then((s) => {
          legacySummarySignal.value = s;
        })
        .catch((err: unknown) => {
          reportUiDiagnosticError("legacySummaryProbe", err, { quietConsoleOnly: true });
        });
    }

    const consumed =
      cfgRes.auth_mode === "ENTRA_OIDC_V2"
        ? await consumeEntraPkceCallbackIfPresent(cfgRes)
        : false;
    if (consumed) {
      await refreshAuthenticatedViews(personaLensSignal.value);
    } else {
      try {
        const resumedMe = await fetchPrincipalMe(personaLensSignal.value, {
          allowSessionProbe: true,
        });
        setSessionCookieAuthenticated(true);
        principalSignal.value = resumedMe;
        await refreshAuthenticatedViews(personaLensSignal.value);
      } catch {
        setSessionCookieAuthenticated(false);
      }
    }
  } catch (err) {
    bannerErrorSignal.value = err instanceof Error ? err.message : String(err);
  } finally {
    authBusySignal.value = false;
  }
}

if (!isPopupAuthCallback) {
  void initializeWorkbenchApp();
}

function resolveLocalDevPersonaKey(cfg: AuthBootstrapConfig): string {
  const personas = cfg.stage1_personas ?? [];
  const chosen = localDevPersonaKeySignal.value;
  if (chosen && personas.some((p) => p.persona_key === chosen)) {
    return chosen;
  }
  return personas[0]?.persona_key ?? "";
}

function handleSignInClick(): void {
  const cfg = authConfigSignal.value;
  if (!cfg) {
    return;
  }
  bannerErrorSignal.value = null;
  clearSessionExpiredNotice();
  popupBlockedFallbackSignal.value = false;
  authBusySignal.value = true;
  const signIn = isEphemeralOidcAuthMode(cfg.auth_mode)
    ? startLocalDevPersonaSession(resolveLocalDevPersonaKey(cfg))
    : startEntraPkceRedirectLogin(cfg);
  signIn
    .then(async () => {
      if (isEphemeralOidcAuthMode(cfg.auth_mode)) {
        await refreshAuthenticatedViews(personaLensSignal.value);
      }
    })
    .catch((err: unknown) => {
      bannerErrorSignal.value = err instanceof Error ? err.message : String(err);
    })
    .finally(() => {
      authBusySignal.value = false;
    });
}

function handleSignOutClick(): void {
  void postLogoutAuthSession().catch((err: unknown) => {
    reportUiDiagnosticError("logoutSession", err, { quietConsoleOnly: true });
  });
  clearInMemoryAccessToken();
  clearSessionExpiredNotice();
  popupBlockedFallbackSignal.value = false;
  clearWorkbenchClientRamCaches();
  clearDemandRamPagePngCache();
  hasAutoSelectedLandingScreen = false;
  principalSignal.value = null;
  migrationsSignal.value = null;
  finopsSignal.value = null;
  wormPinsSignal.value = null;
  pendingSafetyCountSignal.value = 0;
  traceDrawerOpenSignal.value = false;
  personaLensSignal.value = "ALL";
  bannerErrorSignal.value = null;
}

function handleOpenTraceXRayDrawer(): void {
  if (
    principalSignal.value?.can_inspect_workflow_traces !== true ||
    !principalSignal.value.effective_roles.includes("PLATFORM_DIAGNOSTICS_DEV")
  ) {
    return;
  }
  traceDrawerOpenSignal.value = true;
  if (!lazyTraceDrawerComponentSignal.value) {
    void import("./components/WorkflowTraceXRayDrawer")
      .then((mod) => {
        lazyTraceDrawerComponentSignal.value = mod.WorkflowTraceXRayDrawer;
      })
      .catch((err: unknown) => {
        bannerErrorSignal.value = reportUiDiagnosticError("loadTraceXRayChunk", err);
        traceDrawerOpenSignal.value = false;
      });
  }
}

function handleSelectPersonaLens(nextLens: PersonaLensSelection): void {
  personaLensSignal.value = nextLens;
  bannerErrorSignal.value = null;
  if (
    traceDrawerOpenSignal.value &&
    nextLens !== "ALL" &&
    nextLens !== "PLATFORM_DIAGNOSTICS_DEV"
  ) {
    traceDrawerOpenSignal.value = false;
  }
  void refreshAuthenticatedViews(nextLens);
}

function handleStepUpReauth(): void {
  const cfg = authConfigSignal.value;
  if (!cfg) {
    return;
  }
  if (isEphemeralOidcAuthMode(cfg.auth_mode)) {
    bannerErrorSignal.value = null;
    authBusySignal.value = true;
    startLocalDevPersonaSession(resolveLocalDevPersonaKey(cfg))
      .then(async () => {
        clearSessionExpiredNotice();
        await refreshAuthenticatedViews(personaLensSignal.value);
      })
      .catch((err: unknown) => {
        bannerErrorSignal.value = err instanceof Error ? err.message : String(err);
      })
      .finally(() => {
        authBusySignal.value = false;
      });
    return;
  }

  // Synchronous click-triggered window.open BEFORE any await so popup blockers permit the auth window
  const popup = openStepUpPopupWindow();
  if (!popup) {
    popupBlockedFallbackSignal.value = true;
    bannerErrorSignal.value =
      "Your browser blocked the verification popup. Click \"Verify Identity in Popup\" below to verify in place without losing unsaved work.";
    return;
  }

  popupBlockedFallbackSignal.value = false;
  bannerErrorSignal.value = null;
  authBusySignal.value = true;
  completeEntraPkcePopupAuth(cfg, popup, { forceStepUpReauth: true })
    .then(async (outcome) => {
      if (outcome === "COMPLETED") {
        clearSessionExpiredNotice();
        await refreshAuthenticatedViews(personaLensSignal.value);
      }
    })
    .catch((err: unknown) => {
      bannerErrorSignal.value = err instanceof Error ? err.message : String(err);
    })
    .finally(() => {
      authBusySignal.value = false;
    });
}

function handleSessionReauthClick(): void {
  handleStepUpReauth();
}

function handleRedirectFallbackSignIn(): void {
  const cfg = authConfigSignal.value;
  if (!cfg) {
    return;
  }
  popupBlockedFallbackSignal.value = false;
  bannerErrorSignal.value = null;
  authBusySignal.value = true;
  void startEntraPkceRedirectLogin(cfg, { forceStepUpReauth: true }).catch((err: unknown) => {
    bannerErrorSignal.value = err instanceof Error ? err.message : String(err);
    authBusySignal.value = false;
  });
}

function handleSignTestGovernancePin(): void {
  if (!hasActiveWorkbenchAuth()) {
    return;
  }
  signingPinBusySignal.value = true;
  bannerErrorSignal.value = null;
  postSignTestGovernancePin(personaLensSignal.value)
    .then(async () => {
      await refreshAuthenticatedViews(personaLensSignal.value);
    })
    .catch((err: unknown) => {
      bannerErrorSignal.value = err instanceof Error ? err.message : String(err);
    })
    .finally(() => {
      signingPinBusySignal.value = false;
    });
}

function App() {
  const activeScreen = activeScreenSignal.value;
  const errBanner = bannerErrorSignal.value;
  const principal = principalSignal.value;
  const coldWaking = coldWakeActiveSignal.value;
  const sessionExpired = sessionExpiredSignal.value;
  const popupBlocked = popupBlockedFallbackSignal.value;
  const canInspectWorkflowTraces =
    principal?.can_inspect_workflow_traces === true &&
    principal.effective_roles.includes("PLATFORM_DIAGNOSTICS_DEV");

  return (
    <div class="ap-shell">
      <TopTelemetryBar
        authConfig={authConfigSignal.value}
        health={healthSignal.value}
        principal={principal}
        finopsData={finopsSignal.value}
        personaLens={personaLensSignal.value}
        authBusy={authBusySignal.value}
        activeScreen={activeScreen}
        screenTabs={WORKBENCH_SCREEN_TABS}
        pendingSafetyCount={pendingSafetyCountSignal.value}
        onSelectScreen={(screenId) => {
          bannerErrorSignal.value = null;
          uiDiagnosticNoticeSignal.value = null;
          activeScreenSignal.value = screenId;
        }}
        onSignInClick={handleSignInClick}
        onSignOutClick={handleSignOutClick}
        onStepUpReauthClick={handleStepUpReauth}
        onSelectPersonaLens={handleSelectPersonaLens}
        onOpenTraceXRay={canInspectWorkflowTraces ? handleOpenTraceXRayDrawer : undefined}
      />

      <main
        style={{
          flex: 1,
          width: "100%",
          maxWidth: "1360px",
          margin: "0 auto",
          padding: principal ? "22px 20px 56px 20px" : "36px 20px",
        }}
      >
        {sessionExpired?.expired && (
          <div
            role="alert"
            data-testid="session-expired-reauth-banner"
            style={{
              position: "sticky",
              top: "10px",
              zIndex: 80,
              marginBottom: "16px",
              padding: "12px 16px",
              borderRadius: "12px",
              background: "#FFFBEB",
              border: "1px solid #F59E0B",
              color: "#78350F",
              fontSize: "13px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "12px",
              boxShadow: "0 6px 20px rgba(146, 64, 14, 0.14)",
            }}
          >
            <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
              <strong style={{ fontSize: "13.5px", color: "#92400E" }}>
                Your sign-in session expired (HTTP 401). Your unsaved screen state is preserved in place.
              </strong>
              <span style={{ fontSize: "12px", color: "#92400E" }}>
                {sessionExpired.reason}
              </span>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
              <button
                type="button"
                data-testid="session-expired-reauth-btn"
                class="ap-btn ap-btn-primary ap-btn-sm"
                disabled={authBusySignal.value}
                onClick={handleSessionReauthClick}
              >
                {popupBlocked ? "Verify Identity in Popup" : "Re-Sign In in Popup"}
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                disabled={authBusySignal.value}
                onClick={handleRedirectFallbackSignIn}
              >
                Redirect Sign-In
              </button>
            </div>
          </div>
        )}

        {!sessionExpired?.expired && popupBlocked && (
          <div
            role="alert"
            data-testid="popup-blocked-stepup-banner"
            style={{
              marginBottom: "14px",
              padding: "12px 16px",
              borderRadius: "12px",
              background: "#FFFBEB",
              border: "1px solid #F59E0B",
              color: "#78350F",
              fontSize: "13px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "10px",
            }}
          >
            <span>
              Browser blocked the verification popup. Click below to open the Microsoft Entra identity popup
              without losing your current tab work.
            </span>
            <div style={{ display: "flex", gap: "8px" }}>
              <button
                type="button"
                class="ap-btn ap-btn-primary ap-btn-sm"
                onClick={handleStepUpReauth}
              >
                Verify Identity in Popup
              </button>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                onClick={() => {
                  popupBlockedFallbackSignal.value = false;
                }}
              >
                Dismiss
              </button>
            </div>
          </div>
        )}

        {coldWaking && (
          <div
            role="status"
            data-testid="cold-wake-status-banner"
            style={{
              marginBottom: "14px",
              padding: "10px 14px",
              borderRadius: "12px",
              background: "rgba(0, 113, 227, 0.08)",
              border: "1px solid rgba(0, 113, 227, 0.22)",
              color: "#0071E3",
              fontSize: "13px",
              fontWeight: 500,
              display: "flex",
              alignItems: "center",
              gap: "10px",
            }}
          >
            <span class="ap-dot ap-dot-blue" />
            <span>Waking Workbench server from scale-to-zero sleep… this takes ~10–35 seconds on first click.</span>
          </div>
        )}
        {errBanner && (
          <div
            style={{
              marginBottom: "16px",
              padding: "12px 16px",
              borderRadius: "12px",
              background: "#FEF2F2",
              border: "1px solid rgba(215,0,21,0.22)",
              color: "#D70015",
              fontSize: "13px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "12px",
            }}
          >
            <span>
              {errBanner}
              {lastClientTraceIdSignal.value && (
                <span style={{ marginLeft: "8px", fontSize: "11.5px", color: "#991B1B" }}>
                  · Support Reference ID:{" "}
                  <code>{formatSupportReferenceId(lastClientTraceIdSignal.value)}</code>
                </span>
              )}
            </span>
            <button
              type="button"
              onClick={() => {
                bannerErrorSignal.value = null;
              }}
              class="ap-btn ap-btn-danger-ghost ap-btn-sm"
            >
              Dismiss
            </button>
          </div>
        )}

        <ScreenErrorBoundary screenLabel={activeScreen}>
          <WorkbenchScreenBody
            activeScreen={activeScreen}
            personaLens={personaLensSignal.value}
            principal={principal}
            authConfig={authConfigSignal.value}
            authBusy={authBusySignal.value}
            localDevPersonaKey={
              authConfigSignal.value ? resolveLocalDevPersonaKey(authConfigSignal.value) : ""
            }
            onSelectLocalDevPersona={(key) => {
              localDevPersonaKeySignal.value = key;
            }}
            health={healthSignal.value}
            migrationsData={migrationsSignal.value}
            finopsData={finopsSignal.value}
            wormPinsData={wormPinsSignal.value}
            migrationsLoading={migrationsLoadingSignal.value}
            signingPinBusy={signingPinBusySignal.value}
            migrationsError={migrationsErrorSignal.value}
            legacySummary={legacySummarySignal.value}
            onSignInClick={handleSignInClick}
            onStepUpReauth={handleStepUpReauth}
            onRefreshMigrations={() => {
              void refreshAuthenticatedViews(personaLensSignal.value);
            }}
            onSignTestGovernancePin={handleSignTestGovernancePin}
            onSelectScreen={(screenId, opts) => {
              if (screenId === "screen-4-ops-finops" && opts?.opsSection === "SAFETY_AUTONOMY") {
                initialOpsSectionSignal.value = "SAFETY_AUTONOMY";
              }
              activeScreenSignal.value = screenId;
            }}
            initialOpsSection={initialOpsSectionSignal.value}
          />
        </ScreenErrorBoundary>
      </main>

      {principal && cmdKDrawerOpenSignal.value && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Quick Catalog Reference Slide-Over Drawer (Cmd+K)"
          class="ap-sheet-backdrop"
          data-testid="cmd-k-reference-slideover"
          onClick={() => {
            cmdKDrawerOpenSignal.value = false;
          }}
          style={{ zIndex: 95 }}
        >
          <div
            class="ap-ql-sheet"
            onClick={(e) => e.stopPropagation()}
            style={{ padding: "20px", overflowY: "auto", background: "#F5F5F7" }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
              <strong>Quick Reference Desk (Cmd+K / Ctrl+K)</strong>
              <button
                type="button"
                class="ap-btn ap-btn-ghost ap-btn-sm"
                onClick={() => {
                  cmdKDrawerOpenSignal.value = false;
                }}
              >
                Close (Esc)
              </button>
            </div>
            <ConfigurationAndPhysicsWorkbench
              personaLens={personaLensSignal.value}
              surfaceMode="CMD_K_DRAWER"
              canSubmitFeedback={Boolean(
                principal.effective_permissions.includes("SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION")
              )}
              onDraftCreatedNavigateToScreen2={() => {
                cmdKDrawerOpenSignal.value = false;
                activeScreenSignal.value = "screen-2-review";
              }}
            />
          </div>
        </div>
      )}

      {principal &&
        principal.can_inspect_workflow_traces === true &&
        principal.effective_roles.includes("PLATFORM_DIAGNOSTICS_DEV") &&
        traceDrawerOpenSignal.value &&
        lazyTraceDrawerComponentSignal.value && (() => {
          const LazyDrawer = lazyTraceDrawerComponentSignal.value!;
          return (
            <LazyDrawer
              personaLens={personaLensSignal.value}
              effectiveRoles={principal.effective_roles}
              onClose={() => {
                traceDrawerOpenSignal.value = false;
              }}
              onRequestStepUpReauth={handleStepUpReauth}
            />
          );
        })()}

      <GlobalActivityPill authenticated={Boolean(principal)} personaLens={personaLensSignal.value} />
    </div>
  );
}

const root = document.getElementById("app");
if (root) {
  if (isPopupAuthCallback) {
    render(
      <div
        style={{
          padding: "32px 24px",
          fontFamily: "-apple-system, BlinkMacSystemFont, sans-serif",
          textAlign: "center",
          color: "#1D1D1F",
        }}
      >
        <p style={{ fontSize: "15px", fontWeight: 600 }}>Identity verification received</p>
        <p style={{ fontSize: "13px", color: "#6E6E73" }}>
          Returning control to your Quotation Workbench tab. You may close this window if it stays open.
        </p>
      </div>,
      root
    );
  } else {
    render(<App />, root);
  }
}
