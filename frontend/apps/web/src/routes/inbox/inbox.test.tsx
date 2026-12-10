import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeApi } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const now = new Date().toISOString();
const N = (id: string, type: string, title: string, read: boolean, extra = {}) => ({
  notification_id: id,
  type,
  title,
  body: `${title} gövde`,
  link: null,
  action: null,
  read_at: read ? now : null,
  created_at: now,
  ...extra,
});

afterEach(() => vi.restoreAllMocks());

describe("inbox", () => {
  it("shows the unread count on the bell, filters, opens an action and marks all read", async () => {
    let items = [
      N("n1", "pay", "Premium denemen başladı", false, { link: "/premium", action: "Aboneliği yönet" }),
      N("n2", "coach", "Atlas programını yazdı", false),
      N("n3", "system", "Eski duyuru", true),
    ];
    const reads: string[] = [];
    const unreadCount = () => ({ unread: items.filter((n) => !n.read_at).length });
    fakeApi({
      "GET /api/v1/notifications": () => items,
      "GET /api/v1/notifications/unread-count": unreadCount,
      "POST /api/v1/notifications/n2/read": () => {
        reads.push("n2");
        items = items.map((n) => (n.notification_id === "n2" ? { ...n, read_at: now } : n));
        return new Response(null, { status: 204 });
      },
      "POST /api/v1/notifications/read-all": () => {
        items = items.map((n) => ({ ...n, read_at: now }));
        return { unread: 0 };
      },
    });
    renderRoute("/notifications");
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: "Bildirimler, 2 okunmamış" })).toBeInTheDocument();
    expect(await screen.findByText("Atlas programını yazdı")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Okunmamış · 2" }));
    expect(screen.queryByText("Eski duyuru")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Koç" }));
    const list = screen.getByRole("list");
    expect(within(list).getAllByRole("listitem")).toHaveLength(1);

    await user.click(screen.getByRole("button", { name: "Okundu işaretle" }));
    await waitFor(() => expect(reads).toEqual(["n2"]));
    await user.click(screen.getByRole("button", { name: "Hepsi" }));
    await user.click(screen.getByRole("button", { name: "Tümünü okundu işaretle" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "Bildirimler" })).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Tümünü okundu işaretle" })).toBeDisabled();
  });

  it("the messages tab lists the coach's chats", async () => {
    fakeApi({
      "GET /api/v1/coaches": () => [{ slug: "atlas", name: "Atlas", ready: true }],
      "GET /api/v1/chat/threads": () => [
        { thread_id: "t1", coach: "atlas", created_at: now, last_seen_at: now },
      ],
    });
    renderRoute("/notifications?tab=messages");
    const link = await screen.findByRole("link", { name: /Atlas/ });
    expect(link).toHaveAttribute("href", "/chat?thread=t1");
  });

  it("the messages tab offers a first chat when there is none", async () => {
    fakeApi({ "GET /api/v1/coaches": () => [], "GET /api/v1/chat/threads": () => [] });
    renderRoute("/notifications?tab=messages");
    expect(await screen.findByText("Henüz mesajın yok")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Koçunla yaz" })).toHaveAttribute("href", "/chat");
  });
});
