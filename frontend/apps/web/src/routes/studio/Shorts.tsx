import { type Schemas, unwrap } from "@forma/shared/api";
import { defaultRange, SHORTS_MAX_BYTES } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Tag } from "../../components/Chip/Chip";
import { Field } from "../../components/Field/Field";
import { Checkbox, Segmented } from "../../components/Form/Form";
import { useToast } from "../../components/Toast/Toast";
import { api, apiUrl, baseUrl } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { uploadWithProgress } from "../../lib/upload";
import { errorText } from "../auth/AuthLayout";

type Source = Schemas["SourceOut"];
type Clip = Schemas["ClipOut"];
type Range = { start: number; end: number; title: string };
const busy = (s: string) => s === "uploaded" || s === "analyzing" || s === "queued" || s === "rendering";
const sec = (n: number) => `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, "0")}`;
const muted = { fontSize: 13, color: "var(--color-text-secondary)" } as const;
const inputStyle = { height: 40, borderRadius: 10, padding: "0 10px", font: "inherit" } as const;

/** Design: ShortsStudio / WebTrainerShorts. Source → highlights → edit, with member consent. */
export function Shorts() {
  const t = useT();
  const s = t.studio.shorts;
  const sources = useQuery({
    queryKey: ["shorts-sources"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/shorts/sources")),
    refetchInterval: (q) => (q.state.data?.some((x) => busy(x.status)) ? 3000 : false),
  });
  const [picked, setPicked] = useState<string | null>(null);
  const [range, setRange] = useState<Range | null>(null);
  const source = sources.data?.find((x) => x.source_id === picked) ?? null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
          gap: 16,
          alignItems: "start",
        }}
      >
        <Card as="section" aria-labelledby="sh-src">
          <h2 id="sh-src" style={{ fontSize: 20 }}>
            {s.source}
          </h2>
          <span style={muted}>{s.sourceLead}</span>
          <Upload
            onDone={(id) => {
              setPicked(id);
              setRange(null);
            }}
          />
          {!sources.data?.length ? (
            <span style={muted}>{s.noSources}</span>
          ) : (
            <ul
              style={{
                margin: 0,
                padding: 0,
                listStyle: "none",
                display: "flex",
                flexDirection: "column",
                gap: 6,
              }}
            >
              {sources.data.map((v) => (
                <li key={v.source_id}>
                  <button
                    type="button"
                    aria-pressed={picked === v.source_id}
                    disabled={v.status !== "ready"}
                    onClick={() => {
                      setPicked(v.source_id);
                      // Nothing suggested: open the editor on the first seconds instead.
                      setRange(v.highlights.length ? null : defaultRange(v));
                    }}
                    style={{
                      all: "unset",
                      boxSizing: "border-box",
                      width: "100%",
                      cursor: v.status === "ready" ? "pointer" : "default",
                      padding: "10px 12px",
                      borderRadius: 12,
                      border: `1px solid ${picked === v.source_id ? "var(--color-brand)" : "var(--color-line)"}`,
                      display: "flex",
                      gap: 8,
                      alignItems: "center",
                    }}
                  >
                    <span style={{ flex: 1, minWidth: 0 }}>
                      <strong
                        style={{
                          fontWeight: 600,
                          display: "block",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {v.title}
                      </strong>
                      <span style={muted}>
                        {v.duration_s ? sec(v.duration_s) : `${Math.round(v.size_bytes / 1048576)} MB`}
                      </span>
                    </span>
                    <Tag
                      tone={
                        v.status === "ready"
                          ? "brand"
                          : v.status === "failed" || v.status === "expired"
                            ? "warning"
                            : undefined
                      }
                    >
                      {s[`status_${v.status as "ready"}`]}
                    </Tag>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{s.rawNote}</span>
        </Card>
        <Card as="section" aria-labelledby="sh-hl">
          <h2 id="sh-hl" style={{ fontSize: 20 }}>
            {s.highlights}
          </h2>
          <span style={muted}>{s.highlightsLead}</span>
          {!source ? (
            <span style={muted}>{s.pickSource}</span>
          ) : !source.highlights.length ? (
            <span style={muted}>{s.noHighlights}</span>
          ) : (
            <ul
              style={{
                margin: 0,
                padding: 0,
                listStyle: "none",
                display: "flex",
                flexDirection: "column",
                gap: 6,
              }}
            >
              {source.highlights.map((h, i) => {
                const on = range?.start === h.start && range.end === h.end;
                return (
                  <li key={i}>
                    <button
                      type="button"
                      aria-pressed={on}
                      onClick={() =>
                        setRange({ start: h.start, end: h.end, title: `${source.title} · ${i + 1}` })
                      }
                      style={{
                        all: "unset",
                        boxSizing: "border-box",
                        width: "100%",
                        cursor: "pointer",
                        padding: "10px 12px",
                        borderRadius: 12,
                        border: `1px solid ${on ? "var(--color-brand)" : "var(--color-line)"}`,
                        display: "flex",
                        flexDirection: "column",
                        gap: 4,
                      }}
                    >
                      <span style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                        <strong style={{ fontWeight: 600 }}>
                          {sec(h.start)} – {sec(h.end)}
                        </strong>
                        <Tag tone="brand">{fill(s.score, { n: h.score })}</Tag>
                      </span>
                      <span style={muted}>{s[`reason_${h.reason}`]}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
        <Card as="section" aria-labelledby="sh-ed">
          <h2 id="sh-ed" style={{ fontSize: 20 }}>
            {s.edit}
          </h2>
          {source && range ? (
            <Editor key={`${source.source_id}-${range.start}-${range.end}`} source={source} initial={range} />
          ) : (
            <span style={muted}>{s.editLead}</span>
          )}
        </Card>
      </div>
      <Clips />
    </div>
  );
}

function Upload({ onDone }: { onDone: (id: string) => void }) {
  const t = useT();
  const s = t.studio.shorts;
  const toast = useToast();
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [pct, setPct] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function send() {
    if (!file) return;
    if (file.size > SHORTS_MAX_BYTES) {
      setError(s.tooBig);
      return;
    }
    setError(null);
    setPct(0);
    const form = new FormData();
    form.append("title", title.trim());
    form.append("file", file);
    try {
      const row = await uploadWithProgress<Source>(`${baseUrl}/api/v1/trainer/shorts/sources`, form, setPct);
      toast(s.status_uploaded);
      setFile(null);
      setTitle("");
      await qc.invalidateQueries({ queryKey: ["shorts-sources"] });
      onDone(row.source_id);
    } catch (err) {
      setError(
        errorText(err, (err as { status?: number }).status === 503 ? s.unavailable : t.states.errorBody),
      );
    } finally {
      setPct(null);
    }
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <span style={{ fontSize: 13, fontWeight: 600 }}>{s.pick}</span>
        <input
          type="file"
          accept="video/mp4,video/quicktime,video/webm"
          onChange={(e) => {
            const f = e.target.files?.[0] ?? null;
            setFile(f);
            if (f && !title) setTitle(f.name.replace(/\.[^.]+$/, "").slice(0, 120));
          }}
        />
      </label>
      <Field label={s.videoTitle} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} />
      {pct !== null && (
        <div
          role="progressbar"
          aria-valuenow={pct}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={fill(s.uploading, { pct })}
          style={{ height: 8, borderRadius: 999, background: "var(--color-line)" }}
        >
          <div
            style={{ width: `${pct}%`, height: "100%", borderRadius: 999, background: "var(--color-brand)" }}
          />
        </div>
      )}
      {error && <div role="alert">{error}</div>}
      <div>
        <Button
          loading={pct !== null}
          disabled={!file || title.trim().length < 2}
          onClick={() => void send()}
        >
          {s.upload}
        </Button>
      </div>
    </div>
  );
}

function Editor({ source, initial }: { source: Source; initial: Range }) {
  const t = useT();
  const s = t.studio.shorts;
  const toast = useToast();
  const qc = useQueryClient();
  const video = useRef<HTMLVideoElement>(null);
  const [start, setStart] = useState(initial.start);
  const [end, setEnd] = useState(initial.end);
  const [title, setTitle] = useState(initial.title.slice(0, 120));
  const [hook, setHook] = useState("");
  const [caption, setCaption] = useState("");
  const [style, setStyle] = useState<"bold" | "minimal" | "none">("bold");
  const [audio, setAudio] = useState<"original" | "muted">("original");
  const [solo, setSolo] = useState(true);
  const [members, setMembers] = useState<string[]>([]);
  const [busyNow, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const students = useQuery({
    queryKey: ["shorts-students"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/shorts/students")),
  });
  const duration = source.duration_s ?? 0;
  const len = Math.round(end - start);
  const ok =
    len >= 10 &&
    len <= 60 &&
    end <= duration + 0.5 &&
    title.trim().length >= 2 &&
    (solo || members.length > 0);

  useEffect(() => {
    const v = video.current;
    if (!v) return;
    const loop = () => {
      if (v.currentTime >= end || v.currentTime < start - 0.5) v.currentTime = start;
    };
    v.addEventListener("timeupdate", loop);
    return () => v.removeEventListener("timeupdate", loop);
  }, [start, end]);

  async function create() {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/shorts/sources/{source_id}/clips", {
          params: { path: { source_id: source.source_id } },
          body: {
            title: title.trim(),
            start_s: start,
            end_s: end,
            hook: hook.trim(),
            caption: caption.trim(),
            style,
            audio,
            solo,
            member_ids: solo ? [] : members,
          },
        }),
      );
      toast(s.created);
      await qc.invalidateQueries({ queryKey: ["shorts-clips"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }
  const num = (label: string, value: number, set: (n: number) => void) => (
    <label style={{ display: "flex", flexDirection: "column", gap: 4, flex: 1, minWidth: 0 }}>
      <span style={{ fontSize: 13, fontWeight: 600 }}>{label}</span>
      <input
        type="number"
        min={0}
        max={Math.floor(duration)}
        step={1}
        value={value}
        onChange={(e) => set(Math.max(0, Number(e.target.value) || 0))}
        style={{
          ...inputStyle,
          border: "1px solid var(--color-line-input)",
          background: "var(--color-card)",
          color: "inherit",
        }}
      />
    </label>
  );
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {source.preview_url && (
        <div
          style={{
            position: "relative",
            width: "100%",
            maxWidth: 240,
            aspectRatio: "9 / 16",
            alignSelf: "center",
            borderRadius: 16,
            overflow: "hidden",
            background: "#000",
          }}
        >
          <video
            ref={video}
            src={`${apiUrl(source.preview_url)}#t=${start}`}
            controls
            muted
            playsInline
            preload="metadata"
            aria-label={title}
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
          {hook && style !== "none" && (
            <span
              aria-hidden="true"
              style={{
                position: "absolute",
                top: "10%",
                left: 8,
                right: 8,
                textAlign: "center",
                color: "#fff",
                fontWeight: 600,
                fontSize: 15,
                background: style === "bold" ? "rgba(0,0,0,.45)" : "none",
                borderRadius: 8,
                padding: 4,
              }}
            >
              {hook}
            </span>
          )}
          {caption && style !== "none" && (
            <span
              aria-hidden="true"
              style={{
                position: "absolute",
                bottom: "18%",
                left: 8,
                right: 8,
                textAlign: "center",
                color: "#fff",
                fontSize: 13,
                background: style === "bold" ? "rgba(0,0,0,.45)" : "none",
                borderRadius: 8,
                padding: 4,
              }}
            >
              {caption}
            </span>
          )}
        </div>
      )}
      <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
        {num(s.start, start, setStart)}
        {num(s.end, end, setEnd)}
        <Tag tone={len >= 10 && len <= 60 ? "brand" : "warning"}>{fill(s.length, { n: len })}</Tag>
      </div>
      <Field label={s.clipTitle} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} />
      <Field label={s.hook} value={hook} maxLength={80} onChange={(e) => setHook(e.target.value)} />
      <Field label={s.caption} value={caption} maxLength={120} onChange={(e) => setCaption(e.target.value)} />
      <Segmented
        label={s.style}
        value={style}
        onChange={setStyle}
        options={[
          ["bold", s.style_bold],
          ["minimal", s.style_minimal],
          ["none", s.style_none],
        ]}
      />
      <Segmented
        label={s.audio}
        value={audio}
        onChange={setAudio}
        options={[
          ["original", s.audio_original],
          ["muted", s.audio_muted],
        ]}
      />
      <fieldset
        style={{
          border: "1px solid var(--color-line)",
          borderRadius: 12,
          padding: 12,
          margin: 0,
          display: "flex",
          flexDirection: "column",
          gap: 6,
        }}
      >
        <legend style={{ fontSize: 13, fontWeight: 600, padding: "0 4px" }}>{s.who}</legend>
        <Checkbox checked={solo} onChange={setSolo}>
          {s.solo}
        </Checkbox>
        {!solo &&
          (!students.data?.length ? (
            <span style={muted}>{s.noStudents}</span>
          ) : (
            <>
              <span style={{ fontSize: 13, fontWeight: 600 }}>{s.askConsent}</span>
              {students.data.map((m) => (
                <Checkbox
                  key={m.user_id}
                  checked={members.includes(m.user_id)}
                  onChange={(on) =>
                    setMembers((xs) => (on ? [...xs, m.user_id] : xs.filter((x) => x !== m.user_id)))
                  }
                >
                  {m.name}
                </Checkbox>
              ))}
            </>
          ))}
        <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{s.consentNote}</span>
      </fieldset>
      {error && <div role="alert">{error}</div>}
      <div>
        <Button loading={busyNow} disabled={!ok} onClick={() => void create()}>
          {s.create}
        </Button>
      </div>
    </div>
  );
}

function Clips() {
  const t = useT();
  const s = t.studio.shorts;
  const toast = useToast();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const clips = useQuery({
    queryKey: ["shorts-clips"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/shorts/clips")),
    refetchInterval: (q) => (q.state.data?.some((x) => busy(x.status)) ? 3000 : false),
  });
  async function act(fn: () => Promise<unknown>, note: string) {
    setError(null);
    try {
      await fn();
      toast(note);
      await qc.invalidateQueries({ queryKey: ["shorts-clips"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }
  return (
    <Card as="section" aria-labelledby="sh-clips">
      <h2 id="sh-clips" style={{ fontSize: 20 }}>
        {s.clips}
      </h2>
      {error && <div role="alert">{error}</div>}
      {!clips.data?.length ? (
        <span style={muted}>{s.noClips}</span>
      ) : (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))",
            gap: 12,
          }}
        >
          {clips.data.map((c: Clip) => (
            <li
              key={c.clip_id}
              style={{
                border: "1px solid var(--color-line)",
                borderRadius: 16,
                padding: 12,
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <strong style={{ fontWeight: 600 }}>{c.title}</strong>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <Tag tone={c.status === "ready" ? "brand" : c.status === "failed" ? "warning" : undefined}>
                  {s[`clip_${c.status as "ready"}`]}
                </Tag>
                <Tag>{fill(s.length, { n: Math.round(c.end_s - c.start_s) })}</Tag>
                {!c.solo && (
                  <Tag tone={c.publishable ? "brand" : "warning"}>
                    {fill(s.consents, { a: c.consents.approved, n: c.consents_requested })}
                  </Tag>
                )}
              </div>
              {c.consents.declined > 0 && (
                <span style={muted}>{fill(s.declined, { n: c.consents.declined })}</span>
              )}
              {c.video_url && (
                <video
                  src={apiUrl(c.video_url)}
                  controls
                  playsInline
                  preload="none"
                  aria-label={c.title}
                  style={{
                    width: "100%",
                    aspectRatio: "9 / 16",
                    borderRadius: 12,
                    background: "#000",
                    objectFit: "cover",
                  }}
                />
              )}
              {c.publishable && (
                <Checkbox
                  checked={c.portfolio}
                  onChange={(on) =>
                    void act(
                      () =>
                        unwrap(
                          api.PATCH("/api/v1/trainer/shorts/clips/{clip_id}", {
                            params: { path: { clip_id: c.clip_id } },
                            body: { portfolio: on },
                          }),
                        ),
                      on ? s.portfolioOn : s.portfolioOff,
                    )
                  }
                >
                  {s.portfolio}
                </Checkbox>
              )}
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                {c.download_url && (
                  <a
                    href={apiUrl(c.download_url)}
                    download
                    style={{ fontWeight: 600, color: "var(--color-brand-text)" }}
                  >
                    {s.download}
                  </a>
                )}
                <Button
                  size="small"
                  variant="ghost"
                  onClick={() =>
                    void act(
                      () =>
                        api.DELETE("/api/v1/trainer/shorts/clips/{clip_id}", {
                          params: { path: { clip_id: c.clip_id } },
                        }),
                      s.removed,
                    )
                  }
                >
                  {s.remove}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{s.publishNote}</span>
    </Card>
  );
}
