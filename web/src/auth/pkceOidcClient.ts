/**
 * Pure WebCrypto RFC-7636 OAuth 2.0 Authorization Code + PKCE Client (`pkceOidcClient.ts` — Q-S1P-16 & FR-01).
 *
 * Security Invariants:
 * 1. Access tokens, refresh tokens, and delegated Graph `User.ReadBasic.All` tokens live EXCLUSIVELY in
 *    module-private JavaScript RAM (`inMemoryAccessToken`, `inMemoryRefreshToken`, `inMemoryGraphReadBasicToken`)
 *    — ZERO token persistence in Web Storage (`FG-15` XSS token-exfiltration immune).
 * 2. Ephemeral single-use PKCE `code_verifier` + CSRF `state` live in `sessionStorage` ONLY across
 *    the ~2-second `/authorize` redirect and are deleted immediately upon callback consumption.
 * 3. Requests combined consent for `api://{entra_client_id}/Workbench.Access` and delegated
 *    `https://graph.microsoft.com/User.ReadBasic.All` on `/authorize`, exchanges single-audience
 *    `Workbench.Access` + `offline_access` on `/token`, and silently mints delegated `User.ReadBasic.All`
 *    tokens on demand in RAM so the backend Managed Identity holds ZERO app-only Graph roles (`PRIN-5.2`).
 */

import type { AuthBootstrapConfig } from "../types/api";

const PKCE_VERIFIER_SESSION_KEY = "quotation_oidc_pkce_verifier_v1";
const PKCE_STATE_SESSION_KEY = "quotation_oidc_pkce_state_v1";
const STEPUP_POPUP_WINDOW_NAME = "quotation_stepup_popup";
const POPUP_CALLBACK_MESSAGE_TYPE = "quotation_oidc_popup_callback_v1";
const POPUP_BROADCAST_CHANNEL_NAME = "quotation_oidc_popup_callback_v1";

export const GRAPH_USER_READ_BASIC_SCOPE = "https://graph.microsoft.com/User.ReadBasic.All";
const GRAPH_TOKEN_EXPIRY_SKEW_MS = 60_000;

// Module-private RAM-only token holders (NEVER written to Web Storage!)
let inMemoryAccessToken: string | null = null;
let inMemoryRefreshToken: string | null = null;
let inMemoryGraphReadBasicToken: string | null = null;
let inMemoryGraphTokenExpiresAtMs = 0;
let inMemoryEntraConfig: { readonly tenantId: string; readonly clientId: string } | null = null;
let sessionCookieAuthenticated = false;
// Opener-tab RAM-only state/verifier for popup step-up (NEVER written to Web Storage!)
let pendingPopupPkceState: { readonly stateNonce: string; readonly codeVerifier: string } | null = null;

export function getInMemoryAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function hasActiveWorkbenchAuth(): boolean {
  return Boolean(inMemoryAccessToken) || sessionCookieAuthenticated;
}

export function setSessionCookieAuthenticated(active: boolean): void {
  sessionCookieAuthenticated = active;
}

async function readErrorDetail(resp: Response): Promise<string> {
  try {
    const body = (await resp.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail) {
      return body.detail;
    }
  } catch {
    // fall through to the status line
  }
  return `${resp.status} ${resp.statusText}`.trim();
}

/**
 * Local development sign-in (`EPHEMERAL_OIDC_RS256`): asks the gateway's local token issuer for a
 * token for one test persona, then starts the session cookie exactly as the Entra flow does.
 */
