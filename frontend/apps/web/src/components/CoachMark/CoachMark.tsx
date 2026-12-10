import type { CoachSlug } from "@forma/shared/tokens";

const ink = "var(--color-text)";

/** The coaches' marks, drawn as in the design's CoachMark component. Human trainers get initials. */
export function CoachMark({
  who,
  size = 64,
  initials,
  label,
}: {
  who: CoachSlug | "human";
  size?: number;
  initials?: string;
  label?: string;
}) {
  if (who === "human") {
    return (
      <span
        role="img"
        aria-label={label ?? initials}
        style={{
          width: size,
          height: size,
          flexShrink: 0,
          borderRadius: 999,
          background: "var(--color-subtle)",
          display: "grid",
          placeItems: "center",
          fontWeight: 600,
          fontSize: Math.round(size * 0.34),
        }}
      >
        {initials}
      </span>
    );
  }
  const name = label ?? who[0]!.toUpperCase() + who.slice(1);
  return (
    <svg
      viewBox="0 0 100 100"
      width={size}
      height={size}
      role="img"
      aria-label={name}
      style={{ flexShrink: 0 }}
    >
      {who === "atlas" && (
        <>
          <circle cx="50" cy="50" r="50" fill="var(--mark-atlas-face)" />
          <circle cx="36" cy="46" r="5.5" fill="#fff" />
          <circle cx="64" cy="46" r="5.5" fill="#fff" />
          <path
            d="M35 62 Q50 76 65 62"
            fill="none"
            strokeWidth="5.5"
            strokeLinecap="round"
            stroke="var(--mark-atlas-smile)"
          />
        </>
      )}
      {who === "lina" && (
        <>
          <path d="M0 50 A50 50 0 0 1 100 50 V82 Q100 100 82 100 H18 Q0 100 0 82 Z" fill="var(--mark-lina)" />
          {["M28 48 Q35 41 42 48", "M58 48 Q65 41 72 48", "M39 65 Q50 72 61 65"].map((d) => (
            <path key={d} d={d} fill="none" strokeWidth="5" strokeLinecap="round" stroke={ink} />
          ))}
        </>
      )}
      {who === "tempo" && (
        <>
          <rect
            x="6"
            y="6"
            width="88"
            height="88"
            rx="30"
            transform="rotate(14 50 50)"
            fill="var(--mark-tempo)"
          />
          <circle cx="37" cy="45" r="5.5" fill={ink} />
          <circle cx="63" cy="45" r="5.5" fill={ink} />
          <path d="M34 60 Q50 80 66 60 Z" fill={ink} />
        </>
      )}
      {who === "nova" && (
        <>
          {[
            [30, 30],
            [70, 30],
            [30, 70],
            [70, 70],
          ].map(([cx, cy]) => (
            <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r="30" fill="var(--mark-nova)" />
          ))}
          <rect x="20" y="20" width="60" height="60" fill="var(--mark-nova)" />
          <circle cx="38" cy="46" r="5" fill={ink} />
          <circle cx="62" cy="46" r="5" fill={ink} />
          <path d="M38 62 Q50 70 62 62" fill="none" strokeWidth="5" strokeLinecap="round" stroke={ink} />
        </>
      )}
    </svg>
  );
}
