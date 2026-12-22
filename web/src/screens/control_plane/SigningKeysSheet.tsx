/**
 * Props-Pure Notary Signing Keys Lifecycle Slide-Over Sheet
 * (`web/src/screens/control_plane/SigningKeysSheet.tsx` — `FR-02 § 2.2` & `FR-04 CLAIM-FR04-04`).
 *
 * Displays PostgreSQL-authoritative `Ed25519` WORM notary keys (`public.notary_public_keys`)
 * with human-readable lifecycle states and step-up-gated verify-only retirement.
 *
 * Strictly props-pure (zero network client imports, zero direct HTTP calls, zero Web Storage, unified `.ap-card`).
 */

export interface SigningKeyEntryViewDto {
  readonly key_id: string;
  readonly lifecycle_state: string;
  readonly environment_issuer_id: string;
  readonly public_key_prefix: string;
}

export interface SigningKeysSheetProps {
  readonly open: boolean;
  readonly activeNotaryKeyId: string | null;
  readonly keyring: readonly SigningKeyEntryViewDto[];
  readonly canGovernKeys: boolean;
  readonly busy: boolean;
  readonly onRetireKey: (keyId: string) => void;
  readonly onClose: () => void;
}

function humanizeKeyState(state: string): {
  readonly label: string;
  readonly bg: string;
  readonly fg: string;
} {
  if (state === "ACTIVE") {
    return { label: "Active Signing Key", bg: "#E8F8EE", fg: "#15803D" };
  }
  if (state === "RETIRED_VERIFY_ONLY") {
    return { label: "Retired (Verify-Only)", bg: "#F5F5F7", fg: "#424245" };
  }
  if (state === "COMPROMISED_REVOKED") {
    return { label: "Revoked", bg: "#FEF2F2", fg: "#D70015" };
  }
  return { label: "Historical Key", bg: "#F5F5F7", fg: "#6E6E73" };
}

export function SigningKeysSheet(props: SigningKeysSheetProps) {
  const {
    open,
    activeNotaryKeyId,
    keyring,
    canGovernKeys,
    busy,
    onRetireKey,
    onClose,
  } = props;

  if (!open) {
    return null;
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Cryptographic Signing Keys"
      class="ap-sheet-backdrop"
      data-testid="signing-keys-sheet"
      onClick={onClose}
      style={{ zIndex: 92 }}
    >
      <div
        class="ap-confirm-sheet"
        data-testid="screen4-finops-topup-and-keyring-card"
        onClick={(e) => e.stopPropagation()}
        style={{
          width: "min(560px, 95vw)",
          display: "flex",
          flexDirection: "column",
          gap: "16px",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "17px", fontWeight: 600, color: "#1D1D1F" }}>
              Audit Signing Keys
            </h2>
            <p style={{ margin: "4px 0 0 0", fontSize: "12.5px", color: "#6E6E73" }}>
              Ed25519 notary keys sealing cryptographic audit events in PostgreSQL.
            </p>
          </div>
          <button type="button" class="ap-btn ap-btn-ghost ap-btn-sm" onClick={onClose}>
            Done
          </button>
        </div>

        {activeNotaryKeyId && (
          <div
            class="ap-card"
            style={{
              padding: "12px 14px",
              background: "#F5F5F7",
              fontSize: "12.5px",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "10px",
              flexWrap: "wrap",
            }}
          >
            <span style={{ color: "#424245" }}>Current Active Ledger Key</span>
            <code style={{ fontFamily: "var(--ap-mono)", fontSize: "12px", fontWeight: 600 }}>
              {activeNotaryKeyId}
            </code>
          </div>
        )}

        {keyring.length === 0 ? (
          <div
            class="ap-card"
            style={{ padding: "16px", background: "#FBFBFD", fontSize: "13px", color: "#6E6E73" }}
          >
            No signing keys registered in this workspace yet.
          </div>
        ) : (
          <div class="ap-list">
            {keyring.map((kr) => {
              const badge = humanizeKeyState(kr.lifecycle_state);
              return (
                <div key={kr.key_id} class="ap-list-row" style={{ flexWrap: "wrap" }}>
                  <div style={{ display: "flex", flexDirection: "column", gap: "3px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <code style={{ fontFamily: "var(--ap-mono)", fontSize: "12.5px", fontWeight: 600 }}>
                        {kr.key_id}
                      </code>
                      <span
                        style={{
                          padding: "2px 8px",
                          borderRadius: "999px",
                          fontSize: "11px",
                          fontWeight: 600,
                          background: badge.bg,
                          color: badge.fg,
                        }}
                      >
                        {badge.label}
                      </span>
                    </div>
                    <div style={{ fontSize: "11.5px", color: "#6E6E73" }}>
                      Issuer: {kr.environment_issuer_id || "Managed Notary"} · Public Key Prefix:{" "}
                      <code style={{ fontFamily: "var(--ap-mono)" }}>
                        {kr.public_key_prefix ? `${kr.public_key_prefix.slice(0, 12)}…` : "—"}
                      </code>
                    </div>
                  </div>

                  {canGovernKeys && kr.lifecycle_state === "ACTIVE" && keyring.length > 1 && (
                    <button
                      type="button"
                      class="ap-btn ap-btn-ghost ap-btn-sm"
                      disabled={busy}
                      onClick={() => onRetireKey(kr.key_id)}
                    >
                      Retire to Verify-Only
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
