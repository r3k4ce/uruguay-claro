import type { ReactNode } from "react";

const ICON_PATHS = new Map<string, ReactNode>([
  [
    "home",
    <>
      <circle cx="9" cy="9" r="5" />
      <path d="m13 13 3.2 3.2" />
    </>,
  ],
  [
    "organismos",
    <path d="M3 16.5h14M4.5 16.5V9M8 16.5V9M12 16.5V9M15.5 16.5V9M2.5 9h15L10 3.5 2.5 9Z" />,
  ],
  [
    "proveedores",
    <>
      <rect x="3" y="4.5" width="14" height="12" rx="2" />
      <path d="M3 9h14M7.5 13h5" />
    </>,
  ],
  [
    "personas",
    <>
      <circle cx="10" cy="7" r="3" />
      <path d="M4.5 16.5a5.5 5.5 0 0 1 11 0" />
    </>,
  ],
  [
    "jutep",
    <>
      <path d="M6 3.5h8l2 2V16.5H4V3.5h2Z" />
      <path d="M7 9h6M7 12h4" />
    </>,
  ],
  [
    "asistente",
    <path d="M3.5 10a6.5 6.5 0 1 1 2.2 4.86L3 16.5l1.15-2.9A6.47 6.47 0 0 1 3.5 10Z" />,
  ],
  [
    "semana",
    <>
      <rect x="3" y="4.5" width="14" height="12.5" rx="2" />
      <path d="M3 8.5h14M7 2.8v3M13 2.8v3" />
    </>,
  ],
  [
    "calculadoras",
    <>
      <rect x="4" y="2.8" width="12" height="14.4" rx="2" />
      <path d="M7 6.5h6M7 10.5h1.5M11.5 10.5H13M7 13.8h1.5M11.5 13.8H13" />
    </>,
  ],
  [
    "leyes",
    <>
      <path d="M4.5 3.5h8.5a2 2 0 0 1 2 2v11h-9a2 2 0 0 0-1.5.68V3.5Z" />
      <path d="M4.5 15.5V16a1.5 1.5 0 0 0 1.5 1.5h9" />
      <path d="M8 7.5h4.5M8 10.5h4.5" />
    </>,
  ],
  [
    "digesto",
    <>
      <path d="M3.5 5.2A1.7 1.7 0 0 1 5.2 3.5h9.6a1.7 1.7 0 0 1 1.7 1.7v7.6a1.7 1.7 0 0 1-1.7 1.7H5.2a1.7 1.7 0 0 1-1.7-1.7V5.2Z" />
      <circle cx="9.2" cy="8.8" r="2.2" />
      <path d="m10.9 10.5 1.9 1.9" />
    </>,
  ],
  [
    "presupuesto",
    <>
      <path d="M3.5 16.5h13" />
      <rect x="5" y="10" width="2.4" height="6.5" rx="0.6" />
      <rect x="8.8" y="6.5" width="2.4" height="10" rx="0.6" />
      <rect x="12.6" y="4" width="2.4" height="12.5" rx="0.6" />
    </>,
  ],
  [
    "parlamento",
    <path d="M3 16.5h14M4.5 16.5V9M8 16.5V9M12 16.5V9M15.5 16.5V9M2.5 9h15L10 3.5 2.5 9Z" />,
  ],
  [
    "salarios",
    <>
      <rect x="3" y="6" width="14" height="10" rx="2" />
      <path d="M7 6V4.8A1.8 1.8 0 0 1 8.8 3h2.4A1.8 1.8 0 0 1 13 4.8V6M3 10.5h14" />
    </>,
  ],
  [
    "consumidor",
    <>
      <path d="M4.2 5.5h1.6l1.3 7.2a1.4 1.4 0 0 0 1.4 1.1h6.2a1.4 1.4 0 0 0 1.4-1.1l1-5.2H6.4" />
      <circle cx="9.2" cy="16.4" r="1" />
      <circle cx="14.5" cy="16.4" r="1" />
    </>,
  ],
  [
    "control",
    <>
      <path d="M10 2.8 16 5.2v4.6c0 3.7-2.5 6.4-6 7.5-3.5-1.1-6-3.8-6-7.5V5.2l6-2.4Z" />
      <path d="m7.5 10.2 1.8 1.8 3.4-3.6" />
    </>,
  ],
  [
    "jurisprudencia",
    <>
      <path d="M10 3.5v13M5.5 16.5h9M4.2 7h11.6" />
      <path d="m5.2 7-2 4.5a2 2 0 0 0 4 0l-2-4.5Zm9.6 0-2 4.5a2 2 0 0 0 4 0l-2-4.5Z" />
    </>,
  ],
  [
    "escritos",
    <>
      <path d="M5 3.5h7l3.5 3.5v9.5a1.5 1.5 0 0 1-1.5 1.5H5a1.5 1.5 0 0 1-1.5-1.5V5A1.5 1.5 0 0 1 5 3.5Z" />
      <path d="M7.5 10.5h5M7.5 13.5h3.5" />
    </>,
  ],
  [
    "servicios",
    <>
      <circle cx="10" cy="10" r="6.5" />
      <path d="M3.5 10h13M10 3.5c2 2.2 2 10.8 0 13M10 3.5c-2 2.2-2 10.8 0 13" />
    </>,
  ],
  [
    "catalogo",
    <>
      <ellipse cx="10" cy="5.5" rx="6" ry="2.5" />
      <path d="M4 5.5v4.5c0 1.38 2.69 2.5 6 2.5s6-1.12 6-2.5V5.5" />
      <path d="M4 10v4.5c0 1.38 2.69 2.5 6 2.5s6-1.12 6-2.5V10" />
    </>,
  ],
  [
    "fuentes",
    <>
      <circle cx="10" cy="10" r="6.8" />
      <path d="m7.2 10.2 1.9 1.9 3.8-4.1" />
    </>,
  ],
]);

