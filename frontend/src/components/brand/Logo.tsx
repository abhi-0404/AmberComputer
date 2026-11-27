// Amber Computer mark: three connected nodes forming an "A" -
// a workflow that flows from one step to the next.
export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" className="fill-card" />
      <g stroke="#F59E0B" strokeWidth="2" strokeLinecap="round">
        <path d="M9 22 16 9l7 13M11.5 17.5h9" fill="none" />
      </g>
      <circle cx="16" cy="9" r="2.6" fill="#F59E0B" />
      <circle cx="9" cy="22" r="2.6" fill="#A78BFA" />
      <circle cx="23" cy="22" r="2.6" fill="#F59E0B" />
    </svg>
  );
}

export function Logo({ collapsed = false }: { collapsed?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark />
      {!collapsed && (
        <span className="text-[13px] font-semibold leading-tight tracking-[0.14em] text-ink">
          AMBER
          <br />
          <span className="text-muted">COMPUTER</span>
        </span>
      )}
    </div>
  );
}
