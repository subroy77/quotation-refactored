/**
 * Screen-Agnostic `300 DPI` Apple Preview Virtualized `<canvas>` & `0..10000` Basis-Point Studio (`BpsCanvasViewport.tsx`).
 *
 * Governing Specs:
 * - `Q-S1P-06` / `Q-S1P-08` / `Q-S1P-15` (`0` `1.5 MB` `pdf.js`, `devicePixelRatio` HiDPI `<canvas>`, `createImageBitmap`)
 * - `Part 2B` Apple Preview Virtualization: single `48 px` frosted toolbar, continuous vertical paper stage,
 *   `IntersectionObserver`-driven bounded `3`-page GPU `ImageBitmap` LRU pool (`~105 MB` VRAM ceiling),
 *   lazy `< 1 ms` per-page anchor hydration (`fetchArtifactSinglePageAnchors`), virtualized Page Rail,
 *   draggable Inspector split divider (`280–620 px`), smart-collapsed Pixel Crop & collapsed Technical Provenance.
 * - `FG-15`: `0` raw HTML sinks, `0` client browser persistence, `100%` `CSP 'self'`.
 */

import { useEffect, useRef, useState } from "preact/hooks";
import {
  fetchArtifactSinglePageAnchors,
  fetchCachedPagePngWithEtag,
} from "../api/client";
import { reportUiDiagnosticError } from "../state/coldWakeStore";
import type {
  ArtifactOpticalManifestDto,
  CachedPagePngResult,
  NormalizedBBoxBpsDto,
  PageExtractionCacheSummaryDto,
  PdfAnchorKindCode,
  PdfSpatialAnchorDto,
  PersonaLensSelection,
  SinglePageOpticalAnchorsDto,
  SpotlightTargetDto,
  TableSpannedCellSidecarDto,
} from "../types/api";
import type {
  BpsCanvasSurfaceKind,
  Signal5CanvasOverlayDto,
} from "../types/demandGlassbox";
export type { BpsCanvasSurfaceKind, Signal5CanvasOverlayDto };
import {
  AlertIcon,
  ChevronRightIcon,
  CloseIcon,
  HelpIcon,
  InspectorIcon,
  LayersIcon,
  MaximizeIcon,
  MoreIcon,
  RefreshIcon,
  RotateIcon,
  SidebarIcon,
  ZoomInIcon,
  ZoomOutIcon,
} from "./AppleIcons";
import { GlossaryModal, GlossarySup } from "./GlossaryTerm";

const BPS_MIN = 0;
const BPS_MAX = 10000;
const HALF_BPS = 5000;
const MAX_ACTIVE_BITMAPS = 3;
const PAGE_RAIL_ROW_H = 40;
const PAGE_RAIL_OVERSCAN = 8;

export function clampBps(val: number): number {
  const n = Math.trunc(val);
  if (n < BPS_MIN) {
    return BPS_MIN;
  }
  if (n > BPS_MAX) {
    return BPS_MAX;
  }
  return n;
}

export function padBpsBox(box: NormalizedBBoxBpsDto, marginBps: number = 150): NormalizedBBoxBpsDto {
  const m = Math.max(0, Math.trunc(marginBps));
  return {
    x0_bps: clampBps(box.x0_bps - m),
    y0_bps: clampBps(box.y0_bps - m),
    x1_bps: clampBps(box.x1_bps + m),
    y1_bps: clampBps(box.y1_bps + m),
    poly8_bps: null,
  };
}

function rotatePointClockwiseBps(x: number, y: number, deg: number): [number, number] {
  const norm = ((deg % 360) + 360) % 360;
  if (norm === 90) {
    return [BPS_MAX - y, x];
  }
  if (norm === 180) {
    return [BPS_MAX - x, BPS_MAX - y];
  }
  if (norm === 270) {
    return [y, BPS_MAX - x];
  }
  return [x, y];
}

export function rotateBpsBoxClockwise(
  box: NormalizedBBoxBpsDto,
  angleDeg: number
): NormalizedBBoxBpsDto {
  const norm = ((angleDeg % 360) + 360) % 360;
  if (norm === 0) {
    return box;
  }
  const c0 = rotatePointClockwiseBps(box.x0_bps, box.y0_bps, norm);
  const c1 = rotatePointClockwiseBps(box.x1_bps, box.y0_bps, norm);
  const c2 = rotatePointClockwiseBps(box.x1_bps, box.y1_bps, norm);
  const c3 = rotatePointClockwiseBps(box.x0_bps, box.y1_bps, norm);
  const xs = [c0[0], c1[0], c2[0], c3[0]];
  const ys = [c0[1], c1[1], c2[1], c3[1]];

  let rotPoly: [number, number, number, number, number, number, number, number] | null = null;
  if (box.poly8_bps) {
    const p = box.poly8_bps;
    const p0 = rotatePointClockwiseBps(p[0], p[1], norm);
    const p1 = rotatePointClockwiseBps(p[2], p[3], norm);
    const p2 = rotatePointClockwiseBps(p[4], p[5], norm);
    const p3 = rotatePointClockwiseBps(p[6], p[7], norm);
    rotPoly = [p0[0], p0[1], p1[0], p1[1], p2[0], p2[1], p3[0], p3[1]];
  }

  return {
    x0_bps: Math.min(...xs),
    y0_bps: Math.min(...ys),
    x1_bps: Math.max(...xs),
    y1_bps: Math.max(...ys),
    poly8_bps: rotPoly,
  };
}

export function projectBpsBoxToCanvasPixels(
  box: NormalizedBBoxBpsDto,
  widthPx: number,
  heightPx: number,
  viewRotationDeg: number = 0
): {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  polyPx: [number, number, number, number, number, number, number, number] | null;
} {
  const rot = rotateBpsBoxClockwise(box, viewRotationDeg);
  const w = Math.max(1, Math.trunc(widthPx));
  const h = Math.max(1, Math.trunc(heightPx));
  const x0 = Math.trunc((rot.x0_bps * w + HALF_BPS) / BPS_MAX);
  const y0 = Math.trunc((rot.y0_bps * h + HALF_BPS) / BPS_MAX);
  const x1 = Math.trunc((rot.x1_bps * w + HALF_BPS) / BPS_MAX);
  const y1 = Math.trunc((rot.y1_bps * h + HALF_BPS) / BPS_MAX);

  let polyPx: [number, number, number, number, number, number, number, number] | null = null;
  if (rot.poly8_bps) {
    const p = rot.poly8_bps;
    polyPx = [
      Math.trunc((p[0] * w + HALF_BPS) / BPS_MAX),
      Math.trunc((p[1] * h + HALF_BPS) / BPS_MAX),
      Math.trunc((p[2] * w + HALF_BPS) / BPS_MAX),
      Math.trunc((p[3] * h + HALF_BPS) / BPS_MAX),
      Math.trunc((p[4] * w + HALF_BPS) / BPS_MAX),
      Math.trunc((p[5] * h + HALF_BPS) / BPS_MAX),
      Math.trunc((p[6] * w + HALF_BPS) / BPS_MAX),
      Math.trunc((p[7] * h + HALF_BPS) / BPS_MAX),
    ];
  }
  return { x0, y0, x1, y1, polyPx };
}

export function projectCanvasPointerToUprightBps(params: {
  offsetXPx: number;
  offsetYPx: number;
  renderedWidthPx: number;
  renderedHeightPx: number;
  viewRotationDeg: number;
  viewWindowBps?: NormalizedBBoxBpsDto;
}): { xBps: number; yBps: number } {
  const rw = Math.max(1, Math.trunc(params.renderedWidthPx));
  const rh = Math.max(1, Math.trunc(params.renderedHeightPx));
  const win = params.viewWindowBps ?? {
    x0_bps: BPS_MIN,
    y0_bps: BPS_MIN,
    x1_bps: BPS_MAX,
    y1_bps: BPS_MAX,
    poly8_bps: null,
  };
  const spanW = Math.max(1, win.x1_bps - win.x0_bps);
  const spanH = Math.max(1, win.y1_bps - win.y0_bps);
  const localVx = clampBps(Math.trunc((Math.trunc(params.offsetXPx) * spanW + Math.trunc(rw / 2)) / rw));
  const localVy = clampBps(Math.trunc((Math.trunc(params.offsetYPx) * spanH + Math.trunc(rh / 2)) / rh));
  const vx = clampBps(win.x0_bps + localVx);
  const vy = clampBps(win.y0_bps + localVy);
  const invDeg = (((-params.viewRotationDeg) % 360) + 360) % 360;
  const [ux, uy] = rotatePointClockwiseBps(vx, vy, invDeg);
  return { xBps: ux, yBps: uy };
}

type AnchorFilterCode =
  | "ALL"
  | "PDF_ORDERING_BOX"
  | "PDF_SPEC_TABLE"
  | "PDF_FIGURE_CALLOUT"
  | "PDF_PROSE_BLOCK"
  | "AMBER_CHECKS";

type ZoomModeCode = "FIT_CONTENT" | "FIT_WIDTH" | "FIT_PAGE" | "CUSTOM";

function anchorStrokePalette(kind: PdfAnchorKindCode, isAmber: boolean): {
  stroke: string;
  fill: string;
  badgeBg: string;
  shortLabel: string;
  humanLabel: string;
} {
  if (isAmber) {
    return {
      stroke: "#d97706",
      fill: "rgba(245, 158, 11, 0.14)",
      badgeBg: "#b45309",
      shortLabel: "AMBER CHECK",
      humanLabel: "Needs Review",
    };
  }
  switch (kind) {
    case "PDF_ORDERING_BOX":
      return {
        stroke: "#059669",
        fill: "rgba(16, 185, 129, 0.10)",
        badgeBg: "#047857",
        shortLabel: "ORDERING BOX",
        humanLabel: "Ordering Box",
      };
    case "PDF_SPEC_TABLE":
      return {
        stroke: "#0071E3",
        fill: "rgba(0, 113, 227, 0.08)",
        badgeBg: "#005BBF",
        shortLabel: "SPEC TABLE",
        humanLabel: "Specification Table",
      };
    case "PDF_FIGURE_CALLOUT":
      return {
        stroke: "#7c3aed",
        fill: "rgba(124, 58, 237, 0.10)",
        badgeBg: "#6d28d9",
        shortLabel: "FIGURE / CALLOUT",
        humanLabel: "Figure / Schematic",
      };
    default:
      return {
        stroke: "#6E6E73",
        fill: "rgba(110, 110, 115, 0.06)",
        badgeBg: "#48484A",
        shortLabel: "PROSE",
        humanLabel: "Prose",
      };
  }
}

function formatStructuralDescriptor(a: PdfSpatialAnchorDto): string {
  const bw = a.bbox_bps.x1_bps - a.bbox_bps.x0_bps;
  const bh = a.bbox_bps.y1_bps - a.bbox_bps.y0_bps;
  if (a.anchor_kind === "PDF_ORDERING_BOX" || a.anchor_kind === "PDF_SPEC_TABLE") {
    const spanFlag = a.has_merged_spans ? " · merged" : "";
    return a.row_count > 0 && a.col_count > 0
      ? `${a.row_count}×${a.col_count} table${spanFlag}`
      : `Grid (${bw}×${bh} bps)`;
  }
  if (a.anchor_kind === "PDF_FIGURE_CALLOUT") {
    if (a.is_visual_figure || (bw >= 420 && bh >= 320)) {
      return `Schematic (${bw}×${bh} bps)`;
    }
    const deg = Math.round(a.span_angle_cdeg / 100);
    return deg !== 0 ? `Callout (${deg}°)` : "Callout";
  }
  if (a.is_engineering_footnote) {
    return "Footnote";
  }
  if (a.is_shared_legend) {
    return "Shared Legend";
  }
  if ((a.heading_level ?? 0) === 1) {
    return "Section Heading";
  }
  if ((a.heading_level ?? 0) >= 2) {
    return "Sub-Heading";
  }
  return "Text Block";
}

function isAnchorAmberFlagged(a: PdfSpatialAnchorDto): boolean {
  return (
    a.optical_conf_bps < 9000 ||
    a.dual_witness_conflicts.length > 0 ||
    (a.amber_halo_spans !== undefined && a.amber_halo_spans.length > 0)
  );
}

function formatSignalShortBadge(signals: readonly string[]): string {
  if (signals.length === 0) {
    return "Clean Glyphs + 300-DPI";
  }
  if (signals.some((s) => s.includes("ZERO_OR_SPARSE"))) {
    return "Optical Override · 0-Glyph Curves";
  }
  if (signals.some((s) => s.includes("CMAP_SHIFT"))) {
    return "Optical Override · CMap Shift";
  }
  if (signals.some((s) => s.includes("PUA_CONTROL"))) {
    return "Optical Override · PUA / C0";
  }
  if (signals.some((s) => s.includes("HYBRID_LINE"))) {
    return "Optical Override · Hybrid Font";
  }
  if (signals.some((s) => s.includes("GHOST_TR3"))) {
    return "Optical Override · 3-Tr Ghost";
  }
  return "Optical Override · 300-DPI";
}

function snapAngleCdegToQuadrant(contentAngleCdeg: number): number {
  const deg = Math.round(contentAngleCdeg / 100);
  const snapped = Math.round(deg / 90) * 90;
  return ((-snapped % 360) + 360) % 360;
}