export function NavIcon({ name, size = 17 }: { name: string; size?: number }) {
  const path = ICON_PATHS.get(name);
  if (!path) {
    return null;
  }
  return (
    <svg
      viewBox="0 0 20 20"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {path}
    </svg>
  );
}

export function StarterIcon({ kind }: { kind: "scales" | "bars" | "building" }) {
  if (kind === "scales") {
    return (
      <svg
        viewBox="0 0 20 20"
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M10 3v14M4 7h12M5.5 7 3.5 11.5a2 2 0 0 0 4 0L5.5 7ZM14.5 7l-2 4.5a2 2 0 0 0 4 0L14.5 7Z" />
      </svg>
    );
  }
  if (kind === "bars") {
    return (
      <svg
        viewBox="0 0 20 20"
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M4 15.5V9.5M10 15.5V4.5M16 15.5v-8" />
      </svg>
    );
  }
  return (
    <svg
      viewBox="0 0 20 20"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M3 16.5h14M4.5 16.5V9M8 16.5V9M12 16.5V9M15.5 16.5V9M2.5 9h15L10 3.5 2.5 9Z" />
    </svg>
  );
}

export function ComposerPlusIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      width="18"
      height="18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d="M10 4.5v11M4.5 10h11" />
    </svg>
  );
}

export function ScopeCheckIcon() {
  return (
    <svg
      className="scope-check"
      viewBox="0 0 16 16"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M3.5 8.5 6.5 11.5 12.5 4.5" />
    </svg>
  );
}

export function SubmitGlyphs() {
  return (
    <>
      <svg
        className="icon-send"
        viewBox="0 0 20 20"
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M10 15.5V4.5M5.5 9 10 4.5 14.5 9" />
      </svg>
      <svg className="icon-stop" viewBox="0 0 20 20" width="12" height="12" fill="currentColor" aria-hidden="true">
        <rect x="4.5" y="4.5" width="11" height="11" rx="2" />
      </svg>
    </>
  );
}

export function TraceCheckIcon() {
  return (
    <svg
      className="trace-check"
      viewBox="0 0 16 16"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M3.2 8.3 6.5 11.6 12.8 4.8" />
    </svg>
  );
}

export function SpeakerIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M2.5 6.2H5l3.3-2.7v9L5 9.8H2.5V6.2Z" />
      <path d="M10.7 5.7a3.2 3.2 0 0 1 0 4.6M12.6 4a5.6 5.6 0 0 1 0 8" />
    </svg>
  );
}

export function PauseIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="4" y="3" width="2.8" height="10" rx="0.8" />
      <rect x="9.2" y="3" width="2.8" height="10" rx="0.8" />
    </svg>
  );
}

