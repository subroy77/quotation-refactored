/**
 * Calm Support Reference ID formatter & clipboard helper (`web/src/observability/supportId.ts`).
 *
 * Pure RAM-only helper (`bw03`): zero `api/` imports, zero network calls, zero Web Storage,
 * zero tenant brand literals (`hb07` / `hb08`).
 */

export function formatSupportReferenceId(w3cTraceId: string | null | undefined): string {
  const clean = (w3cTraceId ?? "").trim().toLowerCase().replace(/[^0-9a-f]/g, "");
  if (clean.length < 8) {
    return "REF-UNASSIGNED";
  }
  const shortHex = clean.slice(0, 12).toUpperCase();
  return `REF-${shortHex.slice(0, 4)}-${shortHex.slice(4, 8)}-${shortHex.slice(8, 12)}`;
}

export async function copySupportReferenceIdToClipboard(
  w3cTraceId: string | null | undefined
): Promise<boolean> {
  const refId = formatSupportReferenceId(w3cTraceId);
  if (refId === "REF-UNASSIGNED") {
    return false;
  }
  if (
    typeof globalThis.navigator !== "undefined" &&
    globalThis.navigator.clipboard &&
    typeof globalThis.navigator.clipboard.writeText === "function"
  ) {
    try {
      await globalThis.navigator.clipboard.writeText(refId);
      return true;
    } catch {
      return false;
    }
  }
  return false;
}
