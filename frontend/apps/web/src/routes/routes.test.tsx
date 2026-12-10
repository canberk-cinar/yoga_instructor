import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderRoute } from "../test/render";

const COACHES = [
  {
    slug: "lina",
    name: "Lina",
    focus: { tr: "Yoga & mobilite", en: "" },
    description: { tr: "Sakin.", en: "" },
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

const respond = (body: unknown, status = 200) =>
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json", "X-Request-ID": "rid-7" },
    }),
  );

afterEach(() => vi.restoreAllMocks());

describe("routes", () => {
  it("member nav marks the current page and links to trainer mode", async () => {
    renderRoute("/program");
    const nav = await screen.findByRole("navigation", { name: "Ana menü" });
    expect(within(nav).getByRole("link", { name: "Program" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Eğitmen modu" })).toHaveAttribute("href", "/trainer");
  });

  it("trainer routes show the trainer menu", async () => {
    renderRoute("/trainer/income");
    const nav = await screen.findByRole("navigation", { name: "Ana menü" });
    expect(within(nav).getByRole("link", { name: "Kazanç" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).queryByRole("link", { name: "Program" })).toBeNull();
  });

  it("coaches come from the API; a coach without sources is marked as coming soon", async () => {
    respond(COACHES);
    renderRoute("/coaches");
    const atlas = (await screen.findByRole("heading", { name: "Atlas" })).closest("article")!;
    expect(within(atlas).getByText("Yakında")).toBeInTheDocument();
    const lina = screen.getByRole("heading", { name: "Lina" }).closest("article")!;
    expect(within(lina).queryByText("Yakında")).toBeNull();
    await userEvent.click(within(lina).getByRole("button", { name: "Bu koçu seç" }));
    expect(within(lina).getByRole("button", { name: "Seçili koçun" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("a failed load shows the error state with the request id and retries", async () => {
    const spy = respond({ detail: "Database unavailable" }, 503);
    renderRoute("/coaches");
    expect(await screen.findByRole("alert")).toHaveTextContent("rid-7");
    spy.mockResolvedValue(
      new Response(JSON.stringify(COACHES), { headers: { "Content-Type": "application/json" } }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Tekrar dene" }));
    expect(await screen.findByRole("heading", { name: "Lina" })).toBeInTheDocument();
  });

  it("unknown paths show the not-found state", async () => {
    renderRoute("/nope");
    expect(await screen.findByRole("heading", { level: 2, name: "Sayfa bulunamadı" })).toBeInTheDocument();
  });
});