function computePageContentBoundsBps(
  anchors: readonly PdfSpatialAnchorDto[]
): NormalizedBBoxBpsDto {
  if (anchors.length === 0) {
    return { x0_bps: 0, y0_bps: 0, x1_bps: 10000, y1_bps: 10000, poly8_bps: null };
  }
  let minX = 10000;
  let minY = 10000;
  let maxX = 0;
  let maxY = 0;
  for (const a of anchors) {
    if (a.bbox_bps.x0_bps < minX) minX = a.bbox_bps.x0_bps;
    if (a.bbox_bps.y0_bps < minY) minY = a.bbox_bps.y0_bps;
    if (a.bbox_bps.x1_bps > maxX) maxX = a.bbox_bps.x1_bps;
    if (a.bbox_bps.y1_bps > maxY) maxY = a.bbox_bps.y1_bps;
  }
  const pad = 210;
  const x0 = clampBps(minX - pad);
  const y0 = clampBps(minY - pad);
  const x1 = clampBps(maxX + pad);
  const y1 = clampBps(maxY + pad);
  if (x1 - x0 < 2400 || y1 - y0 < 1800) {
    return { x0_bps: 0, y0_bps: 0, x1_bps: 10000, y1_bps: 10000, poly8_bps: null };
  }
  return { x0_bps: x0, y0_bps: y0, x1_bps: x1, y1_bps: y1, poly8_bps: null };
}

export interface DecodedPageDrawable {
  unitSha256: string;
  image: ImageBitmap | HTMLImageElement;
  width: number;
  height: number;
  closed: boolean;
  close: () => void;
}

export interface SharedPageBitmapLruPool<TDrawable> {
  readonly maxActiveBitmaps: number;
  peek(key: string): TDrawable | null;
  touchAndGet(key: string): TDrawable | null;
  putWithEviction(key: string, drawable: TDrawable, onEvict: (evicted: TDrawable) => void): void;
  evictAllOwnedBy(ownerPrefix: string, onEvict: (evicted: TDrawable) => void): void;
  subscribe(listener: () => void): () => void;
}

export function createSharedPageBitmapLruPool<TDrawable = DecodedPageDrawable>(
  maxActiveBitmaps: number = MAX_ACTIVE_BITMAPS
): SharedPageBitmapLruPool<TDrawable> {
  const cap = Math.max(1, Math.trunc(maxActiveBitmaps));
  const entries = new Map<string, TDrawable>();
  const listeners = new Set<() => void>();

  const notify = (): void => {
    for (const fn of Array.from(listeners)) {
      fn();
    }
  };

  return {
    maxActiveBitmaps: cap,
    peek(key: string): TDrawable | null {
      return entries.get(key) ?? null;
    },
    touchAndGet(key: string): TDrawable | null {
      const existing = entries.get(key);
      if (existing === undefined) {
        return null;
      }
      entries.delete(key);
      entries.set(key, existing);
      return existing;
    },
    putWithEviction(
      key: string,
      drawable: TDrawable,
      onEvict: (evicted: TDrawable) => void
    ): void {
      const prev = entries.get(key);
      if (prev !== undefined && prev !== drawable) {
        onEvict(prev);
      }
      entries.delete(key);
      entries.set(key, drawable);
      while (entries.size > cap) {
        const oldestKey = entries.keys().next().value;
        if (oldestKey === undefined || oldestKey === key) {
          break;
        }
        const evicted = entries.get(oldestKey);
        entries.delete(oldestKey);
        if (evicted !== undefined) {
          onEvict(evicted);
        }
      }
      notify();
    },
    evictAllOwnedBy(ownerPrefix: string, onEvict: (evicted: TDrawable) => void): void {
      let removedAny = false;
      for (const [k, val] of Array.from(entries.entries())) {
        if (!ownerPrefix || k.startsWith(ownerPrefix)) {
          entries.delete(k);
          onEvict(val);
          removedAny = true;
        }
      }
      if (removedAny) {
        notify();
      }
    },
    subscribe(listener: () => void): () => void {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}

function scheduleDeferredDrawableClose(drawable: DecodedPageDrawable | null | undefined): void {
  if (!drawable || drawable.closed) {
    return;
  }
  window.setTimeout(() => {
    drawable.close();
  }, 250);
}

async function decodePngBlobToDrawable(blob: Blob, unitSha256: string): Promise<DecodedPageDrawable> {
  if (typeof createImageBitmap === "function") {
    try {
      const bmp = await createImageBitmap(blob);
      const drawableObj: DecodedPageDrawable = {
        unitSha256,
        image: bmp,
        width: bmp.width,
        height: bmp.height,
        closed: false,
        close: () => {
          if (drawableObj.closed) {
            return;
          }
          drawableObj.closed = true;
          try {
            bmp.close();
          } catch {
            // Ignore already-closed ImageBitmap
          }
        },
      };
      return drawableObj;
    } catch {
      // Fall back to HTMLImageElement decode if GPU bitmap decoder rejects color profile
    }
  }

  const objUrl = URL.createObjectURL(blob);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.decoding = "async";
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error("Browser failed to decode 300-DPI PNG image."));
      el.src = objUrl;
    });
    const imgDrawable: DecodedPageDrawable = {
      unitSha256,
      image: img,
      width: Math.max(1, img.naturalWidth || img.width),
      height: Math.max(1, img.naturalHeight || img.height),
      closed: false,
      close: () => {
        if (imgDrawable.closed) {
          return;
        }
        imgDrawable.closed = true;
        URL.revokeObjectURL(objUrl);
      },
    };
    return imgDrawable;
  } catch (err) {
    URL.revokeObjectURL(objUrl);
    throw err;
  }
}

function paintUprightCropOntoCanvas(params: {
  canvas: HTMLCanvasElement;
  drawable: DecodedPageDrawable;
  anchor: PdfSpatialAnchorDto;
  availWidthCss: number;
  maxHeightCss: number;
  maxScale: number;
}): void {
  const { canvas, drawable, anchor, availWidthCss, maxHeightCss, maxScale } = params;
  const isVisualPanel =
    anchor.is_visual_figure ||
    (anchor.anchor_kind === "PDF_FIGURE_CALLOUT" &&
      anchor.bbox_bps.x1_bps - anchor.bbox_bps.x0_bps >= 420 &&
      anchor.bbox_bps.y1_bps - anchor.bbox_bps.y0_bps >= 320);
  const padded = padBpsBox(anchor.bbox_bps, isVisualPanel ? 60 : 140);
  const sx0 = Math.trunc((padded.x0_bps * drawable.width + HALF_BPS) / BPS_MAX);
  const sy0 = Math.trunc((padded.y0_bps * drawable.height + HALF_BPS) / BPS_MAX);
  const sx1 = Math.trunc((padded.x1_bps * drawable.width + HALF_BPS) / BPS_MAX);
  const sy1 = Math.trunc((padded.y1_bps * drawable.height + HALF_BPS) / BPS_MAX);
  const sw = Math.max(12, sx1 - sx0);
  const sh = Math.max(12, sy1 - sy0);

  const absDeg = Math.abs(anchor.span_angle_cdeg) / 100;
  const rotateUprightDeg =
    absDeg >= 75 && absDeg <= 105 ? (anchor.span_angle_cdeg < 0 ? 90 : 270) : 0;
  const sidewaysCrop = rotateUprightDeg === 90 || rotateUprightDeg === 270;

  const natW = sidewaysCrop ? sh : sw;
  const natH = sidewaysCrop ? sw : sh;

  const targetWidthScale = availWidthCss / Math.max(1, natW);
  const targetHeightScale = maxHeightCss / Math.max(1, natH);
  const scale = Math.min(targetWidthScale, targetHeightScale, maxScale);
  const dw = Math.max(64, Math.round(natW * scale));
  const dh = Math.max(36, Math.round(natH * scale));

  const dpr = Math.min(2.5, Math.max(1, window.devicePixelRatio || 1));
  canvas.width = Math.round(dw * dpr);
  canvas.height = Math.round(dh * dpr);
  canvas.style.width = `${dw}px`;
  canvas.style.height = `${dh}px`;

  const lctx = canvas.getContext("2d");
  if (!lctx || drawable.closed) {
    return;
  }
  lctx.save();
  lctx.fillStyle = "#ffffff";
  lctx.fillRect(0, 0, canvas.width, canvas.height);
  lctx.imageSmoothingEnabled = true;
  lctx.imageSmoothingQuality = "high";
  lctx.translate(canvas.width / 2, canvas.height / 2);
  if (rotateUprightDeg !== 0) {
    lctx.rotate((rotateUprightDeg * Math.PI) / 180);
  }
  try {
    if (sidewaysCrop) {
      lctx.drawImage(
        drawable.image,
        sx0,
        sy0,
        sw,
        sh,
        -canvas.height / 2,
        -canvas.width / 2,
        canvas.height,
        canvas.width
      );
    } else {
      lctx.drawImage(
        drawable.image,
        sx0,
        sy0,
        sw,
        sh,
        -canvas.width / 2,
        -canvas.height / 2,
        canvas.width,
        canvas.height
      );
    }
  } catch {
    drawable.closed = true;
  }
  lctx.restore();
}

