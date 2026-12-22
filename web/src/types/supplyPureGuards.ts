/**
 * Pure Supply-side outer-boundary guards (`web/src/types/supplyPureGuards.ts`, `SW-5`, 0 `api/` imports).
 * Hosts exact zero-float / zero-`.trim()` micro-INR parsing, P-53 RS485-safe Wall-1 currency firewall,
 * and neutral tenant monogram derivation (`ARB-S5-07`, `SP-51`).
 */
export const JS_MAX_SAFE_MICRO_INR_BIGINT: bigint = 9_007_199_254_740_991n;
export const PG_BIGINT_MAX_MICRO_INR_BIGINT: bigint = 9_223_372_036_854_775_807n;
const CONTROL_OR_SEPARATOR_RE = /[\u0000-\u001f\u007f\u00a0\u2028\u2029]/;
const STRICT_INR_DECIMAL_RE = /^[0-9]+(?:\.[0-9]{1,6})?$/;

/**
 * Exact integer decimal-string parser converting an INR string into integer micro-INR
 * (1 INR = 1_000_000 micro-INR) with ZERO IEEE-754 floating-point math and ZERO `.trim()`.
 *
 * Rejects leading/trailing whitespace, control/separator chars (`\n`, `\r`, `\u00a0`, `\u2028`, `\u2029`),
 * scientific notation ("1e5"), negative/signed inputs, commas, underscores, > 6 fractional digits,
 * values < minMicroInr, and values > JS Number.MAX_SAFE_INTEGER or PG_BIGINT_MAX.
 */
export function parseInrStringToMicroInr(
  raw: string,
  options?: {
    readonly minMicroInr?: bigint;
    readonly maxMicroInr?: bigint;
    readonly asBigInt?: boolean;
  }
): bigint | number {
  if (typeof raw !== "string") {
    throw new Error("INR_INPUT_MUST_BE_STRING");
  }
  if (CONTROL_OR_SEPARATOR_RE.test(raw) || !STRICT_INR_DECIMAL_RE.test(raw)) {
    throw new Error("INR_DECIMAL_STRING_MALFORMED_OR_EXCESS_PRECISION");
  }
  const hardMax = options?.asBigInt ? PG_BIGINT_MAX_MICRO_INR_BIGINT : JS_MAX_SAFE_MICRO_INR_BIGINT;
  const minBound = options?.minMicroInr ?? 1_000_000_000n; // Rs. 1,000 minimum FinOps top-up
  const maxBound = options?.maxMicroInr ?? hardMax;
  if (minBound < 0n || maxBound > hardMax || minBound > maxBound) {
    throw new Error("INR_MICRO_BOUNDS_INVALID");
  }
  const [wholePart = "0", fracPart = ""] = raw.split(".");
  const microBigInt = BigInt(wholePart) * 1_000_000n + BigInt(fracPart.padEnd(6, "0"));
  if (microBigInt < minBound || microBigInt > maxBound) {
    throw new Error("INR_MICRO_AMOUNT_OUT_OF_SAFE_BOUNDS");
  }
  return options?.asBigInt ? microBigInt : Number(microBigInt);
}

/**
 * Supply Wall-1 commercial-currency firewall (`ARB-S5-07`): superset union of Q-SS-53:140 +
 * demandGlassbox.ts:208 commercial nouns, hardened so "RS 485"/"RS 232"/"RS 422" pass while
 * "Rs 485.00", "Rs 485/-", "Rs 485,000", "Rs. 485", "Rs 500", "INR", and "unit_price" fail closed.
 */
const SUPPLY_WALL1_CURRENCY_RE =
  /(?:\bunit_price\b|\btotal_price\b|\bextended_amount\b|\bcurrency\b|\b(?:INR|USD|EUR|GBP|AED)\b|\bRs\.\s*[0-9]|\bRs\s+(?!(?:485|232|422)(?!(?:\.\d|,\d{3}|\/-))\b)[0-9]|₹|€|£|\$\s*[0-9])/i;

import type { CompiledFamilyExplorerDetailDto } from "./api";

export function findSupplyWall1CurrencyViolation(input: string): string | null {
  const match = SUPPLY_WALL1_CURRENCY_RE.exec(input);
  return match ? match[0] : null;
}

/**
 * Pure capability gate for Stage 2 CAD & Pad Simulator sub-tab (`FR-09C-02`).
 * Reads PG-derived `cad_geometry_capabilities` instead of hardcoding family codes (`"RFG"`).
 */
export function familySupportsCadSimulator(
  detail: CompiledFamilyExplorerDetailDto | null
): boolean {
  const caps = detail?.cad_geometry_capabilities;
  if (!caps) {
    return false;
  }
  return Boolean(
    caps.has_affine_span ||
      caps.has_pad_tiler ||
      caps.has_chamber_split ||
      caps.has_coupled_stackup
  );
}

export function deriveTenantMonogram(displayName: string): string {
  const words = displayName.trim().split(/\s+/).filter((w) => /[A-Za-z0-9]/.test(w));
  if (words.length >= 2) {
    return `${words[0]![0]!}${words[1]![0]!}`.toUpperCase();
  }
  if (words.length === 1 && words[0]!.length >= 2) {
    return words[0]!.slice(0, 2).toUpperCase();
  }
  return "QW";
}
