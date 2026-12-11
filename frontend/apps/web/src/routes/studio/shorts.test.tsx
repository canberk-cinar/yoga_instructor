import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const TRAINER = {
  ...ME,
  trainer: { status: "approved" as const, reason: null, submitted_at: null, published: true },
};
const SOURCE = {
  source_id: "s1",
  title: "Vinyasa",
  status: "ready",
  size_bytes: 5_000_000,
  duration_s: 120,
  error: null,
  created_at: "2026-12-11T10:00:00Z",
  raw_expires_at: "2027-01-10T10:00:00Z",
  preview_url: "/api/v1/media/shorts/src/s1?exp=1&sig=a",
  highlights: [
    { start: 30, end: 60, score: 92, reason: "energetic" },
    { start: 80, end: 110, score: 70, reason: "explained" },
  ],
};
const clip = (over: Record<string, unknown> = {}) => ({
  clip_id: "c1",
  source_id: "s1",
  title: "Vinyasa · 1",
  start_s: 30,
  end_s: 60,
  hook: "",
  caption: "",
  style: "bold",
  audio: "original",
  solo: false,
  consents_requested: 1,
  portfolio: false,
  status: "ready",
  error: null,
  created_at: "2026-12-11T10:05:00Z",
  consents: { pending: 1, approved: 0, declined: 0 },
  publishable: false,
  video_url: "/api/v1/media/shorts/clip/c1?exp=1&sig=b",
  download_url: null,
  ...over,
});

afterEach(() => vi.restoreAllMocks());

class FakeXhr {
  static last: FakeXhr | null = null;
  upload = {
    onprogress: null as ((e: { lengthComputable: boolean; loaded: number; total: number }) => void) | null,
  };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  status = 0;
  responseText = "";
  url = "";
  body: FormData | null = null;
  open(_m: string, url: string) {
    this.url = url;
  }
  setRequestHeader() {}
  send(body: FormData) {
    this.body = body;
    FakeXhr.last = this;
    this.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 });
    setTimeout(() => {
      this.status = 202;
      this.responseText = JSON.stringify({
        ...SOURCE,
        source_id: "s2",
        status: "uploaded",
        highlights: [],
        preview_url: null,
      });
      this.onload?.();
    }, 0);
  }
}

describe("shorts studio", () => {
  it("uploads a video with progress, picks a highlight and creates a clip with consent", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeXhr);
    let created: Record<string, unknown> | null = null;
    fakeApi(
      {
        "GET /api/v1/trainer/shorts/sources": () => [SOURCE],
        "GET /api/v1/trainer/shorts/clips": () => [],
        "GET /api/v1/trainer/shorts/students": () => [{ user_id: "m1", name: "Ayşe" }],
        "POST /api/v1/trainer/shorts/sources/s1/clips": async (req) => (
          (created = (await req.json()) as Record<string, unknown>),
          clip({ status: "queued", video_url: null })
        ),
      },
      { me: TRAINER },
    );
    renderRoute("/trainer/studio?tab=shorts");
    const user = userEvent.setup();

    const file = new File([new Uint8Array(10)], "ders-videosu.mp4", { type: "video/mp4" });
    await user.upload(await screen.findByLabelText(/Video seç/), file);
    expect(screen.getByRole("textbox", { name: "Video adı" })).toHaveValue("ders-videosu");
    await user.click(screen.getByRole("button", { name: "Yükle" }));
    await waitFor(() => expect(FakeXhr.last?.body?.get("title")).toBe("ders-videosu"));
    expect(FakeXhr.last?.url).toContain("/api/v1/trainer/shorts/sources");

    await user.click(screen.getByRole("button", { name: /Vinyasa/ }));
    const hl = screen.getByRole("region", { name: "2 · Öne çıkanlar" });
    expect(within(hl).getByText("Enerjik hareket; kısa videoda dikkat çeker.")).toBeInTheDocument();
    await user.click(within(hl).getByRole("button", { name: /0:30 – 1:00/ }));
    const ed = screen.getByRole("region", { name: "3 · Düzenle ve yayınla" });
    expect(within(ed).getByText("30 sn")).toBeInTheDocument();
    await user.type(
      within(ed).getByRole("textbox", { name: "Giriş cümlesi (ilk 2 saniye)" }),
      "Dizin ayak ucuna",
    );
    await user.click(within(ed).getByRole("checkbox", { name: "Yalnızca ben varım" }));
    const create = within(ed).getByRole("button", { name: "Klibi oluştur" });
    expect(create).toBeDisabled(); // nobody chosen yet
    await user.click(await within(ed).findByRole("checkbox", { name: "Ayşe" }));
    await user.click(create);
    await waitFor(() =>
      expect(created).toMatchObject({
        start_s: 30,
        end_s: 60,
        hook: "Dizin ayak ucuna",
        solo: false,
        member_ids: ["m1"],
      }),
    );
  });

  it("lists clips with consent status; a publishable clip can be downloaded and shown on the portfolio", async () => {
    let patched: unknown = null;
    fakeApi(
      {
        "GET /api/v1/trainer/shorts/sources": () => [],
        "GET /api/v1/trainer/shorts/clips": () => [
          clip(),
          clip({
            clip_id: "c2",
            title: "Tek başıma",
            solo: true,
            consents_requested: 0,
            consents: {},
            publishable: true,
            download_url: "/api/v1/media/shorts/dl/c2?exp=1&sig=c",
          }),
        ],
        "PATCH /api/v1/trainer/shorts/clips/c2": async (req) => (
          (patched = await req.json()),
          clip({ clip_id: "c2", portfolio: true, publishable: true })
        ),
      },
      { me: TRAINER },
    );
    renderRoute("/trainer/studio?tab=shorts");
    const user = userEvent.setup();
    expect(await screen.findByText("Onay: 0/1")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "MP4 indir" })).toHaveLength(1);
    await user.click(screen.getByRole("checkbox", { name: "Portfolyomda göster" }));
    await waitFor(() => expect(patched).toEqual({ portfolio: true }));
  });
});

describe("video consents", () => {
  it("a member watches the clip and approves, then can withdraw", async () => {
    const decisions: unknown[] = [];
    let status = "pending";
    fakeApi({
      "GET /api/v1/shorts/consents": () => [
        {
          consent_id: "k1",
          clip_id: "c1",
          clip_title: "Geçiş",
          trainer_name: "Deniz Hoca",
          status,
          created_at: "2026-12-11T10:00:00Z",
          video_url: "/api/v1/media/shorts/clip/c1?exp=1&sig=b",
        },
      ],
      "POST /api/v1/shorts/consents/k1": async (req) => {
        const body = (await req.json()) as { approve: boolean };
        decisions.push(body);
        status = body.approve ? "approved" : "declined";
        return {
          consent_id: "k1",
          clip_id: "c1",
          clip_title: "Geçiş",
          trainer_name: "Deniz Hoca",
          status,
          created_at: "2026-12-11T10:00:00Z",
          video_url: null,
        };
      },
    });
    renderRoute("/consents/shorts");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { name: "Deniz Hoca · Geçiş" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Onay veriyorum" }));
    expect(await screen.findByText("Onay verdin")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Onayımı geri al" }));
    await waitFor(() => expect(decisions).toEqual([{ approve: true }, { approve: false }]));
  });
});
