/**
 * Crisp Monochrome 14 px Inline SVG Icons (`AppleIcons.tsx` — μ M1-UI-2).
 * 100% CSP 'self', zero external icon CDNs, zero raw HTML injection (`FG-15`).
 */

interface IconProps {
  size?: number;
  class?: string;
}

export function LockIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <rect x="3.5" y="7" width="9" height="6.5" rx="1.6" />
      <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
    </svg>
  );
}

export function RefreshIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <path d="M13.2 8a5.2 5.2 0 1 1-1.35-3.5" />
      <path d="M13.5 2.75v2.75h-2.75" />
    </svg>
  );
}

export function HelpIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <circle cx="8" cy="8" r="6" />
      <path d="M6.3 6.2a1.8 1.8 0 0 1 3.4.7c0 1.2-1.7 1.5-1.7 2.4" />
      <circle cx="8" cy="11.5" r="0.6" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function ChevronRightIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <path d="M6 3.5L10.5 8L6 12.5" />
    </svg>
  );
}

export function SearchIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <circle cx="7.2" cy="7.2" r="4.7" />
      <path d="M10.8 10.8L13.7 13.7" />
    </svg>
  );
}

export function UploadIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <path d="M8 10.5V3" />
      <path d="M5 5.8L8 2.8L11 5.8" />
      <path d="M3 11.2v1.3A1.5 1.5 0 0 0 4.5 14h7a1.5 1.5 0 0 0 1.5-1.5v-1.3" />
    </svg>
  );
}

export function SidebarIcon({ size = 15, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <rect x="2" y="2.5" width="12" height="11" rx="2" />
      <path d="M5.75 2.5v11" />
    </svg>
  );
}

export function InspectorIcon({ size = 15, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <rect x="2" y="2.5" width="12" height="11" rx="2" />
      <path d="M10.25 2.5v11" />
    </svg>
  );
}

export function RotateIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <path d="M12.8 8.5a4.8 4.8 0 1 1-1.4-3.7" />
      <path d="M12.5 2.5v2.8H9.7" />
    </svg>
  );
}

export function LayersIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <path d="M8 2.4L13.5 5.4L8 8.4L2.5 5.4L8 2.4Z" />
      <path d="M2.5 8.4L8 11.4L13.5 8.4" />
      <path d="M2.5 11.1L8 14.1L13.5 11.1" />
    </svg>
  );
}

export function MoreIcon({ size = 15, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="currentColor" aria-hidden="true" class={cls}>
      <circle cx="3.5" cy="8" r="1.2" />
      <circle cx="8" cy="8" r="1.2" />
      <circle cx="12.5" cy="8" r="1.2" />
    </svg>
  );
}

export function CloseIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true" class={cls}>
      <path d="M4 4l8 8M12 4l-8 8" />
    </svg>
  );
}

export function CheckCircleIcon({ size = 15, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <circle cx="8" cy="8" r="6" />
      <path d="M5.4 8.2l1.8 1.8 3.5-3.7" />
    </svg>
  );
}

export function AlertIcon({ size = 15, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <circle cx="8" cy="8" r="6" />
      <path d="M8 5v3.5" />
      <circle cx="8" cy="11" r="0.65" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function ZoomInIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true" class={cls}>
      <path d="M8 3.5v9M3.5 8h9" />
    </svg>
  );
}

export function ZoomOutIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true" class={cls}>
      <path d="M3.5 8h9" />
    </svg>
  );
}

export function MaximizeIcon({ size = 14, class: cls }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={cls}>
      <path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5l-4.2 4.2M2.5 13.5l4.2-4.2" />
    </svg>
  );
}
