// Custom inline SVG icons for SideEffect Radar v2 (no icon libraries, no emojis).

export function IconBrand({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <rect x="11" y="3" width="6" height="22" rx="3" fill="#ED8B3E" />
      <rect x="3" y="11" width="22" height="6" rx="3" fill="#85B46A" />
      <circle cx="14" cy="14" r="3" fill="#FFFFFF" />
    </svg>
  );
}

export function IconDashboard({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="2" />
    </svg>
  );
}

export function IconReport({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="5" y="4" width="14" height="17" rx="2.5" />
      <path d="M9 4.5h6V3a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v1.5Z" />
      <path d="M12 10v6M9 13h6" />
    </svg>
  );
}

export function IconAlert({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3.5a6.5 6.5 0 0 0-6.5 6.5v3.5l-1.8 2.6a1 1 0 0 0 .8 1.6h15a1 1 0 0 0 .8-1.6L18.5 13.5V10A6.5 6.5 0 0 0 12 3.5Z" />
      <path d="M9.8 18a2.2 2.2 0 0 0 4.4 0" />
    </svg>
  );
}

export function IconWarning({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10.4 4.3 2.8 17.5A1.8 1.8 0 0 0 4.4 20h15.2a1.8 1.8 0 0 0 1.6-2.5L13.6 4.3a1.8 1.8 0 0 0-3.2 0Z" />
      <path d="M12 9.5v4.2" />
      <circle cx="12" cy="16.8" r="0.8" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function IconAbout({ size = 20 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 11v5" />
      <circle cx="12" cy="7.8" r="0.9" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function IconCalendar({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3.5" y="5" width="17" height="15.5" rx="2.5" />
      <path d="M8 3v4M16 3v4M3.5 9.5h17" />
    </svg>
  );
}

export function IconClock({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5v4.8l3.2 1.8" />
    </svg>
  );
}

export function IconPill({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="8.2" width="18" height="7.6" rx="3.8" transform="rotate(-38 12 12)" />
      <path d="m9.5 9.5 5 5" />
    </svg>
  );
}

export function IconChevronLeft({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m15 6-6 6 6 6" />
    </svg>
  );
}

export function IconChevronRight({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m9 6 6 6-6 6" />
    </svg>
  );
}

export function IconArrowRight({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12h14m-5-5 5 5-5 5" />
    </svg>
  );
}

export function IconShield({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3.2 5 6v5.7c0 4.5 3 8.1 7 9.1 4-1 7-4.6 7-9.1V6l-7-2.8Z" />
      <path d="m9.2 12.1 2 2 3.8-4" />
    </svg>
  );
}

export function IconCheck({ size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m5 12.5 4.2 4.2L19 7" />
    </svg>
  );
}

export function IconRefresh({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 11a8 8 0 1 0 2 5.3" />
      <path d="M20 5v6h-6" />
    </svg>
  );
}

export function IconQr({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3.5" y="3.5" width="6.5" height="6.5" rx="1" />
      <rect x="14" y="3.5" width="6.5" height="6.5" rx="1" />
      <rect x="3.5" y="14" width="6.5" height="6.5" rx="1" />
      <path d="M14 14h2.5v2.5H14zM18 14h2.5v2.5H18zM14 18h6.5v2.5H14z" />
    </svg>
  );
}

export function IconClose({ size = 14 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 6l12 12M18 6 6 18" />
    </svg>
  );
}

// Original minimal geometric radar/capsule illustration for the welcome column
export function RadarIllustration() {
  return (
    <svg viewBox="0 0 220 170" fill="none" className="radar-illustration" aria-hidden="true">
      <circle cx="110" cy="86" r="68" fill="#FFFFFF" fillOpacity="0.55" />
      <circle cx="110" cy="86" r="50" stroke="#A7C998" strokeWidth="1.5" strokeDasharray="4 4" />
      <circle cx="110" cy="86" r="32" stroke="#85B46A" strokeWidth="1.5" />
      <line x1="110" y1="86" x2="146" y2="54" stroke="#85B46A" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="110" cy="86" r="6" fill="#17221C" />
      <circle cx="146" cy="54" r="5" fill="#ED8B3E" />
      <circle cx="146" cy="54" r="10" fill="#ED8B3E" fillOpacity="0.22" />
      {/* Mini floating card left */}
      <g transform="translate(18, 96)">
        <rect width="74" height="44" rx="10" fill="#FFFFFF" />
        <rect x="10" y="12" width="32" height="6" rx="3" fill="#DCE9DC" />
        <rect x="10" y="24" width="52" height="5" rx="2.5" fill="#EFF4F0" />
        <rect x="10" y="33" width="38" height="4" rx="2" fill="#EFF4F0" />
        <circle cx="56" cy="15" r="5" fill="#85B46A" />
      </g>
      {/* Mini floating bar card right */}
      <g transform="translate(132, 102)">
        <rect width="70" height="46" rx="10" fill="#FFFFFF" />
        <rect x="12" y="24" width="8" height="12" rx="3" fill="#DCE9DC" />
        <rect x="25" y="16" width="8" height="20" rx="3" fill="#B6D3A5" />
        <rect x="38" y="12" width="8" height="24" rx="3" fill="#ED8B3E" />
        <rect x="51" y="20" width="8" height="16" rx="3" fill="#85B46A" />
      </g>
      {/* Stylized capsule */}
      <g transform="translate(30, 32) rotate(-28)">
        <rect width="42" height="16" rx="8" fill="#85B46A" />
        <path d="M21 0h13a8 8 0 0 1 0 16H21V0Z" fill="#FFFFFF" />
      </g>
    </svg>
  );
}