function StructuredTablePreview(props: {
  cells: readonly TableSpannedCellSidecarDto[];
  rowCount: number;
  colCount: number;
  expanded?: boolean;
}) {
  const { cells, rowCount, colCount, expanded } = props;
  const roots = cells.filter((c) => c.spanned_from === null);
  const byCoord = new Map<string, TableSpannedCellSidecarDto>();
  for (const r of roots) {
    byCoord.set(`${r.row_idx}:${r.col_idx}`, r);
  }
  const covered = new Set<string>();
  for (const r of roots) {
    const rs = Math.max(1, r.row_span ?? 1);
    const cs = Math.max(1, r.col_span ?? 1);
    for (let dr = 0; dr < rs; dr += 1) {
      for (let dc = 0; dc < cs; dc += 1) {
        if (dr > 0 || dc > 0) {
          covered.add(`${r.row_idx + dr}:${r.col_idx + dc}`);
        }
      }
    }
  }

  const maxRowsToRender = expanded ? 200 : 80;
  const rows: number[] = [];
  for (let ri = 0; ri < Math.min(rowCount, maxRowsToRender); ri += 1) {
    rows.push(ri);
  }

  return (
    <div
      style={{
        overflowX: "auto",
        maxHeight: expanded ? "74vh" : "380px",
        overflowY: "auto",
        border: "1px solid rgba(0, 0, 0, 0.08)",
        borderRadius: "10px",
        background: "#FFFFFF",
      }}
    >
      <table
        style={{
          width: "100%",
          borderCollapse: "collapse",
          fontSize: expanded ? "13px" : "12px",
          lineHeight: 1.45,
          background: "#FFFFFF",
        }}
      >
        <tbody>
          {rows.map((ri) => (
            <tr key={ri}>
              {Array.from({ length: Math.min(colCount, 24) }, (_, ci) => {
                const key = `${ri}:${ci}`;
                if (covered.has(key)) {
                  return null;
                }
                const cell = byCoord.get(key);
                const rs = Math.max(1, cell?.row_span ?? 1);
                const cs = Math.max(1, cell?.col_span ?? 1);
                const text = cell?.content ?? "";
                const isHeaderCell = cell?.is_header === true;
                const CellTag = isHeaderCell ? "th" : "td";
                return (
                  <CellTag
                    key={key}
                    rowSpan={rs > 1 ? rs : undefined}
                    colSpan={cs > 1 ? cs : undefined}
                    style={{
                      border: "1px solid rgba(0, 0, 0, 0.08)",
                      padding: expanded ? "8px 10px" : "5px 8px",
                      textAlign: "left",
                      verticalAlign: "top",
                      color: "#1D1D1F",
                      fontWeight: isHeaderCell || rs > 1 || cs > 1 ? 600 : 400,
                      background: isHeaderCell
                        ? "#F5F5F7"
                        : rs > 1 || cs > 1
                          ? "rgba(0, 113, 227, 0.05)"
                          : "#FFFFFF",
                    }}
                  >
                    {text}
                  </CellTag>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

interface PageGeometry {
  cssWidthPx: number;
  cssHeightPx: number;
  displayScale: number;
  totalRotationDeg: number;
  isSideways: boolean;
  viewWindowBps: NormalizedBBoxBpsDto;
  viewSpanWBps: number;
  viewSpanHBps: number;
}

function computePageGeometry(params: {
  page: PageExtractionCacheSummaryDto;
  drawable: DecodedPageDrawable | null;
  anchors: readonly PdfSpatialAnchorDto[];
  zoomMode: ZoomModeCode;
  customScale: number;
  userRotationDeg: number;
  availStageW: number;
  availStageH: number;
}): PageGeometry {
  const { page, drawable, anchors, zoomMode, customScale, userRotationDeg, availStageW, availStageH } = params;
  const autoRot = snapAngleCdegToQuadrant(page.content_angle_cdeg);
  const totalRotationDeg = (autoRot + userRotationDeg) % 360;
  const isSideways = totalRotationDeg === 90 || totalRotationDeg === 270;
  const rawImgW = drawable ? drawable.width : page.width_px || 2480;
  const rawImgH = drawable ? drawable.height : page.height_px || 3508;
  const rotBaseW = isSideways ? rawImgH : rawImgW;
  const rotBaseH = isSideways ? rawImgW : rawImgH;

  const uprightBounds = computePageContentBoundsBps(anchors);
  const viewWindowBps: NormalizedBBoxBpsDto =
    zoomMode === "FIT_CONTENT"
      ? rotateBpsBoxClockwise(uprightBounds, totalRotationDeg)
      : { x0_bps: 0, y0_bps: 0, x1_bps: 10000, y1_bps: 10000, poly8_bps: null };

  const viewSpanWBps = Math.max(1000, viewWindowBps.x1_bps - viewWindowBps.x0_bps);
  const viewSpanHBps = Math.max(1000, viewWindowBps.y1_bps - viewWindowBps.y0_bps);
  const activeRegionBaseW = (rotBaseW * viewSpanWBps) / BPS_MAX;
  const activeRegionBaseH = (rotBaseH * viewSpanHBps) / BPS_MAX;

  let displayScale = customScale;
  if (zoomMode === "FIT_CONTENT") {
    displayScale = Math.min(1.6, availStageW / Math.max(1, activeRegionBaseW));
  } else if (zoomMode === "FIT_WIDTH") {
    displayScale = availStageW / Math.max(1, rotBaseW);
  } else if (zoomMode === "FIT_PAGE") {
    displayScale = Math.min(availStageW / Math.max(1, rotBaseW), availStageH / Math.max(1, rotBaseH));
  }

  return {
    cssWidthPx: Math.max(160, Math.floor(activeRegionBaseW * displayScale)),
    cssHeightPx: Math.max(160, Math.floor(activeRegionBaseH * displayScale)),
    displayScale,
    totalRotationDeg,
    isSideways,
    viewWindowBps,
    viewSpanWBps,
    viewSpanHBps,
  };
}

interface PageCanvasCardProps {
  page: PageExtractionCacheSummaryDto;
  isActivePage: boolean;
  isMountedCanvas: boolean;
  drawable: DecodedPageDrawable | null;
  pageError: string | null;
  anchors: readonly PdfSpatialAnchorDto[];
  filteredAnchors: readonly PdfSpatialAnchorDto[];
  selectedAnchorId: string | null;
  hoveredAnchorId: string | null;
  showOverlays: boolean;
  signal5Overlays?: readonly Signal5CanvasOverlayDto[];
  spotlightTarget: SpotlightTargetDto | null;
  geometry: PageGeometry;
  onRetryPage: (sha: string) => void;
  onHoverAnchor: (anchorId: string | null, cursor: { xBps: number; yBps: number } | null) => void;
  onPickAnchor: (
    page: PageExtractionCacheSummaryDto,
    anchor: PdfSpatialAnchorDto | null,
    clickedBps: { xBps: number; yBps: number }
  ) => void;
  registerCardEl: (unitIndex: number, el: HTMLDivElement | null) => void;
}

function PageCanvasCard(props: PageCanvasCardProps) {
  const {
    page,
    isActivePage,
    isMountedCanvas,
    drawable,
    pageError,
    filteredAnchors,
    selectedAnchorId,
    hoveredAnchorId,
    showOverlays,
    signal5Overlays,
    spotlightTarget,
    geometry,
    onRetryPage,
    onHoverAnchor,
    onPickAnchor,
    registerCardEl,
  } = props;

  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    if (!isMountedCanvas) {
      return;
    }
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const dpr = Math.min(2.5, Math.max(1, window.devicePixelRatio || 1));
    const physW = Math.max(1, Math.round(geometry.cssWidthPx * dpr));
    const physH = Math.max(1, Math.round(geometry.cssHeightPx * dpr));
    if (canvas.width !== physW || canvas.height !== physH) {
      canvas.width = physW;
      canvas.height = physH;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return;
    }

    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);

    if (!drawable || drawable.closed) {
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, physW, physH);
      ctx.fillStyle = "#86868B";
      ctx.font = `500 ${Math.round(13 * dpr)}px -apple-system, BlinkMacSystemFont, Inter, sans-serif`;
      ctx.textAlign = "center";
      ctx.fillText(`Page ${page.unit_index} · Loading 300 DPI…`, physW / 2, physH / 2);
      ctx.restore();
      return;
    }

    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, physW, physH);

    const fullPhysW = Math.max(1, Math.round((physW * BPS_MAX) / geometry.viewSpanWBps));
    const fullPhysH = Math.max(1, Math.round((physH * BPS_MAX) / geometry.viewSpanHBps));
    const cropOffsetXPx = Math.round((geometry.viewWindowBps.x0_bps * fullPhysW) / BPS_MAX);
    const cropOffsetYPx = Math.round((geometry.viewWindowBps.y0_bps * fullPhysH) / BPS_MAX);

    ctx.translate(-cropOffsetXPx, -cropOffsetYPx);

    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.translate(fullPhysW / 2, fullPhysH / 2);
    ctx.rotate((geometry.totalRotationDeg * Math.PI) / 180);
    try {
      if (geometry.isSideways) {
        ctx.drawImage(drawable.image, -fullPhysH / 2, -fullPhysW / 2, fullPhysH, fullPhysW);
      } else {
        ctx.drawImage(drawable.image, -fullPhysW / 2, -fullPhysH / 2, fullPhysW, fullPhysH);
      }
    } catch {
      drawable.closed = true;
      ctx.restore();
      ctx.restore();
      onRetryPage(page.unit_sha256);
      return;
    }
    ctx.restore();

    if (showOverlays) {
      for (const anchor of filteredAnchors) {
        const isSelected = isActivePage && selectedAnchorId === anchor.anchor_id;
        const isHovered = isActivePage && hoveredAnchorId === anchor.anchor_id;
        const isAmber = isAnchorAmberFlagged(anchor);
        const pal = anchorStrokePalette(anchor.anchor_kind, isAmber);
        const proj = projectBpsBoxToCanvasPixels(
          anchor.bbox_bps,
          fullPhysW,
          fullPhysH,
          geometry.totalRotationDeg
        );

        ctx.save();
        ctx.strokeStyle = isSelected ? "#1D1D1F" : isHovered ? "#0071E3" : pal.stroke;
        ctx.fillStyle = isSelected
          ? "rgba(0, 113, 227, 0.14)"
          : isHovered
            ? "rgba(0, 113, 227, 0.10)"
            : pal.fill;
        ctx.lineWidth = (isSelected ? 2.4 : isHovered ? 2.0 : 1.35) * dpr;
        if (isAmber && !isSelected && !isHovered) {
          ctx.setLineDash([5 * dpr, 3 * dpr]);
        }

        if (proj.polyPx && proj.polyPx.length === 8) {
          const p = proj.polyPx;
          ctx.beginPath();
          ctx.moveTo(p[0], p[1]);
          ctx.lineTo(p[2], p[3]);
          ctx.lineTo(p[4], p[5]);
          ctx.lineTo(p[6], p[7]);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
        } else {
          const bw = Math.max(2, proj.x1 - proj.x0);
          const bh = Math.max(2, proj.y1 - proj.y0);
          ctx.fillRect(proj.x0, proj.y0, bw, bh);
          ctx.strokeRect(proj.x0, proj.y0, bw, bh);
        }

        ctx.setLineDash([]);
        if (isSelected || isHovered) {
          const tagText = `${pal.humanLabel} · ${(anchor.optical_conf_bps / 100).toFixed(1)}%`;
          ctx.font = `600 ${Math.round(11 * dpr)}px -apple-system, BlinkMacSystemFont, Inter, sans-serif`;
          const tw = ctx.measureText(tagText).width + 12 * dpr;
          const th = 18 * dpr;
          const minVisX = cropOffsetXPx + 2 * dpr;
          const maxVisX = cropOffsetXPx + physW - tw - 2 * dpr;
          const minVisY = cropOffsetYPx + 2 * dpr;
          const bx = Math.max(minVisX, Math.min(maxVisX, proj.x0));
          const by = proj.y0 - th - 3 * dpr >= minVisY ? proj.y0 - th - 3 * dpr : proj.y0 + 3 * dpr;
          ctx.fillStyle = isSelected ? "#1D1D1F" : pal.badgeBg;
          ctx.fillRect(bx, by, tw, th);
          ctx.fillStyle = "#FFFFFF";
          ctx.fillText(tagText, bx + 6 * dpr, by + 13 * dpr);
        }

        if (anchor.amber_halo_spans && anchor.amber_halo_spans.length > 0) {
          for (const halo of anchor.amber_halo_spans) {
            const hp = projectBpsBoxToCanvasPixels(
              padBpsBox(halo.bbox_bps, 35),
              fullPhysW,
              fullPhysH,
              geometry.totalRotationDeg
            );
            const hw = Math.max(6 * dpr, hp.x1 - hp.x0);
            const hh = Math.max(6 * dpr, hp.y1 - hp.y0);
            ctx.fillStyle = "rgba(245, 158, 11, 0.24)";
            ctx.strokeStyle = "#d97706";
            ctx.lineWidth = 1.9 * dpr;
            ctx.fillRect(hp.x0, hp.y0, hw, hh);
            ctx.strokeRect(hp.x0, hp.y0, hw, hh);
          }
        }
        ctx.restore();
      }
      if (signal5Overlays && signal5Overlays.length > 0) {
        const s5Palette: Record<
          Signal5CanvasOverlayDto["color_token"],
          { stroke: string; fill: string; badgeBg: string }
        > = {
          PURPLE_ANNOT: { stroke: "#7C3AED", fill: "rgba(124, 58, 237, 0.14)", badgeBg: "#6D28D9" },
          RED_STRIKEOUT: { stroke: "#DC2626", fill: "rgba(220, 38, 38, 0.18)", badgeBg: "#B91C1C" },
          YELLOW_HIGHLIGHT: { stroke: "#CA8A04", fill: "rgba(250, 204, 21, 0.24)", badgeBg: "#A16207" },
          GREEN_DIFF: { stroke: "#16A34A", fill: "rgba(22, 163, 74, 0.14)", badgeBg: "#15803D" },
          AMBER_PUA: { stroke: "#D97706", fill: "rgba(245, 158, 11, 0.22)", badgeBg: "#B45309" },
        };
        for (const ov of signal5Overlays) {
          if (ov.unit_index !== page.unit_index) {
            continue;
          }
          const ovBox: NormalizedBBoxBpsDto = {
            x0_bps: ov.bbox_bps.x0_bps,
            y0_bps: ov.bbox_bps.y0_bps,
            x1_bps: ov.bbox_bps.x1_bps,
            y1_bps: ov.bbox_bps.y1_bps,
            poly8_bps: ov.bbox_bps.poly8_bps
              ? [
                  ov.bbox_bps.poly8_bps[0],
                  ov.bbox_bps.poly8_bps[1],
                  ov.bbox_bps.poly8_bps[2],
                  ov.bbox_bps.poly8_bps[3],
                  ov.bbox_bps.poly8_bps[4],
                  ov.bbox_bps.poly8_bps[5],
                  ov.bbox_bps.poly8_bps[6],
                  ov.bbox_bps.poly8_bps[7],
                ]
              : null,
          };
          const proj = projectBpsBoxToCanvasPixels(
            ovBox,
            fullPhysW,
            fullPhysH,
            geometry.totalRotationDeg
          );
          const col = s5Palette[ov.color_token];
          ctx.save();
          ctx.strokeStyle = col.stroke;
          ctx.fillStyle = col.fill;
          ctx.lineWidth = 2.0 * dpr;
          if (ov.modality === "AMBIGUOUS_PUA_CHECKBOX") {
            ctx.setLineDash([4 * dpr, 3 * dpr]);
          }
          if (proj.polyPx && proj.polyPx.length === 8) {
            const p = proj.polyPx;
            ctx.beginPath();
            ctx.moveTo(p[0], p[1]);
            ctx.lineTo(p[2], p[3]);
            ctx.lineTo(p[4], p[5]);
            ctx.lineTo(p[6], p[7]);
            ctx.closePath();
            ctx.fill();
            ctx.stroke();
          } else {
            const bw = Math.max(4, proj.x1 - proj.x0);
            const bh = Math.max(4, proj.y1 - proj.y0);
            ctx.fillRect(proj.x0, proj.y0, bw, bh);
            ctx.strokeRect(proj.x0, proj.y0, bw, bh);
            if (ov.modality === "BUYER_STRIKEOUT") {
              ctx.beginPath();
              ctx.moveTo(proj.x0, proj.y0 + bh / 2);
              ctx.lineTo(proj.x1, proj.y0 + bh / 2);
              ctx.stroke();
            }
          }
          ctx.setLineDash([]);
          if (ov.label_text) {
            const tagText = ov.label_text.slice(0, 32);
            ctx.font = `600 ${Math.round(10 * dpr)}px -apple-system, BlinkMacSystemFont, Inter, sans-serif`;
            const tw = ctx.measureText(tagText).width + 10 * dpr;
            const th = 16 * dpr;
            const bx = Math.max(cropOffsetXPx + 2 * dpr, Math.min(cropOffsetXPx + physW - tw - 2 * dpr, proj.x0));
            const by = Math.max(cropOffsetYPx + 2 * dpr, proj.y0 - th - 2 * dpr);
            ctx.fillStyle = col.badgeBg;
            ctx.fillRect(bx, by, tw, th);
            ctx.fillStyle = "#FFFFFF";
            ctx.fillText(tagText, bx + 5 * dpr, by + 11.5 * dpr);
          }
          ctx.restore();
        }
      }
    }

    if (spotlightTarget && spotlightTarget.unit_index === page.unit_index) {
      const sp = projectBpsBoxToCanvasPixels(
        padBpsBox(spotlightTarget.bbox_bps, 90),
        fullPhysW,
        fullPhysH,
        geometry.totalRotationDeg
      );
      ctx.save();
      ctx.strokeStyle = "#FF3B30";
      ctx.lineWidth = 3.0 * dpr;
      ctx.setLineDash([7 * dpr, 4 * dpr]);
      ctx.strokeRect(sp.x0, sp.y0, Math.max(8, sp.x1 - sp.x0), Math.max(8, sp.y1 - sp.y0));
      ctx.restore();
    }

    ctx.restore();
  }, [
    isMountedCanvas,
    drawable,
    geometry.cssWidthPx,
    geometry.cssHeightPx,
    geometry.viewWindowBps.x0_bps,
    geometry.viewWindowBps.y0_bps,
    geometry.viewSpanWBps,
    geometry.viewSpanHBps,
    geometry.totalRotationDeg,
    geometry.isSideways,
    filteredAnchors,
    isActivePage,
    selectedAnchorId,
    hoveredAnchorId,
    showOverlays,
    signal5Overlays,
    spotlightTarget,
    page.unit_index,
    page.unit_sha256,
  ]);

  const hitTestAnchor = (ev: MouseEvent): { bps: { xBps: number; yBps: number }; hit: PdfSpatialAnchorDto | null } => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return { bps: { xBps: 0, yBps: 0 }, hit: null };
    }
    const rect = canvas.getBoundingClientRect();
    const bps = projectCanvasPointerToUprightBps({
      offsetXPx: ev.clientX - rect.left,
      offsetYPx: ev.clientY - rect.top,
      renderedWidthPx: Math.max(1, rect.width),
      renderedHeightPx: Math.max(1, rect.height),
      viewRotationDeg: geometry.totalRotationDeg,
      viewWindowBps: geometry.viewWindowBps,
    });
    let best: PdfSpatialAnchorDto | null = null;
    let bestArea = Number.POSITIVE_INFINITY;
    for (const a of filteredAnchors) {
      if (
        bps.xBps >= a.bbox_bps.x0_bps &&
        bps.xBps <= a.bbox_bps.x1_bps &&
        bps.yBps >= a.bbox_bps.y0_bps &&
        bps.yBps <= a.bbox_bps.y1_bps
      ) {
        const area = Math.max(1, (a.bbox_bps.x1_bps - a.bbox_bps.x0_bps) * (a.bbox_bps.y1_bps - a.bbox_bps.y0_bps));
        if (area < bestArea) {
          bestArea = area;
          best = a;
        }
      }
    }
    return { bps, hit: best };
  };

  return (
    <div
      ref={(el) => registerCardEl(page.unit_index, el)}
      data-page-index={page.unit_index}
      style={{
        position: "relative",
        width: `${geometry.cssWidthPx}px`,
        height: `${geometry.cssHeightPx}px`,
        margin: "0 auto",
        background: "#FFFFFF",
        borderRadius: "3px",
        boxShadow: isActivePage
          ? "0 4px 18px rgba(0, 0, 0, 0.13), 0 0 0 1px rgba(0, 113, 227, 0.24)"
          : "0 2px 10px rgba(0, 0, 0, 0.09)",
        overflow: "hidden",
        flexShrink: 0,
      }}
    >
      {isMountedCanvas ? (
        <canvas
          ref={canvasRef}
          style={{
            display: "block",
            width: `${geometry.cssWidthPx}px`,
            height: `${geometry.cssHeightPx}px`,
            cursor: hoveredAnchorId ? "pointer" : "crosshair",
          }}
          onMouseMove={(ev) => {
            const { bps, hit } = hitTestAnchor(ev);
            onHoverAnchor(hit?.anchor_id ?? null, bps);
          }}
          onMouseLeave={() => onHoverAnchor(null, null)}
          onClick={(ev) => {
            const { bps, hit } = hitTestAnchor(ev);
            onPickAnchor(page, hit, bps);
          }}
        />
      ) : (
        <div
          class="ap-skeleton"
          style={{
            width: "100%",
            height: "100%",
            borderRadius: "3px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: "#86868B",
            fontSize: "12px",
            fontWeight: 500,
          }}
        >
          Page {page.unit_index}
        </div>
      )}

      {pageError && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "rgba(255, 255, 255, 0.94)",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: "10px",
            padding: "20px",
            textAlign: "center",
          }}
        >
          <div style={{ fontSize: "13px", fontWeight: 600, color: "#991B1B" }}>
            Could not stream Page {page.unit_index} (300 DPI)
          </div>
          <div style={{ fontSize: "12px", color: "#6E6E73", maxWidth: "320px" }}>{pageError}</div>
          <button
            type="button"
            onClick={() => onRetryPage(page.unit_sha256)}
            class="ap-btn ap-btn-primary ap-btn-sm"
          >
            <RefreshIcon size={13} />
            Retry Stream
          </button>
        </div>
      )}
    </div>
  );
}

