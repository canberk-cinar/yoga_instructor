import { useId, useState } from "react";

/**
 * Two single-series charts (dataviz rules: one hue, thin marks, recessive grid, no legend for one
 * series, hover + keyboard tooltip, and a table for screen readers). Values are formatted by the caller.
 */
interface Point {
  label: string;
  value: number;
  display: string;
}

const H = 180;
const PAD = { top: 16, right: 12, bottom: 28, left: 12 };

function Tooltip({ x, y, text }: { x: number; y: number; text: string }) {
  return (
    <g pointerEvents="none" transform={`translate(${x}, ${Math.max(18, y - 10)})`}>
      <rect x={-56} y={-22} width={112} height={22} rx={6} fill="var(--color-inverse)" />
      <text x={0} y={-7} textAnchor="middle" fontSize={12} fontWeight={600} fill="var(--color-on-inverse)">
        {text}
      </text>
    </g>
  );
}

function DataTable({ caption, points }: { caption: string; points: Point[] }) {
  return (
    <table className="visually-hidden">
      <caption>{caption}</caption>
      <tbody>
        {points.map((p) => (
          <tr key={p.label}>
            <th scope="row">{p.label}</th>
            <td>{p.display}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function BarChart({ title, points, width = 560 }: { title: string; points: Point[]; width?: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const id = useId();
  const max = Math.max(1, ...points.map((p) => p.value));
  const innerW = width - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const slot = innerW / Math.max(1, points.length);
  const barW = Math.min(36, slot * 0.6);
  return (
    <figure style={{ margin: 0 }}>
      <svg
        viewBox={`0 0 ${width} ${H}`}
        width="100%"
        role="img"
        aria-labelledby={`${id}-t`}
        style={{ overflow: "visible" }}
      >
        <title id={`${id}-t`}>{title}</title>
        {[0.5, 1].map((f) => (
          <line
            key={f}
            x1={PAD.left}
            x2={width - PAD.right}
            y1={PAD.top + innerH * (1 - f)}
            y2={PAD.top + innerH * (1 - f)}
            stroke="var(--color-line)"
            strokeWidth={1}
          />
        ))}
        <line
          x1={PAD.left}
          x2={width - PAD.right}
          y1={PAD.top + innerH}
          y2={PAD.top + innerH}
          stroke="var(--color-line-input)"
          strokeWidth={1}
        />
        {points.map((p, i) => {
          const h = (p.value / max) * innerH;
          const x = PAD.left + slot * i + (slot - barW) / 2;
          const y = PAD.top + innerH - h;
          const last = i === points.length - 1;
          return (
            <g
              key={p.label}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              tabIndex={0}
              aria-label={`${p.label}: ${p.display}`}
            >
              <rect x={PAD.left + slot * i} y={PAD.top} width={slot} height={innerH} fill="transparent" />
              {h > 0 && (
                <path
                  d={`M${x},${y + innerH - (innerH - h)} V${y + Math.min(4, h)} Q${x},${y} ${x + Math.min(4, barW / 2)},${y} H${x + barW - Math.min(4, barW / 2)} Q${x + barW},${y} ${x + barW},${y + Math.min(4, h)} V${PAD.top + innerH} Z`}
                  fill="var(--color-brand)"
                  opacity={last || hover === i ? 1 : 0.55}
                />
              )}
              <text
                x={PAD.left + slot * i + slot / 2}
                y={H - 8}
                textAnchor="middle"
                fontSize={11}
                fill="var(--color-text-secondary)"
              >
                {p.label}
              </text>
            </g>
          );
        })}
        {hover !== null && points[hover] && (
          <Tooltip
            x={PAD.left + slot * hover + slot / 2}
            y={PAD.top + innerH - (points[hover]!.value / max) * innerH}
            text={points[hover]!.display}
          />
        )}
      </svg>
      <DataTable caption={title} points={points} />
    </figure>
  );
}

export function LineChart({
  title,
  points,
  width = 560,
}: {
  title: string;
  points: Point[];
  width?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const id = useId();
  if (!points.length) return null;
  const vals = points.map((p) => p.value);
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const span = hi - lo || 1;
  const innerW = width - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (points.length === 1 ? innerW / 2 : (i / (points.length - 1)) * innerW);
  const y = (v: number) => PAD.top + (1 - (v - lo + span * 0.1) / (span * 1.2)) * innerH;
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.value)}`).join(" ");
  return (
    <figure style={{ margin: 0 }}>
      <svg
        viewBox={`0 0 ${width} ${H}`}
        width="100%"
        role="img"
        aria-labelledby={`${id}-t`}
        style={{ overflow: "visible" }}
      >
        <title id={`${id}-t`}>{title}</title>
        <line
          x1={PAD.left}
          x2={width - PAD.right}
          y1={PAD.top + innerH}
          y2={PAD.top + innerH}
          stroke="var(--color-line-input)"
          strokeWidth={1}
        />
        <path
          d={d}
          fill="none"
          stroke="var(--color-brand)"
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {points.map((p, i) => (
          <g
            key={`${p.label}-${i}`}
            tabIndex={0}
            aria-label={`${p.label}: ${p.display}`}
            onMouseEnter={() => setHover(i)}
            onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(i)}
            onBlur={() => setHover(null)}
          >
            <circle cx={x(i)} cy={y(p.value)} r={14} fill="transparent" />
            <circle
              cx={x(i)}
              cy={y(p.value)}
              r={hover === i || i === points.length - 1 ? 5 : 4}
              fill="var(--color-brand)"
              stroke="var(--color-card)"
              strokeWidth={2}
            />
          </g>
        ))}
        <text x={PAD.left} y={H - 8} fontSize={11} fill="var(--color-text-secondary)">
          {points[0]!.label}
        </text>
        <text
          x={width - PAD.right}
          y={H - 8}
          fontSize={11}
          textAnchor="end"
          fill="var(--color-text-secondary)"
        >
          {points.at(-1)!.label}
        </text>
        {hover !== null && points[hover] && (
          <Tooltip
            x={x(hover)}
            y={y(points[hover]!.value)}
            text={`${points[hover]!.label} · ${points[hover]!.display}`}
          />
        )}
      </svg>
      <DataTable caption={title} points={points} />
    </figure>
  );
}
