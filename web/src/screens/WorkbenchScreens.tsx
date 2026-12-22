/**
 * Unified `Screens 1..5B` Apple HIG Workbench Views (`WorkbenchScreens.tsx` — μ M1-UI / `FR-02`).
 *
 * - Centered Apple Sign-In Card (zero raw `/api/v1/healthz` `uid=10001` dump)
 * - Screen 4 (`Control Plane`): delegates cleanly to `ControlPlaneShell.tsx` (`Operations | Spend`
 *   segmented switcher, lazy `<= 3` GETs per segment, zero developer SQL/residency clutter)
 * - Screen 3 (`UAT`): hosts `SupplyPavaCalibrationCard` alongside `DemandUatCrucibleSection`
 * - Zero browser Web Storage and zero raw HTML injection (`FG-15`).
 */

import { useEffect, useState } from "preact/hooks";
import {
  fetchSupplyPavaCalibration,
  postFitSupplyPavaCalibration,
} from "../api/client";
import { AdaptiveBatchPoller } from "../components/AdaptiveBatchPoller";
import { ChevronRightIcon, LockIcon } from "../components/AppleIcons";
import { ConfigurationAndPhysicsWorkbench } from "../components/ConfigurationAndPhysicsWorkbench";
import { Screen5ASourceDropDrawer } from "../components/Screen5ASourceDropDrawer";
import { reportUiDiagnosticError } from "../state/coldWakeStore";
import type {
  AdminMigrationsPayload,
  AuthBootstrapConfig,
  FinOpsSummaryPayload,
  GovernanceWormPinsPayload,
  HealthzPayload,
  LegacySummaryPayload,
  PersonaLensSelection,
  PrincipalProfilePayload,
  SupplyPavaCalibrationOverviewDto,
  WorkbenchScreenId,
} from "../types/api";
import { deriveTenantMonogram } from "../types/supplyPureGuards";
import { ControlPlaneShell } from "./control_plane/ControlPlaneShell";
import type { OperationsSectionId } from "./control_plane/ControlPlaneOperationsView";
import { DemandUatCrucibleSection } from "./demand/DemandUatCrucibleSection";
import { EnquiryInboxWorkspace } from "./demand/EnquiryInboxWorkspace";
import { ProposalReleaseGateWorkspace } from "./demand/ProposalReleaseGateWorkspace";
import { QuotationCopilotWorkspace } from "./demand/QuotationCopilotWorkspace";
import { SupplyPavaCalibrationCard } from "./demand/panels/SupplyPavaCalibrationCard";
import { Screen5BCompilerShell } from "./Screen5SupplyStudio/Screen5BCompilerShell";

export interface ScreenTabMeta {
  id: WorkbenchScreenId;
  shortLabel: string;
  title: string;
  primaryRoles: string;
}

export const WORKBENCH_SCREEN_TABS: readonly ScreenTabMeta[] = [
  {
    id: "screen-5a-intake-triage",
    shortLabel: "Catalogs",
    title: "Catalogs — Library, Review & Publish, and Watched Folders",
    primaryRoles: "CATALOG_STEWARD",
  },
  {
    id: "screen-5b-compiler-epochs",
    shortLabel: "Catalog Studio",
    title: "Catalog Studio — Domain Rulebook & Epoch Promotion Studio",
    primaryRoles: "CATALOG_STEWARD + SAFETY_APPROVER",
  },
  {
    id: "screen-5c-reference-desk",
    shortLabel: "Product Lookup",
    title: "Product Lookup — < 2 ms Zero-LLM Catalog Solver, EPC Profiles & Legacy Decoder",
    primaryRoles: "QUOTATION_ENGINEER / CATALOG_STEWARD / SAFETY_APPROVER",
  },
  {
    id: "screen-4-ops-finops",
    shortLabel: "Control Plane",
    title: "Control Plane — Operations, Team Access & Cloud Spend",
    primaryRoles: "FINOPS_ADMIN (Read-Only Lens for Authorized Roles)",
  },
  {
    id: "screen-1-enquiries",
    shortLabel: "Enquiries",
    title: "Enquiries — Customer Technical Enquiry Queue",
    primaryRoles: "QUOTATION_ENGINEER",
  },
  {
    id: "screen-2-review",
    shortLabel: "Quotes",
    title: "Quotes — Engineering Compliance & Proposal Cockpit",
    primaryRoles: "QUOTATION_ENGINEER",
  },
  {
    id: "screen-3-uat",
    shortLabel: "UAT",
    title: "UAT — Constructive Crucible & Scorecard",
    primaryRoles: "SAFETY_APPROVER / FINOPS_ADMIN / CATALOG_STEWARD",
  },
];