export async function startLocalDevPersonaSession(personaKey: string): Promise<void> {
  const mintResp = await fetch("/api/v1/auth/local-dev/token", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "X-Requested-With": "QuotationWorkbench",
    },
    body: JSON.stringify({ persona_key: personaKey }),
  });
  if (!mintResp.ok) {
    throw new Error(`Local sign-in failed: ${await readErrorDetail(mintResp)}`);
  }
  const payload = (await mintResp.json()) as { access_token?: string };
  if (!payload.access_token) {
    throw new Error("Local sign-in failed: the gateway returned no access token.");
  }
  inMemoryAccessToken = payload.access_token;
  inMemoryRefreshToken = null;
  inMemoryGraphReadBasicToken = null;
  inMemoryGraphTokenExpiresAtMs = 0;

  const sessResp = await fetch("/api/v1/auth/session", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${payload.access_token}`,
      "X-Requested-With": "QuotationWorkbench",
    },
  });
  if (!sessResp.ok) {
    inMemoryAccessToken = null;
    throw new Error(`Local sign-in was refused: ${await readErrorDetail(sessResp)}`);
  }
  sessionCookieAuthenticated = true;
}

export function setInMemoryEntraBootstrapConfig(cfg: AuthBootstrapConfig | null): void {
  if (cfg?.entra_tenant_id && cfg?.entra_client_id) {
    inMemoryEntraConfig = {
      tenantId: cfg.entra_tenant_id,
      clientId: cfg.entra_client_id,
    };
  }
}

export function clearInMemoryAccessToken(): void {
  inMemoryAccessToken = null;
  inMemoryRefreshToken = null;
  inMemoryGraphReadBasicToken = null;
  inMemoryGraphTokenExpiresAtMs = 0;
  sessionCookieAuthenticated = false;
}

function bytesToBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    const b = bytes[i];
    if (b !== undefined) {
      binary += String.fromCharCode(b);
    }
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function generateRandomBase64Url(byteLength: number): string {
  const buf = new Uint8Array(byteLength);
  window.crypto.getRandomValues(buf);
  return bytesToBase64Url(buf);
}

async function computeS256CodeChallenge(verifier: string): Promise<string> {
  const encoded = new TextEncoder().encode(verifier);
  const digest = await window.crypto.subtle.digest("SHA-256", encoded);
  return bytesToBase64Url(new Uint8Array(digest));
}

export function buildCallbackRedirectUri(): string {
  return `${window.location.origin}/auth/callback`;
}

export function isEphemeralOidcAuthMode(mode: string | null | undefined): boolean {
  return mode === "EPHEMERAL_OIDC_RS256";
}

export const STEP_UP_MAX_AUTH_AGE_SECONDS = 900;
export const ADMIN_CONFIG_MAX_AUTH_AGE_SECONDS = 3600;

export function isStepUpAuthStale(
  authAgeSeconds: number | null | undefined,
  maxAgeSeconds: number = STEP_UP_MAX_AUTH_AGE_SECONDS
): boolean {
  return typeof authAgeSeconds === "number" && authAgeSeconds > maxAgeSeconds;
}

function buildEntraAuthorizeUrl(
  cfg: AuthBootstrapConfig,
  codeChallenge: string,
  stateNonce: string,
  options?: {
    forceSelectAccount?: boolean;
    forceStepUpReauth?: boolean;
    includeDirectoryConsent?: boolean;
  }
): string {
  if (!cfg.entra_tenant_id || !cfg.entra_client_id) {
    throw new Error("Microsoft Entra Tenant/Client ID is not configured on this gateway.");
  }
  const baseScope = `openid profile email api://${cfg.entra_client_id}/Workbench.Access`;
  const scope =
    options?.includeDirectoryConsent ?? true
      ? `${baseScope} offline_access ${GRAPH_USER_READ_BASIC_SCOPE}`
      : baseScope;
  const params = new URLSearchParams({
    client_id: cfg.entra_client_id,
    response_type: "code",
    redirect_uri: buildCallbackRedirectUri(),
    response_mode: "query",
    scope,
    state: stateNonce,
    code_challenge: codeChallenge,
    code_challenge_method: "S256",
  });
  if (options?.forceStepUpReauth) {
    params.set("prompt", "login");
    params.set("max_age", "0");
  } else if (options?.forceSelectAccount) {
    params.set("prompt", "select_account");
  }
  return `https://login.microsoftonline.com/${encodeURIComponent(cfg.entra_tenant_id)}/oauth2/v2.0/authorize?${params.toString()}`;
}

export async function startEntraPkceRedirectLogin(
  cfg: AuthBootstrapConfig,
  options?: {
    forceSelectAccount?: boolean;
    forceStepUpReauth?: boolean;
    includeDirectoryConsent?: boolean;
  }
): Promise<void> {
  if (!cfg.entra_tenant_id || !cfg.entra_client_id) {
    throw new Error("Microsoft Entra Tenant/Client ID is not configured on this gateway.");
  }
  setInMemoryEntraBootstrapConfig(cfg);

  const codeVerifier = generateRandomBase64Url(48);
  const stateNonce = generateRandomBase64Url(24);
  const codeChallenge = await computeS256CodeChallenge(codeVerifier);

  window.sessionStorage.setItem(PKCE_VERIFIER_SESSION_KEY, codeVerifier);
  window.sessionStorage.setItem(PKCE_STATE_SESSION_KEY, stateNonce);

  window.location.assign(buildEntraAuthorizeUrl(cfg, codeChallenge, stateNonce, options));
}