export interface BpsCanvasViewportDemandExtensions<
  TDrawable,
  TPngResult,
  TAnchorsDto,
  TPersona,
> {
  readonly surfaceKind?: BpsCanvasSurfaceKind;
  readonly sharedBitmapPool?: SharedPageBitmapLruPool<TDrawable>;
  readonly fetchPagePngFn?: (
    personaLens: TPersona,
    unitSha256: string,
    options?: { readonly signal?: AbortSignal; readonly revalidateEtag?: boolean }
  ) => Promise<TPngResult>;
  readonly fetchPageAnchorsFn?: (
    personaLens: TPersona,
    artifactId: string,
    pageNumber: number,
    options?: { readonly hydrateSidecar?: boolean; readonly subSpanRef?: string }
  ) => Promise<TAnchorsDto>;
  readonly signal5Overlays?: readonly Signal5CanvasOverlayDto[];
  readonly onConfirmAmberSelectionMark?: (
    markId: string,
    resolvedState: "SELECTED" | "UNSELECTED"
  ) => void;
  readonly paneTitleOverride?: string;
}

export interface BpsCanvasViewportProps
  extends BpsCanvasViewportDemandExtensions<
    DecodedPageDrawable,
    CachedPagePngResult,
    SinglePageOpticalAnchorsDto,
    PersonaLensSelection
  > {
  manifest: ArtifactOpticalManifestDto;
  personaLens: PersonaLensSelection;
  focusTarget?: SpotlightTargetDto | null;
  onSelectAnchor?: (
    anchor: PdfSpatialAnchorDto,
    page: PageExtractionCacheSummaryDto,
    clickedBps: { xBps: number; yBps: number }
  ) => void;
  onCloseStudio?: () => void;
  onTriggerReExtract?: (mode: "RENORMALIZE_FROM_RAW_CACHE" | "UPGRADE_ENGINE_DELIBERATE") => void;
  reExtractBusy?: boolean;
}

const ZOOM_PRESET_PERCENT_TO_SCALE: ReadonlyArray<{ pct: number; scale: number }> = [
  { pct: 75, scale: 0.285 },
  { pct: 100, scale: 0.38 },
  { pct: 125, scale: 0.475 },
  { pct: 150, scale: 0.57 },
  { pct: 200, scale: 0.76 },
  { pct: 250, scale: 0.95 },
];