export const CANONICAL_WORM_AUDIT_EVENT_FILTERS: readonly string[] = [
  "EPOCH_WORM_SEALED",
  "FINOPS_ENVELOPE_TOPUP",
  "USER_ACCESS_ROLE_GRANTED",
  "USER_ACCESS_REVOKED",
  "NORMATIVE_PACK_RELEASE_SEALED",
];

interface WorkbenchScreenBodyProps {
  activeScreen: WorkbenchScreenId;
  personaLens: PersonaLensSelection;
  principal: PrincipalProfilePayload | null;
  authConfig?: AuthBootstrapConfig | null;
  authBusy?: boolean;
  health: HealthzPayload | null;
  migrationsData: AdminMigrationsPayload | null;
  finopsData: FinOpsSummaryPayload | null;
  wormPinsData: GovernanceWormPinsPayload | null;
  migrationsLoading: boolean;
  signingPinBusy: boolean;
  migrationsError: string | null;
  legacySummary: LegacySummaryPayload | null;
  onSignInClick?: () => void;
  onStepUpReauth?: () => void;
  /** Local sign-in only: the test persona the sign-in button uses. */
  localDevPersonaKey?: string;
  onSelectLocalDevPersona?: (personaKey: string) => void;
  onRefreshMigrations: () => void;
  onSignTestGovernancePin: () => void;
  onSelectScreen?: (screenId: WorkbenchScreenId, opts?: { opsSection?: OperationsSectionId }) => void;
  initialOpsSection?: OperationsSectionId;
}

function hasPerm(principal: PrincipalProfilePayload | null, perm: string): boolean {
  return Boolean(principal?.effective_permissions.includes(perm));
}

