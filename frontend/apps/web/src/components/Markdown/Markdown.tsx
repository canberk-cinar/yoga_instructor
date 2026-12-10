import { Fragment, type ReactNode } from "react";

/**
 * The small Markdown subset the coach replies use: paragraphs, "- " lists, **bold** and [n]
 * citation markers. Rendered as React elements (never innerHTML), so model output cannot inject HTML.
 */
export function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  let para: string[] = [];
  const flushList = () => {
    if (list.length)
      blocks.push(
        <ul key={`u${blocks.length}`}>
          {list.map((l, i) => (
            <li key={i}>{inline(l)}</li>
          ))}
        </ul>,
      );
    list = [];
  };
  const flushPara = () => {
    // Lines stay lines (the source list is one reference per line).
    if (para.length)
      blocks.push(
        <p key={`p${blocks.length}`}>
          {para.map((l, i) => (
            <Fragment key={i}>
              {i > 0 && <br />}
              {inline(l)}
            </Fragment>
          ))}
        </p>,
      );
    para = [];
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (line.startsWith("- ")) {
      flushPara();
      list.push(line.slice(2));
    } else if (!line) {
      flushList();
      flushPara();
    } else {
      flushList();
      para.push(line);
    }
  }
  flushList();
  flushPara();
  return <div className="markdown">{blocks}</div>;
}

function inline(s: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|\[\d+\])/g).map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (/^\[\d+\]$/.test(part))
      return (
        <sup key={i} style={{ fontWeight: 600, color: "var(--color-brand-text)" }}>
          {part}
        </sup>
      );
    return <Fragment key={i}>{part}</Fragment>;
  });
}