export function BpsCanvasViewport(props: BpsCanvasViewportProps) {
  const {
    manifest,
    personaLens,
    focusTarget,
    onSelectAnchor,
    onCloseStudio,
    onTriggerReExtract,
    reExtractBusy,
    surfaceKind = "SUPPLY_CATALOG_BROCHURE",
    sharedBitmapPool,
    fetchPagePngFn,
    fetchPageAnchorsFn,
    signal5Overlays,
    onConfirmAmberSelectionMark,
    paneTitleOverride,
  } = props;

  const effectiveFetchPagePng = fetchPagePngFn ?? fetchCachedPagePngWithEtag;
  const effectiveFetchPageAnchors = fetchPageAnchorsFn ?? fetchArtifactSinglePageAnchors;
  const bitmapKeyPrefix = `${surfaceKind}:`;
  const makeBitmapKey = (unitSha256: string): string => `${bitmapKeyPrefix}${unitSha256}`;

  const pages = manifest.pages;
  const initialFocusIdx =
    focusTarget?.unit_index ?? manifest.spotlight_target?.unit_index ?? pages[0]?.unit_index ?? 1;
  const [selectedUnitIndex, setSelectedUnitIndex] = useState<number>(initialFocusIdx);
  const [selectedAnchorId, setSelectedAnchorId] = useState<string | null>(
    focusTarget?.anchor_id ?? manifest.spotlight_target?.anchor_id ?? null
  );
  const [hoveredAnchorId, setHoveredAnchorId] = useState<string | null>(null);
  const [cursorBps, setCursorBps] = useState<{ xBps: number; yBps: number } | null>(null);
  const [filterKind, setFilterKind] = useState<AnchorFilterCode>("ALL");
  const [showOverlays, setShowOverlays] = useState<boolean>(true);
  const [zoomMode, setZoomMode] = useState<ZoomModeCode>("FIT_CONTENT");
  const [customScale, setCustomScale] = useState<number>(0.38);
  const [userRotationDeg, setUserRotationDeg] = useState<number>(0);
  const [tableViewMode, setTableViewMode] = useState<"HTML_SPANS" | "MARKDOWN">("HTML_SPANS");

  const [leftPanelOpen, setLeftPanelOpen] = useState<boolean>(pages.length > 1);
  const [rightPanelOpen, setRightPanelOpen] = useState<boolean>(true);
  const [inspectorWidthPx, setInspectorWidthPx] = useState<number>(400);
  const [isDraggingSplitter, setIsDraggingSplitter] = useState<boolean>(false);
  const [moreMenuOpen, setMoreMenuOpen] = useState<boolean>(false);
  const [auditCardOpen, setAuditCardOpen] = useState<boolean>(false);
  const [maximizedModal, setMaximizedModal] = useState<"NONE" | "CROP" | "CONTENT">("NONE");
  const [glossaryOpen, setGlossaryOpen] = useState<boolean>(false);
  const [cropDetailsOpen, setCropDetailsOpen] = useState<boolean>(false);
  const [visibleOutlineLimit, setVisibleOutlineLimit] = useState<number>(40);

  // Virtualized left page rail scroll state
  const [railScrollTop, setRailScrollTop] = useState<number>(0);
  const [railHeightPx, setRailHeightPx] = useState<number>(600);

  // Stage container measurement via ResizeObserver
  const [stageMeasuredPx, setStageMeasuredPx] = useState<{ w: number; h: number }>({ w: 0, h: 0 });
  const [studioWidthPx, setStudioWidthPx] = useState<number>(1280);

  // Per-page anchors & lazy sidecar hydration map
  const [anchorsByPageMap, setAnchorsByPageMap] = useState<Record<string, PdfSpatialAnchorDto[]>>(
    manifest.anchors_by_page
  );
  const [hydratedPages, setHydratedPages] = useState<ReadonlySet<number>>(() => {
    const initial = new Set<number>(manifest.hydrated_sidecar_pages ?? []);
    if (initial.size === 0) {
      for (const key of Object.keys(manifest.anchors_by_page)) {
        const parsed = Number(key);
        if (Number.isFinite(parsed) && parsed >= 1) {
          initial.add(parsed);
        }
      }
    }
    return initial;
  });
  const [hydratingPageIdx, setHydratingPageIdx] = useState<number | null>(null);
  const hydratingInFlightRef = useRef<Set<number>>(new Set());

  // Viewport-driven IntersectionObserver + bounded `MAX_ACTIVE_BITMAPS = 3` LRU GPU bitmap pool
  const [visiblePages, setVisiblePages] = useState<number[]>(() => {
    const startPage = pages.find((p) => p.unit_index === initialFocusIdx) ?? pages[0];
    return startPage ? [startPage.unit_index] : [];
  });
  const localBitmapPoolRef = useRef<SharedPageBitmapLruPool<DecodedPageDrawable> | null>(null);
  if (localBitmapPoolRef.current === null) {
    localBitmapPoolRef.current = createSharedPageBitmapLruPool<DecodedPageDrawable>(
      MAX_ACTIVE_BITMAPS
    );
  }
  const activeBitmapPool = sharedBitmapPool ?? localBitmapPoolRef.current;
  const inflightShasRef = useRef<Set<string>>(new Set());
  // Pages wanted by the latest run of the bitmap effect, and whether the viewport is mounted.
  // A fetch started by an earlier run still delivers its page if that page is still wanted;
  // the newer run skipped it because it was already in flight.
  const wantedBitmapKeysRef = useRef<Set<string>>(new Set());
  const viewportMountedRef = useRef(true);
  useEffect(() => {
    viewportMountedRef.current = true;
    return () => {
      viewportMountedRef.current = false;
    };
  }, []);
  const [bitmapVersion, setBitmapVersion] = useState<number>(0);
  const [pageErrorsBySha, setPageErrorsBySha] = useState<Record<string, string>>({});
  const [retryNonceBySha, setRetryNonceBySha] = useState<Record<string, number>>({});
  const [retrievalStats, setRetrievalStats] = useState<Omit<CachedPagePngResult, "blob"> | null>(null);

  const studioRootRef = useRef<HTMLDivElement | null>(null);
  const stageScrollRef = useRef<HTMLDivElement | null>(null);
  const railScrollRef = useRef<HTMLDivElement | null>(null);
  const moreMenuRef = useRef<HTMLDivElement | null>(null);
  const loupeCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const modalLoupeCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const cardElsRef = useRef<Map<number, HTMLDivElement>>(new Map());
  const suppressScrollSpyUntilRef = useRef<number>(0);

  const activePage: PageExtractionCacheSummaryDto | undefined =
    pages.find((p) => p.unit_index === selectedUnitIndex) ?? pages[0];
  const activeDrawable: DecodedPageDrawable | null = activePage
    ? activeBitmapPool.peek(makeBitmapKey(activePage.unit_sha256))
    : null;

  const pageAnchors: readonly PdfSpatialAnchorDto[] = activePage
    ? anchorsByPageMap[String(activePage.unit_index)] ?? []
    : [];

  const filterPageAnchors = (anchors: readonly PdfSpatialAnchorDto[]): PdfSpatialAnchorDto[] =>
    anchors.filter((a) => {
      if (filterKind === "ALL") {
        return true;
      }
      if (filterKind === "AMBER_CHECKS") {
        return isAnchorAmberFlagged(a);
      }
      return a.anchor_kind === filterKind;
    });

  const filteredAnchors = filterPageAnchors(pageAnchors);
  const selectedAnchor: PdfSpatialAnchorDto | null =
    filteredAnchors.find((a) => a.anchor_id === selectedAnchorId) ?? filteredAnchors[0] ?? null;

  const amberCountOnPage = pageAnchors.filter((a) => isAnchorAmberFlagged(a)).length;
  const orderingCount = pageAnchors.filter((a) => a.anchor_kind === "PDF_ORDERING_BOX").length;
  const tableCount = pageAnchors.filter((a) => a.anchor_kind === "PDF_SPEC_TABLE").length;
  const figureCount = pageAnchors.filter((a) => a.anchor_kind === "PDF_FIGURE_CALLOUT").length;
  const proseCount = pageAnchors.filter((a) => a.anchor_kind === "PDF_PROSE_BLOCK").length;

  const autoContentRotation = activePage ? snapAngleCdegToQuadrant(activePage.content_angle_cdeg) : 0;
  const totalRotationDeg = (autoContentRotation + userRotationDeg) % 360;

  // Reset state cleanly when switching manifest
  useEffect(() => {
    setAnchorsByPageMap(manifest.anchors_by_page);
    const nextHydrated = new Set<number>(manifest.hydrated_sidecar_pages ?? []);
    if (nextHydrated.size === 0) {
      for (const key of Object.keys(manifest.anchors_by_page)) {
        const parsed = Number(key);
        if (Number.isFinite(parsed) && parsed >= 1) {
          nextHydrated.add(parsed);
        }
      }
    }
    setHydratedPages(nextHydrated);
    hydratingInFlightRef.current.clear();
  }, [manifest]);

  useEffect(() => {
    const startIdx =
      focusTarget?.unit_index ??
      manifest.spotlight_target?.unit_index ??
      manifest.pages[0]?.unit_index ??
      1;
    setSelectedUnitIndex(startIdx);
    setSelectedAnchorId(focusTarget?.anchor_id ?? manifest.spotlight_target?.anchor_id ?? null);
    setUserRotationDeg(0);
    setMaximizedModal("NONE");
    setVisibleOutlineLimit(40);
    setVisiblePages(manifest.pages.length > 0 ? [startIdx] : []);
    setLeftPanelOpen(manifest.pages.length > 1);
  }, [manifest.artifact_id]);

  // Close popovers on outside click
  useEffect(() => {
    if (!moreMenuOpen && !auditCardOpen) {
      return;
    }
    const onPointerDown = (ev: MouseEvent): void => {
      if (moreMenuRef.current && !moreMenuRef.current.contains(ev.target as Node)) {
        setMoreMenuOpen(false);
        setAuditCardOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [moreMenuOpen, auditCardOpen]);

  // Escape closes internal modals/popovers first before parent Quick Look closes
  useEffect(() => {
    if (maximizedModal === "NONE" && !moreMenuOpen && !auditCardOpen) {
      return;
    }
    const onKey = (ev: KeyboardEvent): void => {
      if (ev.key === "Escape") {
        ev.stopPropagation();
        if (maximizedModal !== "NONE") {
          setMaximizedModal("NONE");
        } else {
          setMoreMenuOpen(false);
          setAuditCardOpen(false);
        }
      }
    };
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, [maximizedModal, moreMenuOpen, auditCardOpen]);

  // Smart-collapse Pixel Crop: auto-open ONLY on Amber or rotated sideways blocks
  useEffect(() => {
    if (!selectedAnchor) {
      setCropDetailsOpen(false);
      return;
    }
    const isRotated = Math.abs(selectedAnchor.span_angle_cdeg) >= 7500;
    setCropDetailsOpen(isAnchorAmberFlagged(selectedAnchor) || isRotated);
  }, [selectedAnchor?.anchor_id]);

  // Observe Studio & Stage dimensions via ResizeObserver
  useEffect(() => {
    const rootEl = studioRootRef.current;
    const stageEl = stageScrollRef.current;
    const railEl = railScrollRef.current;
    const syncSizes = (): void => {
      if (studioRootRef.current) {
        setStudioWidthPx(studioRootRef.current.clientWidth);
      }
      if (stageScrollRef.current) {
        setStageMeasuredPx({
          w: stageScrollRef.current.clientWidth,
          h: stageScrollRef.current.clientHeight,
        });
      }
      if (railScrollRef.current) {
        setRailHeightPx(railScrollRef.current.clientHeight || 600);
      }
    };
    syncSizes();
    if (typeof ResizeObserver === "function") {
      const ro = new ResizeObserver(() => syncSizes());
      if (rootEl) ro.observe(rootEl);
      if (stageEl) ro.observe(stageEl);
      if (railEl) ro.observe(railEl);
      return () => ro.disconnect();
    }
    window.addEventListener("resize", syncSizes);
    return () => window.removeEventListener("resize", syncSizes);
  }, [leftPanelOpen, rightPanelOpen, inspectorWidthPx]);

  // Scroll to target page cleanly (direct stageScrollRef.scrollTop prevents smooth-scroll ResizeObserver drift)
  const scrollToPage = (unitIndex: number, behavior: ScrollBehavior = "smooth"): void => {
    setSelectedUnitIndex(unitIndex);
    setVisibleOutlineLimit(40);
    suppressScrollSpyUntilRef.current = performance.now() + 950;
    const stageEl = stageScrollRef.current;
    const el = cardElsRef.current.get(unitIndex);
    if (stageEl && el) {
      const targetTop = Math.max(0, el.offsetTop - 16);
      if (behavior === "auto") {
        stageEl.scrollTop = targetTop;
      } else {
        stageEl.scrollTo({ top: targetTop, behavior });
      }
    } else if (el) {
      el.scrollIntoView({ behavior, block: "start" });
    }
    const railEl = railScrollRef.current;
    if (railEl) {
      const posIdx = pages.findIndex((p) => p.unit_index === unitIndex);
      if (posIdx >= 0) {
        railEl.scrollTop = Math.max(0, (posIdx - 3) * PAGE_RAIL_ROW_H);
      }
    }
  };

  // Spotlight jump from focusTarget (instant alignment + post-ResizeObserver stabilization)
  const stageReadyFlag = stageMeasuredPx.w > 0;
  useEffect(() => {
    const target = focusTarget ?? manifest.spotlight_target;
    if (!target) {
      return;
    }
    setFilterKind("ALL");
    if (target.anchor_id) {
      setSelectedAnchorId(target.anchor_id);
    }
    scrollToPage(target.unit_index, "auto");
    const rafId = window.requestAnimationFrame(() => {
      scrollToPage(target.unit_index, "auto");
    });
    const settleTimer = window.setTimeout(() => {
      scrollToPage(target.unit_index, "auto");
    }, 120);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.clearTimeout(settleTimer);
    };
  }, [focusTarget, manifest.spotlight_target, stageReadyFlag]);

  // IntersectionObserver on page cards in the continuous vertical stage
  useEffect(() => {
    const stageEl = stageScrollRef.current;
    if (!stageEl || typeof IntersectionObserver !== "function") {
      return;
    }
    const visibleSet = new Set<number>([selectedUnitIndex]);
    const io = new IntersectionObserver(
      (entries) => {
        let changed = false;
        for (const entry of entries) {
          const idxAttr = (entry.target as HTMLElement).dataset.pageIndex;
          const idx = Number(idxAttr);
          if (!Number.isFinite(idx) || idx < 1) {
            continue;
          }
          if (entry.isIntersecting) {
            if (!visibleSet.has(idx)) {
              visibleSet.add(idx);
              changed = true;
            }
          } else if (visibleSet.delete(idx)) {
            changed = true;
          }
        }
        if (changed) {
          const ordered = Array.from(visibleSet).sort((a, b) => a - b);
          setVisiblePages(ordered.length > 0 ? ordered : [selectedUnitIndex]);
        }
      },
      { root: stageEl, rootMargin: "650px 0px", threshold: 0.01 }
    );
    for (const el of cardElsRef.current.values()) {
      io.observe(el);
    }
    return () => io.disconnect();
  }, [pages.length, manifest.artifact_id]);

  // Scroll-spy to update active page indicator as user scrolls vertically
  useEffect(() => {
    const stageEl = stageScrollRef.current;
    if (!stageEl || pages.length <= 1) {
      return;
    }
    let rafId = 0;
    const onScroll = (): void => {
      if (performance.now() < suppressScrollSpyUntilRef.current) {
        return;
      }
      if (rafId) {
        return;
      }
      rafId = window.requestAnimationFrame(() => {
        rafId = 0;
        const stageRect = stageEl.getBoundingClientRect();
        const midY = stageRect.top + stageRect.height * 0.38;
        let closestIdx = selectedUnitIndex;
        let closestDist = Number.POSITIVE_INFINITY;
        for (const [idx, el] of cardElsRef.current.entries()) {
          const r = el.getBoundingClientRect();
          const dist = Math.abs((r.top + r.bottom) / 2 - midY);
          if (dist < closestDist) {
            closestDist = dist;
            closestIdx = idx;
          }
        }
        if (closestIdx !== selectedUnitIndex) {
          setSelectedUnitIndex(closestIdx);
        }
      });
    };
    stageEl.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      stageEl.removeEventListener("scroll", onScroll);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [pages.length, selectedUnitIndex]);

  // Subscribe to shared GPU bitmap pool updates & dispose owned bitmaps on unmount
  useEffect(() => {
    const unsubscribe = activeBitmapPool.subscribe(() => {
      setBitmapVersion((v) => v + 1);
    });
    return () => {
      unsubscribe();
      activeBitmapPool.evictAllOwnedBy(bitmapKeyPrefix, (evicted) => {
        scheduleDeferredDrawableClose(evicted);
      });
    };
  }, [activeBitmapPool, bitmapKeyPrefix]);

  // Bounded `MAX_ACTIVE_BITMAPS = 3` LRU fetch & decode pipeline
  const wantedIndices = (() => {
    const set = new Set<number>();
    if (activePage) {
      set.add(activePage.unit_index);
    }
    for (const vp of visiblePages) {
      set.add(vp);
    }
    const sorted = Array.from(set).sort(
      (a, b) => Math.abs(a - selectedUnitIndex) - Math.abs(b - selectedUnitIndex)
    );
    // Also prefetch immediate next page if room in 3-slot LRU pool
    if (sorted.length < activeBitmapPool.maxActiveBitmaps && activePage) {
      const nextP = pages.find((p) => p.unit_index === activePage.unit_index + 1);
      if (nextP && !sorted.includes(nextP.unit_index)) {
        sorted.push(nextP.unit_index);
      }
    }
    return sorted.slice(0, activeBitmapPool.maxActiveBitmaps);
  })();
  const wantedKey = wantedIndices.join(",");

  useEffect(() => {
    let alive = true;
    const wantedPages = wantedIndices
      .map((idx) => pages.find((p) => p.unit_index === idx))
      .filter((p): p is PageExtractionCacheSummaryDto => Boolean(p));

    wantedBitmapKeysRef.current = new Set(wantedPages.map((p) => makeBitmapKey(p.unit_sha256)));

    // Touch wanted shas in LRU order across local or shared 3-bitmap pool
    for (const p of wantedPages) {
      const key = makeBitmapKey(p.unit_sha256);
      const existing = activeBitmapPool.touchAndGet(key);
      if (existing && existing.closed) {
        activeBitmapPool.evictAllOwnedBy(key, (closedItem) => {
          scheduleDeferredDrawableClose(closedItem);
        });
      }
    }

    for (const p of wantedPages) {
      const sha = p.unit_sha256;
      const key = makeBitmapKey(sha);
      const retryCount = retryNonceBySha[sha] ?? 0;
      const existing = activeBitmapPool.peek(key);
      if ((existing && !existing.closed && retryCount === 0) || inflightShasRef.current.has(key)) {
        continue;
      }
      inflightShasRef.current.add(key);
      void effectiveFetchPagePng(personaLens, sha, {
        revalidateEtag: retryCount > 0,
      })
        .then(async (res) => {
          const decoded = await decodePngBlobToDrawable(res.blob, sha);
          const stillWanted = viewportMountedRef.current && wantedBitmapKeysRef.current.has(key);
          if (!alive && !stillWanted) {
            decoded.close();
            return;
          }
          activeBitmapPool.putWithEviction(key, decoded, (evicted) => {
            scheduleDeferredDrawableClose(evicted);
          });

          if (activePage && sha === activePage.unit_sha256) {
            setRetrievalStats({
              etag: res.etag,
              httpStatus: res.httpStatus,
              verifiedBytes: res.verifiedBytes,
              serverLatencyMs: res.serverLatencyMs,
              clientRoundtripMs: res.clientRoundtripMs,
            });
          }
          setPageErrorsBySha((prevErrs) => {
            if (!(sha in prevErrs)) {
              return prevErrs;
            }
            const copy = { ...prevErrs };
            delete copy[sha];
            return copy;
          });
          setBitmapVersion((v) => v + 1);
        })
        .catch((err: unknown) => {
          if (!alive && !(viewportMountedRef.current && wantedBitmapKeysRef.current.has(key))) {
            return;
          }
          setPageErrorsBySha((prevErrs) => ({
            ...prevErrs,
            [sha]: err instanceof Error ? err.message : String(err),
          }));
        })
        .finally(() => {
          inflightShasRef.current.delete(key);
        });
    }

    return () => {
      alive = false;
    };
  }, [wantedKey, personaLens, manifest.artifact_id, retryNonceBySha, activeBitmapPool, bitmapKeyPrefix]);

  // Lazy `< 1 ms` per-page anchor hydration (`fetchArtifactSinglePageAnchors`) for visible & active pages
  useEffect(() => {
    let alive = true;
    for (const idx of wantedIndices) {
      if (hydratedPages.has(idx) || hydratingInFlightRef.current.has(idx)) {
        continue;
      }
      hydratingInFlightRef.current.add(idx);
      if (idx === selectedUnitIndex) {
        setHydratingPageIdx(idx);
      }
      void effectiveFetchPageAnchors(personaLens, manifest.artifact_id, idx, {
        hydrateSidecar: true,
      })
        .then((res) => {
          if (!alive) {
            return;
          }
          setAnchorsByPageMap((prev) => ({
            ...prev,
            [String(idx)]: res.anchors,
          }));
          setHydratedPages((prev) => {
            const next = new Set(prev);
            next.add(idx);
            return next;
          });
        })
        .catch((err: unknown) => {
          reportUiDiagnosticError("fetchArtifactSinglePageAnchors", err, {
            quietConsoleOnly: true,
          });
        })
        .finally(() => {
          hydratingInFlightRef.current.delete(idx);
          if (alive) {
            setHydratingPageIdx((cur) => (cur === idx ? null : cur));
          }
        });
    }
    return () => {
      alive = false;
    };
  }, [wantedKey, hydratedPages, manifest.artifact_id, personaLens, selectedUnitIndex]);

  // Render Pixel Crop in Right Inspector when details open
  useEffect(() => {
    if (!cropDetailsOpen || !rightPanelOpen) {
      return;
    }
    const loupe = loupeCanvasRef.current;
    if (!loupe || !activeDrawable || !selectedAnchor) {
      return;
    }
    paintUprightCropOntoCanvas({
      canvas: loupe,
      drawable: activeDrawable,
      anchor: selectedAnchor,
      availWidthCss: Math.max(220, inspectorWidthPx - 54),
      maxHeightCss: 360,
      maxScale: 2.6,
    });
  }, [cropDetailsOpen, rightPanelOpen, activeDrawable, selectedAnchor, inspectorWidthPx, bitmapVersion]);

  // Render Maximized Full-Screen Crop modal
  useEffect(() => {
    if (maximizedModal !== "CROP") {
      return;
    }
    const modalCanvas = modalLoupeCanvasRef.current;
    if (!modalCanvas || !activeDrawable || !selectedAnchor) {
      return;
    }
    paintUprightCropOntoCanvas({
      canvas: modalCanvas,
      drawable: activeDrawable,
      anchor: selectedAnchor,
      availWidthCss: Math.min(1180, window.innerWidth - 110),
      maxHeightCss: Math.min(760, window.innerHeight - 190),
      maxScale: 3.5,
    });
  }, [maximizedModal, activeDrawable, selectedAnchor, bitmapVersion]);

  // Draggable split divider handler (`280–620 px`)
  const handleSplitterPointerDown = (ev: PointerEvent): void => {
    ev.preventDefault();
    const startX = ev.clientX;
    const startWidth = inspectorWidthPx;
    setIsDraggingSplitter(true);
    const onMove = (moveEv: PointerEvent): void => {
      const delta = startX - moveEv.clientX;
      const clamped = Math.max(280, Math.min(620, Math.round(startWidth + delta)));
      setInspectorWidthPx(clamped);
    };
    const onUp = (): void => {
      setIsDraggingSplitter(false);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  // Stage geometry & effective zoom %
  const fallbackStageW = Math.max(
    360,
    studioWidthPx - (leftPanelOpen ? 172 : 0) - (rightPanelOpen ? inspectorWidthPx + 7 : 0) - 44
  );
  const availStageW = stageMeasuredPx.w > 80 ? Math.max(220, stageMeasuredPx.w - 40) : fallbackStageW;
  const availStageH = stageMeasuredPx.h > 80 ? Math.max(320, stageMeasuredPx.h - 40) : 640;

  const activeGeometry = activePage
    ? computePageGeometry({
        page: activePage,
        drawable: activeDrawable,
        anchors: pageAnchors,
        zoomMode,
        customScale,
        userRotationDeg,
        availStageW,
        availStageH,
      })
    : null;
  const effectiveZoomPct = activeGeometry
    ? Math.max(25, Math.min(450, Math.round((activeGeometry.displayScale / 0.38) * 100)))
    : 100;

  const stepZoom = (dir: -1 | 1): void => {
    const cur = activeGeometry?.displayScale ?? customScale;
    const next = Math.max(0.18, Math.min(1.6, Number((cur + dir * 0.1).toFixed(3))));
    setZoomMode("CUSTOM");
    setCustomScale(next);
  };

  // Virtualized left page rail slice
  const railStartIdx = Math.max(0, Math.floor(railScrollTop / PAGE_RAIL_ROW_H) - PAGE_RAIL_OVERSCAN);
  const railVisibleCount = Math.ceil(railHeightPx / PAGE_RAIL_ROW_H) + PAGE_RAIL_OVERSCAN * 2;
  const railEndIdx = Math.min(pages.length, railStartIdx + railVisibleCount);
  const railVisiblePages = pages.slice(railStartIdx, railEndIdx);
  const railTotalHeight = pages.length * PAGE_RAIL_ROW_H;

  // Mounted canvas window: visible pages ± 1 around selected page so DOM & GPU stay strictly bounded
  const mountedCanvasSet = new Set<number>(wantedIndices);
  if (activePage) {
    mountedCanvasSet.add(activePage.unit_index);
  }
  for (const vp of visiblePages) {
    mountedCanvasSet.add(vp);
  }

  const activePal = selectedAnchor
    ? anchorStrokePalette(selectedAnchor.anchor_kind, isAnchorAmberFlagged(selectedAnchor))
    : null;
  const showSplitterAndInspector = rightPanelOpen && studioWidthPx >= 640;
  const spotlight = focusTarget ?? manifest.spotlight_target;

  return (
    <div
      ref={studioRootRef}
      style={{
        height: "100%",
        flex: 1,
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
        background: "#E8E8ED",
        color: "#1D1D1F",
        fontFamily: "var(--ap-font)",
      }}
    >
      {/* Single 48 px Frosted Light Apple Preview Toolbar */}
      <header class="ap-preview-toolbar" data-testid="preview-toolbar">
        {/* Left: Sidebar Toggle + Truncated Filename + Page X of N */}
        <div style={{ display: "flex", alignItems: "center", gap: "8px", minWidth: 0 }}>
          <button
            type="button"
            class={`ap-icon-btn ${leftPanelOpen ? "active" : ""}`}
            data-testid="preview-sidebar-toggle"
            aria-pressed={leftPanelOpen}
            title="Toggle Pages Sidebar"
            onClick={() => setLeftPanelOpen((v) => !v)}
          >
            <SidebarIcon size={15} />
          </button>

          <span
            title={paneTitleOverride ?? manifest.original_filename}
            style={{
              fontSize: "13px",
              fontWeight: 600,
              color: "#1D1D1F",
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              maxWidth: "220px",
              letterSpacing: "-0.01em",
            }}
          >
            {paneTitleOverride ?? manifest.original_filename}
          </span>

          <span style={{ color: "rgba(0,0,0,0.18)" }}>|</span>

          <div
            class="ap-tabular"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "4px",
              fontSize: "12px",
              color: "#6E6E73",
              whiteSpace: "nowrap",
            }}
          >
            {pages.length > 1 && (
              <button
                type="button"
                class="ap-icon-btn"
                style={{ minWidth: "24px", height: "24px", padding: 0 }}
                disabled={!activePage || !pages[0] || activePage.unit_index <= pages[0].unit_index}
                title="Previous page"
                onClick={() => {
                  const pos = pages.findIndex((p) => p.unit_index === selectedUnitIndex);
                  const prevPage = pos > 0 ? pages[pos - 1] : undefined;
                  if (prevPage) {
                    scrollToPage(prevPage.unit_index);
                  }
                }}
              >
                ‹
              </button>
            )}
            <span>
              Page <strong style={{ color: "#1D1D1F" }}>{activePage?.unit_index ?? 1}</strong> of {pages.length}
            </span>
            {pages.length > 1 && (
              <button
                type="button"
                class="ap-icon-btn"
                style={{ minWidth: "24px", height: "24px", padding: 0 }}
                disabled={
                  !activePage ||
                  !pages[pages.length - 1] ||
                  activePage.unit_index >= (pages[pages.length - 1]?.unit_index ?? 0)
                }
                title="Next page"
                onClick={() => {
                  const pos = pages.findIndex((p) => p.unit_index === selectedUnitIndex);
                  const nextPage = pos >= 0 && pos < pages.length - 1 ? pages[pos + 1] : undefined;
                  if (nextPage) {
                    scrollToPage(nextPage.unit_index);
                  }
                }}
              >
                ›
              </button>
            )}
          </div>
        </div>

        {/* Center: Zoom + Rotate + Overlays + Filter */}
        <div style={{ display: "flex", alignItems: "center", gap: "6px", flexWrap: "nowrap" }}>
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              background: "rgba(0, 0, 0, 0.04)",
              borderRadius: "8px",
              padding: "1px 2px",
              gap: "1px",
            }}
          >
            <button
              type="button"
              class="ap-icon-btn"
              style={{ minWidth: "26px", height: "26px", padding: 0 }}
              title="Zoom out"
              onClick={() => stepZoom(-1)}
            >
              <ZoomOutIcon size={13} />
            </button>
            <select
              aria-label="Zoom mode"
              value={zoomMode === "CUSTOM" ? "CUSTOM" : zoomMode}
              onChange={(e) => {
                const v = (e.target as HTMLSelectElement).value;
                if (v === "FIT_CONTENT" || v === "FIT_WIDTH" || v === "FIT_PAGE") {
                  setZoomMode(v);
                } else {
                  const pct = Number(v);
                  const found = ZOOM_PRESET_PERCENT_TO_SCALE.find((z) => z.pct === pct);
                  if (found) {
                    setZoomMode("CUSTOM");
                    setCustomScale(found.scale);
                  }
                }
              }}
              style={{
                border: "none",
                background: "transparent",
                fontSize: "12px",
                fontWeight: 500,
                color: "#1D1D1F",
                padding: "2px 4px",
                cursor: "pointer",
                fontVariantNumeric: "tabular-nums",
                whiteSpace: "nowrap",
                maxWidth: "152px",
              }}
            >
              <option value="FIT_CONTENT">Fit ({effectiveZoomPct}%)</option>
              <option value="FIT_WIDTH">Fit Width</option>
              <option value="FIT_PAGE">Fit Page</option>
              {zoomMode === "CUSTOM" && <option value="CUSTOM">{effectiveZoomPct}%</option>}
              {ZOOM_PRESET_PERCENT_TO_SCALE.map((z) => (
                <option key={z.pct} value={String(z.pct)}>
                  {z.pct}%
                </option>
              ))}
            </select>
            <button
              type="button"
              class="ap-icon-btn"
              style={{ minWidth: "26px", height: "26px", padding: 0 }}
              title="Zoom in"
              onClick={() => stepZoom(1)}
            >
              <ZoomInIcon size={13} />
            </button>
          </div>

          <button
            type="button"
            class="ap-icon-btn"
            title="Rotate 90° clockwise"
            onClick={() => setUserRotationDeg((r) => (r + 90) % 360)}
          >
            <RotateIcon size={14} />
            {totalRotationDeg !== 0 && <span class="ap-tabular">{totalRotationDeg}°</span>}
          </button>

          <button
            type="button"
            class={`ap-icon-btn ${showOverlays ? "active" : ""}`}
            data-testid="preview-overlays-toggle"
            aria-pressed={showOverlays}
            title="Toggle bounding-box overlays"
            onClick={() => setShowOverlays((v) => !v)}
          >
            <LayersIcon size={14} />
            <span>Overlays</span>
          </button>

          <select
            aria-label="Filter detected blocks"
            value={filterKind}
            onChange={(e) => setFilterKind((e.target as HTMLSelectElement).value as AnchorFilterCode)}
            class="ap-select"
            style={{
              height: "30px",
              padding: "0 24px 0 9px",
              fontSize: "12px",
              borderRadius: "8px",
              background: "#FFFFFF",
              width: "auto",
            }}
          >
            <option value="ALL">All Blocks ({pageAnchors.length})</option>
            <option value="PDF_ORDERING_BOX">Ordering Boxes ({orderingCount})</option>
            <option value="PDF_SPEC_TABLE">Spec Tables ({tableCount})</option>
            <option value="PDF_FIGURE_CALLOUT">Figures ({figureCount})</option>
            <option value="PDF_PROSE_BLOCK">Prose ({proseCount})</option>
            <option value="AMBER_CHECKS">Amber Checks ({amberCountOnPage})</option>
          </select>

          {amberCountOnPage > 0 && (
            <button
              type="button"
              onClick={() => setFilterKind((k) => (k === "AMBER_CHECKS" ? "ALL" : "AMBER_CHECKS"))}
              class="ap-pill ap-pill-amber"
              style={{ border: "none", cursor: "pointer", padding: "3px 8px", fontSize: "11.5px" }}
              title="Filter Amber Checks on this page"
            >
              <AlertIcon size={12} />
              <span class="ap-tabular">{amberCountOnPage}</span>
            </button>
          )}
        </div>

        {/* Right: Overflow Menu (•••) + Inspector Toggle + Close (×) */}
        <div ref={moreMenuRef} style={{ position: "relative", display: "flex", alignItems: "center", gap: "4px" }}>
          <button
            type="button"
            class={`ap-icon-btn ${moreMenuOpen ? "active" : ""}`}
            data-testid="preview-more-menu-btn"
            aria-expanded={moreMenuOpen}
            title="More actions"
            onClick={() => {
              setAuditCardOpen(false);
              setMoreMenuOpen((v) => !v);
            }}
          >
            <MoreIcon size={15} />
          </button>

          {moreMenuOpen && (
            <div
              class="ap-popover"
              role="menu"
              style={{
                position: "absolute",
                top: "calc(100% + 6px)",
                right: "54px",
                zIndex: 60,
                width: "228px",
                padding: "6px",
              }}
            >
              {onTriggerReExtract && (
                <button
                  type="button"
                  role="menuitem"
                  data-testid="preview-renormalize-btn"
                  disabled={reExtractBusy}
                  onClick={() => {
                    setMoreMenuOpen(false);
                    onTriggerReExtract("RENORMALIZE_FROM_RAW_CACHE");
                  }}
                  style={{
                    width: "100%",
                    textAlign: "left",
                    border: "none",
                    background: "transparent",
                    padding: "8px 10px",
                    borderRadius: "8px",
                    fontSize: "12.5px",
                    fontWeight: 500,
                    color: "#1D1D1F",
                    display: "flex",
                    alignItems: "center",
                    gap: "8px",
                    cursor: reExtractBusy ? "not-allowed" : "pointer",
                  }}
                >
                  <RefreshIcon size={13} />
                  <span>{reExtractBusy ? "Rebuilding Boxes…" : "Rebuild Boxes (₹0 Cache)"}</span>
                </button>
              )}
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMoreMenuOpen(false);
                  setAuditCardOpen((v) => !v);
                }}
                style={{
                  width: "100%",
                  textAlign: "left",
                  border: "none",
                  background: "transparent",
                  padding: "8px 10px",
                  borderRadius: "8px",
                  fontSize: "12.5px",
                  fontWeight: 500,
                  color: "#1D1D1F",
                  display: "flex",
                  alignItems: "center",
                  gap: "8px",
                  cursor: "pointer",
                }}
              >
                <LayersIcon size={13} />
                <span>Audit &amp; Extraction Cost</span>
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMoreMenuOpen(false);
                  setGlossaryOpen(true);
                }}
                style={{
                  width: "100%",
                  textAlign: "left",
                  border: "none",
                  background: "transparent",
                  padding: "8px 10px",
                  borderRadius: "8px",
                  fontSize: "12.5px",
                  fontWeight: 500,
                  color: "#1D1D1F",
                  display: "flex",
                  alignItems: "center",
                  gap: "8px",
                  cursor: "pointer",
                }}
              >
                <HelpIcon size={13} />
                <span>Glossary</span>
              </button>
            </div>
          )}

          {auditCardOpen && (
            <div
              class="ap-popover"
              style={{
                position: "absolute",
                top: "calc(100% + 6px)",
                right: "54px",
                zIndex: 60,
                width: "290px",
                padding: "14px 16px",
                fontSize: "12px",
                color: "#1D1D1F",
              }}
            >
              <div style={{ fontWeight: 600, fontSize: "13px", marginBottom: "8px" }}>
                Extraction &amp; Cache Audit
              </div>
              <div style={{ display: "grid", gap: "6px", color: "#6E6E73" }}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span>Billed OCR</span>
                  <strong class="ap-tabular" style={{ color: "#1D1D1F" }}>
                    {manifest.formatted_billed_inr} ({manifest.billed_pages_count}p)
                  </strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span>Cache Saved</span>
                  <strong class="ap-tabular" style={{ color: "#166534" }}>
                    {manifest.formatted_avoided_inr} ({manifest.cache_avoided_pages_count}p)
                  </strong>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span>Extractor Gen</span>
                  <span style={{ fontFamily: "var(--ap-mono)", fontSize: "11px", color: "#1D1D1F" }}>
                    gen {manifest.extraction_gen} · {manifest.active_extractor_version}
                  </span>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span>File SHA-256</span>
                  <span style={{ fontFamily: "var(--ap-mono)", fontSize: "11px", color: "#1D1D1F" }}>
                    {manifest.file_sha256.slice(0, 12)}…
                  </span>
                </div>
              </div>
            </div>
          )}

          <button
            type="button"
            class={`ap-icon-btn ${rightPanelOpen ? "active" : ""}`}
            data-testid="preview-inspector-toggle"
            aria-pressed={rightPanelOpen}
            title="Toggle Inspector"
            onClick={() => setRightPanelOpen((v) => !v)}
          >
            <InspectorIcon size={15} />
          </button>

          {onCloseStudio && (
            <button
              type="button"
              class="ap-icon-btn"
              title="Close Quick Look (Esc)"
              aria-label="Close Quick Look"
              onClick={onCloseStudio}
            >
              <CloseIcon size={14} />
            </button>
          )}
        </div>
      </header>

      {/* Main Flex Workspace (`0` double scrollbars) */}
      <div
        style={{
          flex: 1,
          minHeight: 0,
          display: "flex",
          overflow: "hidden",
          overscrollBehavior: "contain",
        }}
      >
        {/* Left Virtualized Page Rail */}
        {leftPanelOpen && (
          <aside
            aria-label="Pages"
            style={{
              width: "172px",
              flexShrink: 0,
              background: "#FBFBFD",
              borderRight: "1px solid var(--ap-border)",
              display: "flex",
              flexDirection: "column",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                padding: "9px 12px 7px",
                fontSize: "11px",
                fontWeight: 600,
                color: "#86868B",
                letterSpacing: "0.02em",
                borderBottom: "1px solid var(--ap-hairline)",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <span>PAGES</span>
              <span class="ap-tabular">{pages.length}</span>
            </div>
            <div
              ref={railScrollRef}
              onScroll={(e) => setRailScrollTop((e.currentTarget as HTMLDivElement).scrollTop)}
              style={{
                flex: 1,
                overflowY: "auto",
                overscrollBehavior: "contain",
                position: "relative",
              }}
            >
              <div style={{ height: `${railTotalHeight}px`, position: "relative" }}>
                {railVisiblePages.map((p, idxOffset) => {
                  const rowIndex = railStartIdx + idxOffset;
                  const isActive = p.unit_index === selectedUnitIndex;
                  const pAnchors = anchorsByPageMap[String(p.unit_index)] ?? [];
                  const hasAmber =
                    p.text_layer_corrupt ||
                    p.status_watermarks.length > 0 ||
                    pAnchors.some((a) => isAnchorAmberFlagged(a));
                  return (
                    <button
                      key={p.unit_index}
                      type="button"
                      onClick={() => scrollToPage(p.unit_index)}
                      style={{
                        position: "absolute",
                        top: `${rowIndex * PAGE_RAIL_ROW_H}px`,
                        left: "6px",
                        right: "6px",
                        height: `${PAGE_RAIL_ROW_H - 4}px`,
                        marginTop: "2px",
                        border: "none",
                        borderRadius: "8px",
                        background: isActive ? "rgba(0, 113, 227, 0.11)" : "transparent",
                        color: isActive ? "#0071E3" : "#1D1D1F",
                        fontWeight: isActive ? 600 : 500,
                        fontSize: "12.5px",
                        padding: "0 10px",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        cursor: "pointer",
                        textAlign: "left",
                      }}
                    >
                      <span class="ap-tabular">Page {p.unit_index}</span>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                        {hasAmber && (
                          <span
                            title="Page has optical or amber checks"
                            style={{
                              width: "6px",
                              height: "6px",
                              borderRadius: "50%",
                              background: "#F59E0B",
                              display: "inline-block",
                            }}
                          />
                        )}
                        <span
                          class="ap-tabular"
                          style={{ fontSize: "11px", color: isActive ? "#0071E3" : "#86868B" }}
                        >
                          {p.anchor_count}
                        </span>
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </aside>
        )}

        {/* Center Continuous Vertical 300-DPI Paper Stage */}
        <section
          ref={stageScrollRef}
          aria-label="Document pages"
          style={{
            flex: 1,
            minWidth: 0,
            overflow: "auto",
            overscrollBehavior: "contain",
            background: "#E8E8ED",
            padding: "20px 18px 36px",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: "18px", alignItems: "center" }}>
            {pages.map((p) => {
              const pAnchors = anchorsByPageMap[String(p.unit_index)] ?? [];
              const pDrawable = activeBitmapPool.peek(makeBitmapKey(p.unit_sha256));
              const geom = computePageGeometry({
                page: p,
                drawable: pDrawable,
                anchors: pAnchors,
                zoomMode,
                customScale,
                userRotationDeg,
                availStageW,
                availStageH,
              });
              return (
                <PageCanvasCard
                  key={p.unit_index}
                  page={p}
                  isActivePage={p.unit_index === selectedUnitIndex}
                  isMountedCanvas={mountedCanvasSet.has(p.unit_index)}
                  drawable={pDrawable}
                  pageError={pageErrorsBySha[p.unit_sha256] ?? null}
                  anchors={pAnchors}
                  filteredAnchors={filterPageAnchors(pAnchors)}
                  selectedAnchorId={selectedAnchor?.anchor_id ?? null}
                  hoveredAnchorId={hoveredAnchorId}
                  showOverlays={showOverlays}
                  signal5Overlays={signal5Overlays}
                  spotlightTarget={spotlight}
                  geometry={geom}
                  onRetryPage={(sha) => {
                    setRetryNonceBySha((prev) => ({ ...prev, [sha]: (prev[sha] ?? 0) + 1 }));
                  }}
                  onHoverAnchor={(anchorId, cursor) => {
                    setHoveredAnchorId(anchorId);
                    setCursorBps(cursor);
                  }}
                  onPickAnchor={(pickedPage, hit, clickedBps) => {
                    setSelectedUnitIndex(pickedPage.unit_index);
                    if (hit) {
                      setSelectedAnchorId(hit.anchor_id);
                      onSelectAnchor?.(hit, pickedPage, clickedBps);
                    }
                  }}
                  registerCardEl={(idx, el) => {
                    if (el) {
                      cardElsRef.current.set(idx, el);
                    } else {
                      cardElsRef.current.delete(idx);
                    }
                  }}
                />
              );
            })}
          </div>
        </section>

        {/* Draggable Split Divider (`280–620 px`) */}
        {showSplitterAndInspector && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize Inspector"
            data-testid="preview-split-divider"
            class={`ap-splitter ${isDraggingSplitter ? "dragging" : ""}`}
            onPointerDown={handleSplitterPointerDown}
          />
        )}

        {/* Right Apple Light Inspector */}
        {showSplitterAndInspector && (
          <aside
            data-testid="preview-inspector"
            aria-label="Inspector"
            style={{
              width: `${inspectorWidthPx}px`,
              flexShrink: 0,
              background: "#FFFFFF",
              overflowY: "auto",
              overscrollBehavior: "contain",
              padding: "14px 16px 24px",
              display: "flex",
              flexDirection: "column",
              gap: "12px",
            }}
          >
            {selectedAnchor && activePal ? (
              <>
                {/* 1. Selected Block Header */}
                <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "7px", flexWrap: "wrap" }}>
                      <span
                        style={{
                          width: "8px",
                          height: "8px",
                          borderRadius: "50%",
                          background: activePal.stroke,
                          flexShrink: 0,
                        }}
                      />
                      <span style={{ fontSize: "14px", fontWeight: 600, color: "#1D1D1F" }}>
                        {selectedAnchor.table_label || activePal.humanLabel}
                      </span>
                      {selectedAnchor.continuation_candidate && (
                        <span class="ap-pill ap-pill-blue" style={{ fontSize: "11px" }}>
                          ↪ Continuation
                        </span>
                      )}
                    </div>
                    <span
                      class={`ap-pill ap-tabular ${
                        isAnchorAmberFlagged(selectedAnchor) ? "ap-pill-amber" : "ap-pill-green"
                      }`}
                      style={{ fontSize: "11.5px" }}
                    >
                      {(selectedAnchor.optical_conf_bps / 100).toFixed(1)}%
                    </span>
                  </div>
                  <div style={{ fontSize: "12px", color: "#6E6E73" }}>
                    Page {activePage?.unit_index ?? 1} · {formatStructuralDescriptor(selectedAnchor)}
                    {hydratingPageIdx === activePage?.unit_index && " · Loading cells…"}
                  </div>
                </div>

                {/* 2. Amber Checks Alert (only when flagged) */}
                {isAnchorAmberFlagged(selectedAnchor) && (
                  <div
                    style={{
                      background: "#FFFBEB",
                      border: "1px solid rgba(217, 119, 6, 0.28)",
                      borderRadius: "10px",
                      padding: "10px 12px",
                      fontSize: "12px",
                      color: "#92400E",
                      display: "flex",
                      flexDirection: "column",
                      gap: "4px",
                    }}
                  >
                    <div style={{ fontWeight: 600, display: "flex", alignItems: "center", gap: "6px" }}>
                      <AlertIcon size={13} />
                      <span>Amber Checks</span>
                      <GlossarySup term="NEEDS_REVIEW" />
                    </div>
                    {selectedAnchor.amber_halo_spans && selectedAnchor.amber_halo_spans.length > 0 && (
                      <div style={{ lineHeight: 1.45 }}>
                        Flagged tokens:{" "}
                        {selectedAnchor.amber_halo_spans
                          .slice(0, 6)
                          .map((h) => `“${h.token_text}”`)
                          .join(", ")}
                      </div>
                    )}
                    {selectedAnchor.dual_witness_conflicts.length > 0 && (
                      <div style={{ lineHeight: 1.45 }}>
                        {selectedAnchor.dual_witness_conflicts.slice(0, 3).join(" · ")}
                      </div>
                    )}
                  </div>
                )}

                {/* 3. Smart-Collapsed Pixel Crop `<details>` */}
                <details
                  class="ap-details"
                  open={cropDetailsOpen}
                  onToggle={(e) => setCropDetailsOpen((e.currentTarget as HTMLDetailsElement).open)}
                  style={{ padding: "10px 12px" }}
                >
                  <summary style={{ fontSize: "12.5px" }}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                      <ChevronRightIcon size={13} class="ap-chevron" />
                      <span>300-DPI Pixel Crop</span>
                    </span>
                    <button
                      type="button"
                      class="ap-icon-btn"
                      style={{ minWidth: "24px", height: "24px", padding: 0 }}
                      title="Expand Pixel Crop"
                      onClick={(e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        setMaximizedModal("CROP");
                      }}
                    >
                      <MaximizeIcon size={13} />
                    </button>
                  </summary>
                  <div
                    style={{
                      marginTop: "10px",
                      background: "#F5F5F7",
                      borderRadius: "8px",
                      padding: "8px",
                      display: "flex",
                      justifyContent: "center",
                      overflow: "hidden",
                    }}
                  >
                    {activeDrawable ? (
                      <canvas
                        ref={loupeCanvasRef}
                        style={{
                          display: "block",
                          flexShrink: 0,
                          borderRadius: "4px",
                          boxShadow: "0 1px 4px rgba(0,0,0,0.08)",
                        }}
                      />
                    ) : (
                      <div style={{ fontSize: "12px", color: "#86868B", padding: "16px 0" }}>
                        Waiting for 300-DPI bitmap…
                      </div>
                    )}
                  </div>
                </details>

                {/* 4. Light Surface Extracted Content (`#FBFBFD`, zero dark blocks!) */}
                <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
                    <span style={{ fontSize: "12px", fontWeight: 600, color: "#6E6E73" }}>
                      Extracted Content
                    </span>
                    <div style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                      {selectedAnchor.cells && selectedAnchor.cells.length > 0 && (
                        <div class="ap-seg" style={{ padding: "2px" }}>
                          <button
                            type="button"
                            class={`ap-seg-btn ${tableViewMode === "HTML_SPANS" ? "active" : ""}`}
                            style={{ padding: "3px 8px", fontSize: "11px" }}
                            onClick={() => setTableViewMode("HTML_SPANS")}
                          >
                            Merged Table
                          </button>
                          <button
                            type="button"
                            class={`ap-seg-btn ${tableViewMode === "MARKDOWN" ? "active" : ""}`}
                            style={{ padding: "3px 8px", fontSize: "11px" }}
                            onClick={() => setTableViewMode("MARKDOWN")}
                          >
                            Markdown
                          </button>
                        </div>
                      )}
                      <button
                        type="button"
                        class="ap-icon-btn"
                        style={{ minWidth: "24px", height: "24px", padding: 0 }}
                        title="Expand Extracted Content"
                        onClick={() => setMaximizedModal("CONTENT")}
                      >
                        <MaximizeIcon size={13} />
                      </button>
                    </div>
                  </div>

                  {selectedAnchor.cells &&
                  selectedAnchor.cells.length > 0 &&
                  tableViewMode === "HTML_SPANS" ? (
                    <StructuredTablePreview
                      cells={selectedAnchor.cells}
                      rowCount={selectedAnchor.row_count}
                      colCount={selectedAnchor.col_count}
                    />
                  ) : (
                    <pre
                      style={{
                        margin: 0,
                        background: "#FBFBFD",
                        color: "#1D1D1F",
                        border: "1px solid rgba(0, 0, 0, 0.08)",
                        borderRadius: "10px",
                        padding: "10px 12px",
                        fontSize: "12px",
                        lineHeight: 1.5,
                        fontFamily: "var(--ap-mono)",
                        whiteSpace: "pre-wrap",
                        wordBreak: "break-word",
                        maxHeight: "340px",
                        overflowY: "auto",
                      }}
                    >
                      {selectedAnchor.markdown_preview || "(Visual schematic / no inline text)"}
                    </pre>
                  )}

                  {selectedAnchor.footnote_markers.length > 0 && (
                    <div style={{ display: "flex", gap: "5px", flexWrap: "wrap" }}>
                      {selectedAnchor.footnote_markers.map((m) => (
                        <span key={m} class="ap-pill ap-pill-neutral" style={{ fontSize: "11px" }}>
                          Note {m}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                {signal5Overlays &&
                  onConfirmAmberSelectionMark &&
                  activePage &&
                  signal5Overlays.some(
                    (ov) =>
                      ov.unit_index === activePage.unit_index &&
                      ov.modality === "AMBIGUOUS_PUA_CHECKBOX" &&
                      Boolean(ov.selection_mark_id)
                  ) && (
                    <div
                      data-testid="signal5-amber-pua-confirmations"
                      style={{
                        background: "#FFFBEB",
                        border: "1px solid rgba(217, 119, 6, 0.30)",
                        borderRadius: "10px",
                        padding: "10px 12px",
                        fontSize: "12px",
                        display: "flex",
                        flexDirection: "column",
                        gap: "8px",
                      }}
                    >
                      <strong style={{ color: "#92400E" }}>
                        Ambiguous Checkbox Marks (Confirm State)
                      </strong>
                      {signal5Overlays
                        .filter(
                          (ov) =>
                            ov.unit_index === activePage.unit_index &&
                            ov.modality === "AMBIGUOUS_PUA_CHECKBOX" &&
                            Boolean(ov.selection_mark_id)
                        )
                        .map((ov) => (
                          <div
                            key={ov.overlay_id}
                            style={{
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "space-between",
                              gap: "8px",
                            }}
                          >
                            <span style={{ color: "#424245" }}>{ov.label_text}</span>
                            <div style={{ display: "inline-flex", gap: "6px" }}>
                              <button
                                type="button"
                                class="ap-btn ap-btn-primary ap-btn-sm"
                                onClick={() =>
                                  ov.selection_mark_id &&
                                  onConfirmAmberSelectionMark(ov.selection_mark_id, "SELECTED")
                                }
                              >
                                Selected
                              </button>
                              <button
                                type="button"
                                class="ap-btn ap-btn-ghost ap-btn-sm"
                                onClick={() =>
                                  ov.selection_mark_id &&
                                  onConfirmAmberSelectionMark(ov.selection_mark_id, "UNSELECTED")
                                }
                              >
                                Unselected
                              </button>
                            </div>
                          </div>
                        ))}
                    </div>
                  )}
              </>
            ) : (
              <div
                style={{
                  padding: "18px 12px",
                  borderRadius: "10px",
                  background: "#FBFBFD",
                  border: "1px solid rgba(0,0,0,0.06)",
                  fontSize: "12.5px",
                  color: "#6E6E73",
                  textAlign: "center",
                }}
              >
                {hydratingPageIdx === activePage?.unit_index
                  ? `Loading blocks for Page ${activePage?.unit_index ?? 1}…`
                  : "No matching blocks on this page."}
              </div>
            )}

            {/* 5. Quiet Numbered Page Outline */}
            <div data-testid="preview-page-outline" style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  fontSize: "12px",
                  fontWeight: 600,
                  color: "#6E6E73",
                }}
              >
                <span>Page Outline</span>
                <span class="ap-tabular">{filteredAnchors.length}</span>
              </div>
              <div
                style={{
                  border: "1px solid rgba(0, 0, 0, 0.07)",
                  borderRadius: "10px",
                  overflow: "hidden",
                  background: "#FFFFFF",
                }}
              >
                {filteredAnchors.slice(0, visibleOutlineLimit).map((a, idx) => {
                  const isSel = selectedAnchor?.anchor_id === a.anchor_id;
                  const isAmb = isAnchorAmberFlagged(a);
                  const pal = anchorStrokePalette(a.anchor_kind, isAmb);
                  return (
                    <button
                      key={a.anchor_id}
                      type="button"
                      onClick={() => {
                        setSelectedAnchorId(a.anchor_id);
                        if (activePage) {
                          onSelectAnchor?.(a, activePage, {
                            xBps: Math.round((a.bbox_bps.x0_bps + a.bbox_bps.x1_bps) / 2),
                            yBps: Math.round((a.bbox_bps.y0_bps + a.bbox_bps.y1_bps) / 2),
                          });
                        }
                      }}
                      style={{
                        width: "100%",
                        textAlign: "left",
                        border: "none",
                        borderTop: idx > 0 ? "1px solid var(--ap-hairline)" : "none",
                        background: isSel ? "rgba(0, 113, 227, 0.08)" : "#FFFFFF",
                        padding: "8px 10px",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: "8px",
                        cursor: "pointer",
                      }}
                    >
                      <span
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "7px",
                          minWidth: 0,
                          overflow: "hidden",
                        }}
                      >
                        <span
                          class="ap-tabular"
                          style={{ fontSize: "11px", color: "#86868B", flexShrink: 0, width: "20px" }}
                        >
                          {String(idx + 1).padStart(2, "0")}
                        </span>
                        <span
                          style={{
                            width: "7px",
                            height: "7px",
                            borderRadius: "50%",
                            background: pal.stroke,
                            flexShrink: 0,
                          }}
                        />
                        <span
                          style={{
                            fontSize: "12px",
                            fontWeight: isSel ? 600 : 500,
                            color: isSel ? "#0071E3" : "#1D1D1F",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                            whiteSpace: "nowrap",
                          }}
                        >
                          {a.table_label || pal.humanLabel} · {formatStructuralDescriptor(a)}
                        </span>
                      </span>
                      <span
                        class="ap-tabular"
                        style={{ fontSize: "11px", color: isAmb ? "#B45309" : "#86868B", flexShrink: 0 }}
                      >
                        {(a.optical_conf_bps / 100).toFixed(0)}%
                      </span>
                    </button>
                  );
                })}
                {filteredAnchors.length > visibleOutlineLimit && (
                  <button
                    type="button"
                    onClick={() => setVisibleOutlineLimit(filteredAnchors.length)}
                    style={{
                      width: "100%",
                      border: "none",
                      borderTop: "1px solid var(--ap-hairline)",
                      background: "#FBFBFD",
                      color: "#0071E3",
                      padding: "8px",
                      fontSize: "12px",
                      fontWeight: 500,
                      cursor: "pointer",
                    }}
                  >
                    Show all {filteredAnchors.length} blocks
                  </button>
                )}
              </div>
            </div>

            {/* 6. Collapsed-by-Default Technical Provenance */}
            <details
              class="ap-details"
              data-testid="preview-technical-provenance"
              style={{ padding: "10px 12px" }}
            >
              <summary style={{ fontSize: "12.5px" }}>
                <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                  <ChevronRightIcon size={13} class="ap-chevron" />
                  <span>Technical Provenance</span>
                </span>
              </summary>
              <div
                style={{
                  marginTop: "10px",
                  display: "grid",
                  gap: "6px",
                  fontSize: "11.5px",
                  color: "#6E6E73",
                  fontFamily: "var(--ap-mono)",
                }}
              >
                {selectedAnchor && (
                  <div>
                    bbox=[{selectedAnchor.bbox_bps.x0_bps}, {selectedAnchor.bbox_bps.y0_bps},{" "}
                    {selectedAnchor.bbox_bps.x1_bps}, {selectedAnchor.bbox_bps.y1_bps}] bps · lexo=
                    {selectedAnchor.block_lexorank}
                  </div>
                )}
                {cursorBps && (
                  <div>
                    pointer=({cursorBps.xBps}, {cursorBps.yBps}) bps
                  </div>
                )}
                {activePage && (
                  <>
                    <div>
                      Anchor Coverage:{" "}
                      {activePage.word_coverage_bps !== undefined
                        ? `${(activePage.word_coverage_bps / 100).toFixed(1)}%`
                        : "100.0%"}
                    </div>
                    <div>signal={formatSignalShortBadge(activePage.triggered_signals)}</div>
                    <div title={activePage.unit_sha256}>
                      unit_sha256={activePage.unit_sha256.slice(0, 16)}…
                    </div>
                  </>
                )}
                {selectedAnchor && (
                  <div title={selectedAnchor.glyph_premise_sha256}>
                    premise_sha256={selectedAnchor.glyph_premise_sha256.slice(0, 16)}…
                  </div>
                )}
                <div>
                  Billed {manifest.formatted_billed_inr} · Saved {manifest.formatted_avoided_inr}
                </div>
                {retrievalStats && (
                  <div>
                    HTTP {retrievalStats.httpStatus} · {Math.round(retrievalStats.verifiedBytes / 1024)} KiB ·{" "}
                    {retrievalStats.clientRoundtripMs} ms
                  </div>
                )}
              </div>
            </details>
          </aside>
        )}
      </div>

      {/* Maximized Crop / Content Modal (z-index: 90, Esc closes) */}
      {maximizedModal !== "NONE" && selectedAnchor && (
        <div
          class="ap-sheet-backdrop"
          style={{ zIndex: 90 }}
          onClick={() => setMaximizedModal("NONE")}
        >
          <div
            role="dialog"
            aria-modal="true"
            class="ap-card"
            onClick={(e) => e.stopPropagation()}
            style={{
              width: "min(1240px, 94vw)",
              maxHeight: "90vh",
              overflow: "hidden",
              display: "flex",
              flexDirection: "column",
              boxShadow: "0 24px 64px rgba(0, 0, 0, 0.28)",
            }}
          >
            <div
              style={{
                padding: "12px 16px",
                borderBottom: "1px solid var(--ap-border)",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div style={{ fontSize: "14px", fontWeight: 600 }}>
                {maximizedModal === "CROP" ? "300-DPI Optical Crop" : "Extracted Content"} · Page{" "}
                {activePage?.unit_index ?? 1}
              </div>
              <button
                type="button"
                class="ap-icon-btn"
                onClick={() => setMaximizedModal("NONE")}
                aria-label="Close expanded view"
              >
                <CloseIcon size={14} />
              </button>
            </div>
            <div style={{ padding: "18px", overflow: "auto", background: "#F5F5F7" }}>
              {maximizedModal === "CROP" ? (
                <div style={{ display: "flex", justifyContent: "center" }}>
                  <canvas
                    ref={modalLoupeCanvasRef}
                    style={{ display: "block", borderRadius: "6px", background: "#FFFFFF" }}
                  />
                </div>
              ) : selectedAnchor.cells &&
                selectedAnchor.cells.length > 0 &&
                tableViewMode === "HTML_SPANS" ? (
                <StructuredTablePreview
                  cells={selectedAnchor.cells}
                  rowCount={selectedAnchor.row_count}
                  colCount={selectedAnchor.col_count}
                  expanded
                />
              ) : (
                <pre
                  style={{
                    margin: 0,
                    background: "#FFFFFF",
                    color: "#1D1D1F",
                    border: "1px solid rgba(0,0,0,0.08)",
                    borderRadius: "10px",
                    padding: "14px 16px",
                    fontFamily: "var(--ap-mono)",
                    fontSize: "13px",
                    lineHeight: 1.55,
                    whiteSpace: "pre-wrap",
                  }}
                >
                  {selectedAnchor.markdown_preview || "(No text)"}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Glossary Modal opens ABOVE Quick Look (z-index: 95) */}
      <GlossaryModal open={glossaryOpen} onClose={() => setGlossaryOpen(false)} />
    </div>
  );
}