async function exchangeEntraAuthCodeAndStartSession(
  cfg: AuthBootstrapConfig,
  code: string,
  codeVerifier: string
): Promise<void> {
  if (!cfg.entra_tenant_id || !cfg.entra_client_id) {
    throw new Error("Microsoft Entra Tenant/Client ID is not configured on this gateway.");
  }
  const scope = `openid profile email offline_access api://${cfg.entra_client_id}/Workbench.Access`;
  const tokenBody = new URLSearchParams({
    client_id: cfg.entra_client_id,
    grant_type: "authorization_code",
    code,
    redirect_uri: buildCallbackRedirectUri(),
    code_verifier: codeVerifier,
    scope,
  });

  const tokenResp = await fetch(
    `https://login.microsoftonline.com/${encodeURIComponent(cfg.entra_tenant_id)}/oauth2/v2.0/token`,
    {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: tokenBody.toString(),
    }
  );

  const payload = (await tokenResp.json()) as {
    access_token?: string;
    refresh_token?: string;
    id_token?: string;
    error?: string;
    error_description?: string;
  };

  if (!tokenResp.ok || !payload.access_token) {
    throw new Error(
      `Entra Token Exchange Failed (${payload.error ?? tokenResp.status}): ${payload.error_description ?? "No token"}`
    );
  }

  inMemoryAccessToken = payload.access_token;
  inMemoryRefreshToken = payload.refresh_token ?? null;
  inMemoryGraphReadBasicToken = null;
  inMemoryGraphTokenExpiresAtMs = 0;

  try {
    const sessResp = await fetch("/api/v1/auth/session", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${payload.access_token}`,
        "X-Requested-With": "QuotationWorkbench",
      },
    });
    if (sessResp.ok) {
      sessionCookieAuthenticated = true;
    }
  } catch (sessionErr: unknown) {
    // RAM token still powers session if browser blocks cookies; surface non-empty diagnostic for gv08
    console.warn("Entra HttpOnly session cookie bridge failed; continuing with RAM Bearer token", sessionErr);
  }
}

export async function consumeEntraPkceCallbackIfPresent(cfg: AuthBootstrapConfig): Promise<boolean> {
  setInMemoryEntraBootstrapConfig(cfg);
  const url = new URL(window.location.href);
  const code = url.searchParams.get("code");
  const returnedState = url.searchParams.get("state");
  const oauthErr = url.searchParams.get("error");
  const oauthErrDesc = url.searchParams.get("error_description");

  if (oauthErr) {
    window.history.replaceState({}, document.title, "/");
    throw new Error(`Microsoft Entra Sign-In Error (${oauthErr}): ${oauthErrDesc ?? "Access denied"}`);
  }

  if (!code) {
    return false;
  }

  const expectedState = window.sessionStorage.getItem(PKCE_STATE_SESSION_KEY);
  const codeVerifier = window.sessionStorage.getItem(PKCE_VERIFIER_SESSION_KEY);
  window.sessionStorage.removeItem(PKCE_STATE_SESSION_KEY);
  window.sessionStorage.removeItem(PKCE_VERIFIER_SESSION_KEY);
  // Scrub single-use authorization code from browser address bar immediately
  window.history.replaceState({}, document.title, "/");

  if (!expectedState || !codeVerifier || returnedState !== expectedState) {
    throw new Error("OIDC PKCE state mismatch or expired login handshake. Please click Sign In again.");
  }

  await exchangeEntraAuthCodeAndStartSession(cfg, code, codeVerifier);
  return true;
}

interface PopupOidcCallbackMessage {
  readonly type: typeof POPUP_CALLBACK_MESSAGE_TYPE;
  readonly code: string | null;
  readonly state: string | null;
  readonly error: string | null;
  readonly errorDescription: string | null;
}

/**
 * Executed on `/auth/callback` when opened as an auth popup.
 * Sends ONLY `{ code, state }` (zero tokens) back to the opener tab via origin-pinned
 * `postMessage` + same-origin `BroadcastChannel` fallback, then closes the popup.
 */
export function handlePopupAuthCallbackIfPopup(): boolean {
  if (typeof window === "undefined") {
    return false;
  }
  const hasOpener = Boolean(window.opener) && window.opener !== window;
  const isNamedPopup = window.name === STEPUP_POPUP_WINDOW_NAME;
  if (!hasOpener && !isNamedPopup) {
    return false;
  }
  const url = new URL(window.location.href);
  if (url.pathname !== "/auth/callback") {
    return false;
  }
  // A tab that started the redirect sign-in itself holds the matching PKCE state in its own
  // sessionStorage (the step-up popup never does: its state lives in the opener's memory).
  // Such a tab may still have an opener, for example when it was opened from a link in
  // another tab. It is not the popup and must go on to exchange the code.
  if (!isNamedPopup) {
    let ownRedirectState: string | null = null;
    try {
      ownRedirectState = window.sessionStorage.getItem(PKCE_STATE_SESSION_KEY);
    } catch {
      ownRedirectState = null;
    }
    if (ownRedirectState && ownRedirectState === url.searchParams.get("state")) {
      return false;
    }
  }

  const payload: PopupOidcCallbackMessage = {
    type: POPUP_CALLBACK_MESSAGE_TYPE,
    code: url.searchParams.get("code"),
    state: url.searchParams.get("state"),
    error: url.searchParams.get("error"),
    errorDescription: url.searchParams.get("error_description"),
  };

  window.history.replaceState({}, document.title, "/");

  if (hasOpener) {
    try {
      (window.opener as Window).postMessage(payload, window.location.origin);
    } catch {
      // Fallback to BroadcastChannel below
    }
  }
  if (typeof BroadcastChannel !== "undefined") {
    try {
      const bc = new BroadcastChannel(POPUP_BROADCAST_CHANNEL_NAME);
      bc.postMessage(payload);
      bc.close();
    } catch {
      // Best-effort same-origin fallback
    }
  }
  try {
    window.close();
  } catch {
    // Browser may keep tab open if window was not script-owned
  }
  return true;
}

/**
 * Must be invoked synchronously inside the user's click event handler (before any `await`)
 * so browser popup blockers allow the authentication window.
 */
export function openStepUpPopupWindow(): Window | null {
  if (typeof window === "undefined") {
    return null;
  }
  const popup = window.open(
    "about:blank",
    STEPUP_POPUP_WINDOW_NAME,
    "popup=yes,width=520,height=680,resizable=yes,scrollbars=yes"
  );
  if (popup) {
    try {
      popup.focus();
    } catch {
      // Ignore focus errors on restricted browsers
    }
  }
  return popup;
}

/**
 * Runs OAuth 2.0 Authorization Code + PKCE step-up inside an already-opened popup window.
 * Keeps `codeVerifier` and `expectedStateNonce` exclusively in opener-tab module RAM and
 * performs the `/token` + `/api/v1/auth/session` exchange inside the opener tab.
 */
export async function completeEntraPkcePopupAuth(
  cfg: AuthBootstrapConfig,
  popup: Window,
  options?: {
    forceSelectAccount?: boolean;
    forceStepUpReauth?: boolean;
    includeDirectoryConsent?: boolean;
    timeoutMs?: number;
  }
): Promise<"COMPLETED" | "CANCELLED"> {
  if (!cfg.entra_tenant_id || !cfg.entra_client_id) {
    try {
      popup.close();
    } catch {
      // ignore
    }
    throw new Error("Microsoft Entra Tenant/Client ID is not configured on this gateway.");
  }
  setInMemoryEntraBootstrapConfig(cfg);

  const codeVerifier = generateRandomBase64Url(48);
  const stateNonce = generateRandomBase64Url(24);
  pendingPopupPkceState = { stateNonce, codeVerifier };
  const codeChallenge = await computeS256CodeChallenge(codeVerifier);
  const authorizeUrl = buildEntraAuthorizeUrl(cfg, codeChallenge, stateNonce, {
    forceStepUpReauth: options?.forceStepUpReauth ?? true,
    forceSelectAccount: options?.forceSelectAccount,
    includeDirectoryConsent: options?.includeDirectoryConsent,
  });

  const timeoutMs = options?.timeoutMs ?? 180_000;

  const callbackResult = await new Promise<PopupOidcCallbackMessage | null>((resolve) => {
    let settled = false;
    let pollTimer: number | null = null;
    let closeGraceTimer: number | null = null;
    let overallTimer: number | null = null;
    let channel: BroadcastChannel | null = null;

    const cleanup = (): void => {
      window.removeEventListener("message", onWindowMessage);
      if (channel) {
        try {
          channel.close();
        } catch {
          // ignore
        }
        channel = null;
      }
      if (pollTimer !== null) {
        window.clearInterval(pollTimer);
        pollTimer = null;
      }
      if (closeGraceTimer !== null) {
        window.clearTimeout(closeGraceTimer);
        closeGraceTimer = null;
      }
      if (overallTimer !== null) {
        window.clearTimeout(overallTimer);
        overallTimer = null;
      }
    };

    const acceptPayload = (raw: unknown): void => {
      if (settled || !raw || typeof raw !== "object") {
        return;
      }
      const candidate = raw as Partial<PopupOidcCallbackMessage>;
      if (candidate.type !== POPUP_CALLBACK_MESSAGE_TYPE) {
        return;
      }
      const pending = pendingPopupPkceState;
      if (!pending || candidate.state !== pending.stateNonce) {
        return;
      }
      // Single-use state consumption in opener RAM
      pendingPopupPkceState = null;
      settled = true;
      cleanup();
      resolve({
        type: POPUP_CALLBACK_MESSAGE_TYPE,
        code: typeof candidate.code === "string" ? candidate.code : null,
        state: typeof candidate.state === "string" ? candidate.state : null,
        error: typeof candidate.error === "string" ? candidate.error : null,
        errorDescription:
          typeof candidate.errorDescription === "string" ? candidate.errorDescription : null,
      });
    };

    const onWindowMessage = (event: MessageEvent): void => {
      if (event.origin !== window.location.origin) {
        return;
      }
      if (event.source !== popup) {
        return;
      }
      acceptPayload(event.data);
    };

    window.addEventListener("message", onWindowMessage);

    if (typeof BroadcastChannel !== "undefined") {
      try {
        channel = new BroadcastChannel(POPUP_BROADCAST_CHANNEL_NAME);
        channel.onmessage = (event: MessageEvent) => {
          acceptPayload(event.data);
        };
      } catch {
        channel = null;
      }
    }

    pollTimer = window.setInterval(() => {
      if (settled) {
        return;
      }
      if (popup.closed && closeGraceTimer === null) {
        closeGraceTimer = window.setTimeout(() => {
          if (!settled) {
            settled = true;
            pendingPopupPkceState = null;
            cleanup();
            resolve(null);
          }
        }, 1200);
      }
    }, 350);

    overallTimer = window.setTimeout(() => {
      if (!settled) {
        settled = true;
        pendingPopupPkceState = null;
        cleanup();
        resolve(null);
      }
    }, timeoutMs);

    try {
      popup.location.replace(authorizeUrl);
    } catch {
      // If popup handle became invalid before navigation
      settled = true;
      pendingPopupPkceState = null;
      cleanup();
      resolve(null);
    }
  });

  try {
    popup.close();
  } catch {
    // ignore
  }

  if (!callbackResult) {
    return "CANCELLED";
  }

  if (callbackResult.error) {
    throw new Error(
      `Microsoft Entra Sign-In Error (${callbackResult.error}): ${callbackResult.errorDescription ?? "Access denied"}`
    );
  }

  if (!callbackResult.code) {
    return "CANCELLED";
  }

  await exchangeEntraAuthCodeAndStartSession(cfg, callbackResult.code, codeVerifier);
  return "COMPLETED";
}

export async function acquireInMemoryDelegatedGraphToken(): Promise<string | null> {
  if (
    inMemoryGraphReadBasicToken &&
    Date.now() + GRAPH_TOKEN_EXPIRY_SKEW_MS < inMemoryGraphTokenExpiresAtMs
  ) {
    return inMemoryGraphReadBasicToken;
  }
  if (!inMemoryRefreshToken || !inMemoryEntraConfig) {
    return null;
  }

  const tokenBody = new URLSearchParams({
    client_id: inMemoryEntraConfig.clientId,
    grant_type: "refresh_token",
    refresh_token: inMemoryRefreshToken,
    scope: `${GRAPH_USER_READ_BASIC_SCOPE} offline_access`,
  });

  try {
    const resp = await fetch(
      `https://login.microsoftonline.com/${encodeURIComponent(inMemoryEntraConfig.tenantId)}/oauth2/v2.0/token`,
      {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: tokenBody.toString(),
      }
    );
    const payload = (await resp.json()) as {
      access_token?: string;
      refresh_token?: string;
      expires_in?: number;
    };
    if (!resp.ok || !payload.access_token) {
      return null;
    }
    inMemoryGraphReadBasicToken = payload.access_token;
    const ttlSeconds =
      typeof payload.expires_in === "number" && Number.isFinite(payload.expires_in)
        ? Math.max(120, payload.expires_in)
        : 3600;
    inMemoryGraphTokenExpiresAtMs = Date.now() + ttlSeconds * 1000;
    if (payload.refresh_token) {
      inMemoryRefreshToken = payload.refresh_token;
    }
    return inMemoryGraphReadBasicToken;
  } catch (graphRefreshErr: unknown) {
    console.warn("Silent in-memory delegated Graph User.ReadBasic.All acquisition failed", graphRefreshErr);
    return null;
  }
}