export function WorkbenchScreenBody(props: WorkbenchScreenBodyProps) {
  const {
    activeScreen,
    personaLens,
    principal,
    authConfig,
    authBusy,
    health,
    finopsData,
    wormPinsData,
    signingPinBusy,
    legacySummary,
    onSignInClick,
    onStepUpReauth,
    localDevPersonaKey,
    onSelectLocalDevPersona,
    onSignTestGovernancePin,
    onSelectScreen,
    initialOpsSection,
  } = props;

  const [fullLogoFailed, setFullLogoFailed] = useState<boolean>(false);
  const [pavaCalibration, setPavaCalibration] = useState<SupplyPavaCalibrationOverviewDto | null>(null);
  const [pavaBusy, setPavaBusy] = useState<boolean>(false);
  const [screenActionError, setScreenActionError] = useState<string | null>(null);

  // Shared Demand-Side Glassbox SPA state threaded across Screens 1..4 (`D-06 § 4.4`)
  const [selectedDemandCaseUuid, setSelectedDemandCaseUuid] = useState<string | null>(null);
  const [selectedDemandRevisionLabel, setSelectedDemandRevisionLabel] = useState<string>("R0");
  const [screen3ActiveTab, setScreen3ActiveTab] = useState<"RELEASE_GATE" | "UAT_CRUCIBLE">("RELEASE_GATE");
  const [controlPlaneOpsSection, setControlPlaneOpsSection] = useState<OperationsSectionId | undefined>(
    initialOpsSection
  );

  useEffect(() => {
    if (initialOpsSection) {
      setControlPlaneOpsSection(initialOpsSection);
    }
  }, [initialOpsSection]);

  function openDemandCaseRevision(
    caseUuid: string,
    revisionLabel: string,
    targetScreen: WorkbenchScreenId = "screen-2-review"
  ): void {
    setSelectedDemandCaseUuid(caseUuid);
    setSelectedDemandRevisionLabel(revisionLabel);
    onSelectScreen?.(targetScreen);
  }

  function requestStepUpReauth(): void {
    (onStepUpReauth ?? onSignInClick)?.();
  }

  // Lazy-load Supply PAVA Confidence Calibration solely inside its canonical `UAT [3]` home (`FR-02 § 3`)
  useEffect(() => {
    if (
      activeScreen !== "screen-3-uat" ||
      screen3ActiveTab !== "UAT_CRUCIBLE" ||
      !principal
    ) {
      return;
    }
    let active = true;
    fetchSupplyPavaCalibration(personaLens)
      .then((res) => {
        if (active) {
          setPavaCalibration(res);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          reportUiDiagnosticError("UAT.fetchSupplyPavaCalibration", err, { quietConsoleOnly: true });
        }
      });
    return () => {
      active = false;
    };
  }, [activeScreen, screen3ActiveTab, principal, personaLens]);

  if (!principal) {
    const dbOk = health?.postgres_pgbouncer_6432 === "CONNECTED_OK";
    const blobOk = health?.blob_storage === "CONNECTED_OK";
    const systemReady = dbOk && blobOk;

    return (
      <section
        data-testid="apple-signin-card"
        style={{
          minHeight: "68vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div
          class="ap-card"
          style={{
            width: "min(420px, 100%)",
            padding: "36px 32px",
            textAlign: "center",
          }}
        >
          {!fullLogoFailed ? (
            <div style={{ marginBottom: "18px", display: "flex", justifyContent: "center" }}>
              <img
                src="/api/v1/branding/full"
                alt={authConfig?.tenant_display_name ?? "Organization Logo"}
                data-testid="signin-brand-logo"
                onError={() => setFullLogoFailed(true)}
                style={{
                  maxHeight: "56px",
                  maxWidth: "240px",
                  width: "auto",
                  height: "auto",
                  objectFit: "contain",
                  display: "block",
                }}
              />
            </div>
          ) : (
            <>
              <div
                style={{
                  width: "48px",
                  height: "48px",
                  borderRadius: "14px",
                  background: "#1D1D1F",
                  color: "#FFFFFF",
                  fontSize: "17px",
                  fontWeight: 700,
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  marginBottom: "18px",
                }}
              >
                {deriveTenantMonogram(authConfig?.tenant_display_name ?? "")}
              </div>
              <h1 style={{ margin: 0, fontSize: "22px", fontWeight: 600, letterSpacing: "-0.02em", color: "#1D1D1F" }}>
                {authConfig?.tenant_display_name ?? "Quotation & Engineering Workbench"}
              </h1>
            </>
          )}
          <p style={{ margin: "6px 0 26px 0", fontSize: "14px", color: "#6E6E73" }}>
            Engineering Quotation &amp; Catalog Workbench
          </p>

          {authConfig?.auth_mode === "EPHEMERAL_OIDC_RS256" && (authConfig.stage1_personas?.length ?? 0) > 0 && (
            <label
              data-testid="signin-local-persona"
              style={{ display: "block", textAlign: "left", marginBottom: "12px", fontSize: "13px", color: "#3A3A3C" }}
            >
              Sign in as
              <select
                id="signin-local-persona-select"
                value={localDevPersonaKey ?? ""}
                disabled={Boolean(authBusy)}
                onChange={(e) => onSelectLocalDevPersona?.((e.currentTarget as HTMLSelectElement).value)}
                style={{ display: "block", width: "100%", marginTop: "6px", padding: "9px 10px", fontSize: "14px", borderRadius: "10px" }}
              >
                {(authConfig.stage1_personas ?? []).map((p) => (
                  <option key={p.persona_key} value={p.persona_key}>
                    {p.display_name}
                  </option>
                ))}
              </select>
            </label>
          )}

          <button
            type="button"
            data-testid="signin-primary-btn"
            disabled={Boolean(authBusy)}
            onClick={() => onSignInClick?.()}
            class="ap-btn ap-btn-primary"
            style={{ width: "100%", padding: "11px 16px", fontSize: "14px", borderRadius: "12px" }}
          >
            {authBusy
              ? "Authenticating…"
              : authConfig?.auth_mode === "EPHEMERAL_OIDC_RS256"
              ? "Sign In (Local Dev Persona)"
              : "Sign in with Microsoft"}
          </button>

          <p style={{ margin: "16px 0 0 0", fontSize: "12px", color: "#86868B", lineHeight: 1.5 }}>
            Protected by Microsoft Entra ID · Role-aware landing for Catalog Stewards, Engineers, and FinOps Admins.
          </p>

          <div
            style={{
              marginTop: "22px",
              paddingTop: "14px",
              borderTop: "1px solid rgba(0,0,0,0.06)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: "8px",
              fontSize: "12px",
              color: "#6E6E73",
            }}
          >
            <span class={`ap-dot ${systemReady ? "ap-dot-green" : "ap-dot-amber"}`} />
            <span>{systemReady ? "All systems operational · Central India" : "Connecting to Azure substrate…"}</span>
          </div>
        </div>
      </section>
    );
  }

  if (activeScreen === "screen-4-ops-finops") {
    const canGovernControlPlane = hasPerm(principal, "GOVERN_FINOPS_BUDGET_AND_KILL_SWITCH");

    return (
      <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
        <ControlPlaneShell
          personaLens={personaLens}
          principal={principal}
          canGovernControlPlane={canGovernControlPlane}
          initialOpsSection={controlPlaneOpsSection}
          finopsData={finopsData}
          initialWormPinsData={wormPinsData}
          onRequestStepUpReauth={requestStepUpReauth}
          onOpenQuoteRevision={(uuid, rev) => openDemandCaseRevision(uuid, rev, "screen-2-review")}
        />

        {/* Local Dev Ephemeral OIDC Harness (`0` DOM in Entra production!) */}
        {authConfig?.auth_mode === "EPHEMERAL_OIDC_RS256" && (
          <details class="ap-details" data-testid="screen4-diagnostics-drawer">
            <summary>
              <span>Local Dev Harness · Ed25519 Verified WORM &amp; Batch Poller</span>
              <span class="ap-chevron" style={{ color: "#6E6E73" }}>
                <ChevronRightIcon size={14} />
              </span>
            </summary>
            <div
              style={{
                marginTop: "14px",
                paddingTop: "14px",
                borderTop: "1px solid rgba(0,0,0,0.06)",
                display: "flex",
                flexDirection: "column",
                gap: "16px",
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: "10px",
                }}
              >
                <div style={{ fontSize: "12.5px", color: "#424245" }}>
                  Append an Ed25519 Verified governance pin to test local claim-check notary integrity.
                </div>
                <button
                  type="button"
                  onClick={onSignTestGovernancePin}
                  disabled={signingPinBusy}
                  class="ap-btn ap-btn-ghost ap-btn-sm"
                >
                  {signingPinBusy ? "Signing WORM Pin…" : "Sign Test Governance Pin (Blob + Ed25519)"}
                </button>
              </div>
              <AdaptiveBatchPoller personaLens={personaLens} surfaceLabel="Local Dev Harness (M0-03)" />
            </div>
          </details>
        )}
      </div>
    );
  }

  if (activeScreen === "screen-5a-intake-triage") {
    const canUploadCatalog = hasPerm(principal, "UPLOAD_SUPPLY_SOURCE");
    const canUploadCert = hasPerm(principal, "RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE");
    const canRatifyTriagePin = hasPerm(principal, "RATIFY_STANDARD_TRIAGE_PIN");
    return (
      <Screen5ASourceDropDrawer
        personaLens={personaLens}
        tenantId={principal.tenant_id}
        canUploadCatalog={canUploadCatalog}
        canUploadStatutoryCert={canUploadCert}
        canRatifyTriagePin={canRatifyTriagePin}
      />
    );
  }

  if (activeScreen === "screen-5b-compiler-epochs") {
    const canCurate = hasPerm(principal, "CURATE_GRAMMAR_PREFERENCES_AND_TEMPLATES");
    const canSafety = hasPerm(principal, "RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE");
    return (
      <Screen5BCompilerShell
        personaLens={personaLens}
        canCurateTemplates={canCurate}
        canSafetyApprove={canSafety}
        currentPrincipalOid={principal?.entra_oid ?? null}
        authAgeSeconds={principal?.auth_age_seconds ?? null}
        onRequestStepUpReauth={onStepUpReauth ?? onSignInClick}
        onNavigateToScreen={(screenId, opts) => {
          if (screenId === "screen-4-ops-finops" && opts?.opsSection) {
            setControlPlaneOpsSection(opts.opsSection);
          }
          onSelectScreen?.(screenId, opts);
        }}
      />
    );
  }

  if (activeScreen === "screen-5c-reference-desk") {
    const canFeedback = hasPerm(principal, "SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION");
    return (
      <ConfigurationAndPhysicsWorkbench
        personaLens={personaLens}
        surfaceMode="FULL_DESK_5C"
        canSubmitFeedback={canFeedback}
        onDraftCreatedNavigateToScreen2={() => {
          onSelectScreen?.("screen-2-review");
        }}
      />
    );
  }

  // Screens 1, 2, 3 — Demand-Side Glassbox SPA Orchestrators (`D-06 § 4.3` & `§ 4.4`)
  const canQuote = hasPerm(principal, "AUTHOR_AND_REVIEW_QUOTATIONS");
  const canFeedback = hasPerm(principal, "SUBMIT_CATALOG_FEEDBACK_OR_NOMINATION");
  const currentMeta = WORKBENCH_SCREEN_TABS.find((t) => t.id === activeScreen);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
      <section class="ap-card" style={{ padding: "20px 24px" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
            marginBottom: "12px",
          }}
        >
          <div>
            <h1 style={{ margin: 0, fontSize: "20px", fontWeight: 600, letterSpacing: "-0.02em" }}>
              {currentMeta?.shortLabel ?? "Workspace"}
            </h1>
            <p style={{ margin: "4px 0 0 0", fontSize: "13px", color: "#6E6E73" }}>{currentMeta?.title}</p>
          </div>
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "5px",
              fontSize: "12px",
              fontWeight: 600,
              padding: "4px 10px",
              borderRadius: "999px",
              background: canQuote ? "#E8F8EE" : "#F5F5F7",
              color: canQuote ? "#15803D" : "#6E6E73",
            }}
          >
            {!canQuote && <LockIcon size={12} />}
            <span>{canQuote ? "Quotation Authoring Unlocked" : "Read-Only Observer Lens"}</span>
          </span>
        </div>
        <div
          style={{
            padding: "12px 14px",
            borderRadius: "10px",
            background: "#F5F5F7",
            fontSize: "12.5px",
            color: "#424245",
          }}
        >
          Active Cartridge Epoch:{" "}
          <code style={{ fontFamily: "var(--ap-mono)", fontSize: "12px" }}>
            {legacySummary?.cartridge_epoch_id ??
              authConfig?.active_cartridge_epoch_id ??
              "AWAITING-FIRST-SEAL"}
          </code>{" "}
          · Integrity: <strong>{legacySummary?.linker_all_passed ? "Verified" : "Ready"}</strong> · Press{" "}
          <code>Cmd+K / Ctrl+K</code> anywhere to open Quick Product Lookup.
        </div>

        {!authConfig?.active_cartridge_epoch_id && (
          <div
            data-testid="day1-getting-started-card"
            style={{
              marginTop: "12px",
              padding: "12px 14px",
              borderRadius: "10px",
              background: "#EFF6FF",
              border: "1px solid #BFDBFE",
              fontSize: "12.5px",
              color: "#1E3A8A",
              display: "flex",
              flexDirection: "column",
              gap: "6px",
            }}
          >
            <strong>Day-1 Getting Started (3 Steps)</strong>
            <div>
              1. Upload product catalogues in <strong>Catalogs</strong> → 2. Review &amp; seal your first epoch in{" "}
              <strong>Catalog Studio</strong> → 3. Create or drop a buyer RFQ folder in <strong>Enquiries</strong>.
            </div>
          </div>
        )}

        {screenActionError && (
          <div
            role="alert"
            data-testid="workbench-screen-action-error"
            style={{
              marginTop: "12px",
              padding: "10px 14px",
              borderRadius: "10px",
              background: "#FEF2F2",
              border: "1px solid #FCA5A5",
              color: "#B91C1C",
              fontSize: "12.5px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "8px",
            }}
          >
            <span>{screenActionError}</span>
            <button
              type="button"
              class="ap-btn ap-btn-ghost ap-btn-sm"
              onClick={() => setScreenActionError(null)}
            >
              Dismiss
            </button>
          </div>
        )}
      </section>

      {activeScreen === "screen-1-enquiries" && (
        <EnquiryInboxWorkspace
          personaLens={personaLens}
          canAuthorQuotations={canQuote}
          activeCaseUuid={selectedDemandCaseUuid}
          activeRevisionLabel={selectedDemandRevisionLabel}
          onOpenQuoteCase={(uuid, rev) => openDemandCaseRevision(uuid, rev, "screen-2-review")}
          onOpenReferenceDesk={() => onSelectScreen?.("screen-5c-reference-desk")}
        />
      )}

      {activeScreen === "screen-2-review" && (
        <QuotationCopilotWorkspace
          personaLens={personaLens}
          caseUuid={selectedDemandCaseUuid}
          revisionLabel={selectedDemandRevisionLabel}
          canSubmitFeedback={canFeedback}
          onNavigateToEnquiries={() => onSelectScreen?.("screen-1-enquiries")}
          onNavigateToReleaseGate={() => {
            setScreen3ActiveTab("RELEASE_GATE");
            onSelectScreen?.("screen-3-uat");
          }}
        />
      )}

      {activeScreen === "screen-3-uat" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button
              type="button"
              class={`ap-btn ap-btn-sm ${screen3ActiveTab === "RELEASE_GATE" ? "ap-btn-primary" : "ap-btn-ghost"}`}
              onClick={() => setScreen3ActiveTab("RELEASE_GATE")}
            >
              Tab A · Proposal Release Gate, WORM Exports &amp; PO Gate
            </button>
            <button
              type="button"
              class={`ap-btn ap-btn-sm ${screen3ActiveTab === "UAT_CRUCIBLE" ? "ap-btn-primary" : "ap-btn-ghost"}`}
              onClick={() => setScreen3ActiveTab("UAT_CRUCIBLE")}
            >
              Tab B · Airlocked UAT Crucible, DEV-55 Overlays &amp; PAVA Calibration
            </button>
          </div>

          {screen3ActiveTab === "RELEASE_GATE" ? (
            <ProposalReleaseGateWorkspace
              personaLens={personaLens}
              caseUuid={selectedDemandCaseUuid}
              revisionLabel={selectedDemandRevisionLabel}
              currentActorOid={principal.entra_oid}
              stepUpAuthAgeSeconds={principal.auth_age_seconds ?? null}
              onRequestStepUpReauth={requestStepUpReauth}
              onSelectRevision={(uuid, rev) => {
                setSelectedDemandCaseUuid(uuid);
                setSelectedDemandRevisionLabel(rev);
              }}
              onBackToInbox={() => onSelectScreen?.("screen-1-enquiries")}
              onOpenCopilot={() => onSelectScreen?.("screen-2-review")}
            />
          ) : (
            <>
              <DemandUatCrucibleSection
                personaLens={personaLens}
                currentActorOid={principal.entra_oid}
                stepUpAuthAgeSeconds={principal.auth_age_seconds ?? null}
                onRequestStepUpReauth={requestStepUpReauth}
              />
              <SupplyPavaCalibrationCard
                overview={pavaCalibration}
                isBusy={pavaBusy}
                onRefresh={() => {
                  setPavaBusy(true);
                  void fetchSupplyPavaCalibration(personaLens)
                    .then(setPavaCalibration)
                    .catch((err: unknown) =>
                      setScreenActionError(reportUiDiagnosticError("fetchSupplyPavaCalibration", err))
                    )
                    .finally(() => setPavaBusy(false));
                }}
                onFitPavaCalibration={(params) => {
                  setPavaBusy(true);
                  setScreenActionError(null);
                  void postFitSupplyPavaCalibration(personaLens, { rationale: params.rationale })
                    .then(() => fetchSupplyPavaCalibration(personaLens))
                    .then(setPavaCalibration)
                    .catch((err: unknown) =>
                      setScreenActionError(reportUiDiagnosticError("postFitSupplyPavaCalibration", err))
                    )
                    .finally(() => setPavaBusy(false));
                }}
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}