export function PlayIcon() {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true">
      <path d="M4.2 3.1a.6.6 0 0 1 .9-.52l7.8 4.9a.6.6 0 0 1 0 1.04l-7.8 4.9a.6.6 0 0 1-.9-.52V3.1Z" />
    </svg>
  );
}

export function MicIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="7.5" y="3" width="5" height="8.5" rx="2.5" />
      <path d="M4.8 9.8a5.2 5.2 0 0 0 10.4 0M10 15v2.3" />
    </svg>
  );
}

export function CopyIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="5.5" y="5.5" width="8" height="8.5" rx="1.6" />
      <path d="M3.5 10.5v-7A1.5 1.5 0 0 1 5 2h6" />
    </svg>
  );
}

export function ShareIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M8 2.5v7.5M5.2 5.3 8 2.5l2.8 2.8" />
      <path d="M3 9.5v3A1.5 1.5 0 0 0 4.5 14h7a1.5 1.5 0 0 0 1.5-1.5v-3" />
    </svg>
  );
}

export function DownloadIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M8 2.5v7.5M5.2 7.2 8 10l2.8-2.8" />
      <path d="M3 11v1.5A1.5 1.5 0 0 0 4.5 14h7a1.5 1.5 0 0 0 1.5-1.5V11" />
    </svg>
  );
}

export function RewriteIcon({ detailed }: { detailed: boolean }) {
  if (detailed) {
    return (
      <svg
        viewBox="0 0 16 16"
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M2.5 5.2 8 2.5l5.5 2.7L8 7.9 2.5 5.2Z" />
        <path d="m2.5 8.2 5.5 2.7 5.5-2.7" />
        <path d="m2.5 11.2 5.5 2.7 5.5-2.7" />
      </svg>
    );
  }
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M3 4.5h10M3 8h7M3 11.5h4.5" />
    </svg>
  );
}

export function BookmarkIcon({ filled }: { filled: boolean }) {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4.2 2.5h7.6a.9.9 0 0 1 .9.9v10.3L8 11l-4.7 2.7V3.4a.9.9 0 0 1 .9-.9Z" />
    </svg>
  );
}

export function RegenIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M13 8a5 5 0 1 1-1.3-3.35" />
      <path d="M13 2.8v2.7h-2.7" />
    </svg>
  );
}

export function ThumbUpIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M5.2 7.2V13.5H3.1a.9.9 0 0 1-.9-.9V8.1a.9.9 0 0 1 .9-.9h2.1Zm0 0 2.5-4.4a1.1 1.1 0 0 1 2 .55v2.35h2.6a1.15 1.15 0 0 1 1.13 1.38l-.8 4.4A1.5 1.5 0 0 1 11.25 13.5H5.2" />
    </svg>
  );
}

export function ThumbDownIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M5.2 8.8V2.5H3.1a.9.9 0 0 0-.9.9v4.5a.9.9 0 0 0 .9.9h2.1Zm0 0 2.5 4.4a1.1 1.1 0 0 0 2-.55v-2.35h2.6a1.15 1.15 0 0 0 1.13-1.38l-.8-4.4A1.5 1.5 0 0 0 11.25 2.5H5.2" />
    </svg>
  );
}

export function PencilIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="13"
      height="13"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M11.6 2.4a1.4 1.4 0 0 1 2 2L5.2 12.8 2 13.6l.8-3.2 8.8-8Z" />
    </svg>
  );
}

export function WhatsAppIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      width="15"
      height="15"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M16.5 9.7a6.5 6.5 0 0 1-9.6 5.7L3.5 16.5l1.1-3.3A6.5 6.5 0 1 1 16.5 9.7Z" />
    </svg>
  );
}

export function PrintIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      width="15"
      height="15"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M6 7V3.5h8V7M6 14H4a1.5 1.5 0 0 1-1.5-1.5v-4A1.5 1.5 0 0 1 4 7h12a1.5 1.5 0 0 1 1.5 1.5v4A1.5 1.5 0 0 1 16 14h-2" />
      <rect x="6" y="11.5" width="8" height="5" rx="0.8" />
    </svg>
  );
}

export function TraceChevronIcon() {
  return (
    <svg
      className="trace-swap-chevron"
      viewBox="0 0 16 16"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m4 6 4 4 4-4" />
    </svg>
  );
}
