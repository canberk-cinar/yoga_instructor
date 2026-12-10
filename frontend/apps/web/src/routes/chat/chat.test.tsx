import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, json, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const COACHES = [
  {
    slug: "lina",
    name: "Lina",
    focus: { tr: "Yoga & mobilite", en: "" },
    description: { tr: "Sakin ve destekleyici.", en: "" },
    ready: true,
    personal_health: true,
    lesson_plans: true,
  },
  {
    slug: "atlas",
    name: "Atlas",
    focus: { tr: "Kuvvet & hipertrofi", en: "" },
    description: { tr: "Net.", en: "" },
    ready: false,
    personal_health: false,
    lesson_plans: false,
  },
];
const LINA_ME = { ...ME, profile: { ...ME.profile, coach: "lina" } };
const reply = (over: Record<string, unknown> = {}) => ({
  thread_id: "t1",
  coach: "lina",
  turn_id: "00000000-0000-0000-0000-0000000000aa",
  reply: "- Ağaç duruşunda **gluteus medius** çalışır [1]\n\n**Kaynaklar**\n[1] Vrksasana › Working (s. 46)",
  reply_kind: "answer",
  language: "tr",
  intent: "anatomy",
  personal_health_context: false,
  privacy: {},
  route_source: "llm",
  citations: [],
  sufficiency: {},
  safety: {},
  lesson: {},
  intake: {},
  removed_claims: [],
  retrieval_attempts: 1,
  abstain_reason: null,
  model: "fake",
  trace: [],
  errors: [],
  ...over,
});
const base = (extra: Record<string, (req: Request) => unknown> = {}) =>
  fakeApi(
    {
      "GET /api/v1/coaches": () => COACHES,
      "GET /api/v1/chat/threads": () => [],
      "GET /api/v1/me/quota": () => ({
        used: 2,
        limit: 50,
        remaining: 48,
        resets_at: "2026-12-11T09:00:00Z",
      }),
      ...extra,
    },
    { me: LINA_ME },
  );

afterEach(() => vi.restoreAllMocks());

describe("coach chat", () => {
  it("sends a suggestion, renders the sourced answer and keeps the thread", async () => {
    const bodies: unknown[] = [];
    base({ "POST /api/v1/chat": async (req) => (bodies.push(await req.json()), reply()) });
    renderRoute("/chat");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Ağaç duruşunda hangi kaslar çalışır?" }));
    expect(await screen.findByText("gluteus medius")).toBeInTheDocument();
    expect(screen.getAllByText("[1]", { selector: "sup" }).length).toBeGreaterThan(0);
    expect(bodies[0]).toEqual({ message: "Ağaç duruşunda hangi kaslar çalışır?", coach: "lina" });
    await user.type(screen.getByLabelText("Lina'ya mesaj yaz"), "Peki kobra pozunda?");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    await waitFor(() =>
      expect(bodies[1]).toEqual({ message: "Peki kobra pozunda?", coach: "lina", thread_id: "t1" }),
    );
  });

  it("an emergency reply is an alert and offers no rating", async () => {
    base({
      "POST /api/v1/chat": () =>
        reply({ reply_kind: "emergency", reply: "Pratiği bırak ve **112**'yi ara." }),
    });
    renderRoute("/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Lina'ya mesaj yaz"), "Göğsümde şiddetli ağrı var");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("112");
    expect(screen.queryByRole("button", { name: "Faydalı" })).toBeNull();
  });

  it("thumbs down asks why; a discomfort report shows the advice", async () => {
    const feedback: unknown[] = [];
    base({
      "POST /api/v1/chat": () => reply(),
      "POST /api/v1/feedback": async (req) => {
        const body = await req.json();
        feedback.push(body);
        return body.kind === "discomfort" ? { advice: "Bu duruşu bırak ve dinlen." } : { advice: null };
      },
    });
    renderRoute("/chat");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Ağaç duruşunda hangi kaslar çalışır?" }));
    await user.click(await screen.findByRole("button", { name: "Faydalı değil" }));
    await user.click(
      within(screen.getByRole("group", { name: "Ne eksikti?" })).getByRole("button", { name: "Anlaşılmaz" }),
    );
    await user.click(screen.getByRole("button", { name: "Rahatsızlık bildir" }));
    await user.click(screen.getByRole("button", { name: "Diz" }));
    await user.click(screen.getByRole("button", { name: "Hafif" }));
    await user.click(screen.getByRole("button", { name: "Bildir" }));
    expect(await screen.findByText("Bu duruşu bırak ve dinlen.")).toBeInTheDocument();
    expect(feedback).toEqual([
      expect.objectContaining({ kind: "down", reason: null }),
      expect.objectContaining({ kind: "down", reason: "unclear" }),
      expect.objectContaining({ kind: "discomfort", body_area: "knee", severity: "mild" }),
    ]);
  });

  it("the daily limit locks the input and points to Premium", async () => {
    base({
      "GET /api/v1/me/quota": () => ({
        used: 50,
        limit: 50,
        remaining: 0,
        resets_at: "2026-12-11T09:00:00Z",
      }),
    });
    renderRoute("/chat");
    expect(await screen.findByRole("heading", { name: "Günlük AI mesaj hakkın doldu" })).toBeInTheDocument();
    expect(screen.getByLabelText("Lina'ya mesaj yaz")).toBeDisabled();
    expect(screen.getByRole("link", { name: "Premium'a bak" })).toHaveAttribute("href", "/premium");
  });

  it("a switched-off chat service shows its own state and keeps the message", async () => {
    base({ "POST /api/v1/chat": () => json({ detail: "Chat is disabled" }, 503) });
    renderRoute("/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Lina'ya mesaj yaz"), "Merhaba");
    await user.click(screen.getByRole("button", { name: "Gönder" }));
    expect(await screen.findByRole("heading", { name: "AI koç şu an kapalı" })).toBeInTheDocument();
    expect(screen.getByLabelText("Lina'ya mesaj yaz")).toHaveValue("Merhaba");
  });

  it("replays a past conversation, showing redacted lines as such", async () => {
    base({
      "GET /api/v1/chat/threads": () => [
        {
          thread_id: "old",
          coach: "lina",
          created_at: "2026-12-09T10:00:00Z",
          last_seen_at: "2026-12-09T10:05:00Z",
        },
      ],
      "GET /api/v1/chat/threads/old/messages": () => [
        { role: "user", content: "Merhaba", redacted: false },
        { role: "assistant", content: "Merhaba! Nasıl yardımcı olabilirim?", redacted: false },
        { role: "user", content: "", redacted: true },
        { role: "assistant", content: "112'yi ara.", redacted: false },
      ],
    });
    renderRoute("/chat?thread=old");
    expect(await screen.findByText("Merhaba! Nasıl yardımcı olabilirim?")).toBeInTheDocument();
    expect(screen.getByText("Bu mesaj güvenlik için saklanmadı.")).toBeInTheDocument();
    expect(screen.getByRole("link", { current: true })).toHaveAttribute("href", "/chat?thread=old");
  });

  it("a coach without sources says so above the chat", async () => {
    fakeApi(
      {
        "GET /api/v1/coaches": () => COACHES,
        "GET /api/v1/chat/threads": () => [],
        "GET /api/v1/me/quota": () => ({ used: 0, limit: 50, remaining: 50, resets_at: null }),
      },
      { me: { ...ME, profile: { ...ME.profile, coach: "atlas" } } },
    );
    renderRoute("/chat");
    expect(await screen.findByRole("note")).toHaveTextContent("Atlas için kaynaklar henüz eklenmedi");
  });
});
