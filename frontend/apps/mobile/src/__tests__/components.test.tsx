import { messages } from "@forma/shared/i18n";
import { fireEvent, screen } from "@testing-library/react-native";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { StateScreen } from "../components/StateScreen";
import { memberTabs, TabBar, trainerTabs } from "../components/TabBar";
import { renderThemed } from "../test-utils";

describe("Button", () => {
  it("presses, and does nothing while disabled or loading", async () => {
    const onPress = jest.fn();
    const { rerender } = await renderThemed(<Button label="Kaydet" onPress={onPress} />);
    await fireEvent.press(screen.getByRole("button", { name: "Kaydet" }));
    expect(onPress).toHaveBeenCalledTimes(1);

    await rerender(<Button label="Kaydet" onPress={onPress} loading />);
    const busy = screen.getByRole("button", { name: "Kaydet" });
    expect(busy.props.accessibilityState).toMatchObject({ disabled: true, busy: true });
    await fireEvent.press(busy);
    expect(onPress).toHaveBeenCalledTimes(1);
  });
});

describe("Field", () => {
  it("is labelled and shows the error", async () => {
    await renderThemed(<Field label="E-posta" error="E-posta ya da şifre hatalı." />);
    expect(screen.getByLabelText("E-posta")).toBeTruthy();
    expect(screen.getByText("E-posta ya da şifre hatalı.")).toBeTruthy();
  });
});

describe("StateScreen", () => {
  it("offers a retry on errors", async () => {
    const retry = jest.fn();
    await renderThemed(<StateScreen kind="error" onAction={retry} />);
    expect(screen.getByText("Bir şeyler ters gitti")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Tekrar dene" }));
    expect(retry).toHaveBeenCalled();
  });

  it("has a message for every state", async () => {
    const titles = {
      loading: "Yükleniyor…",
      offline: "Yeniden bağlan",
      empty: "Burada henüz bir şey yok",
      cancelled: "İptal edildi",
      denied: "Bu sayfa için yetkin yok",
      soon: "Bu ekran hazırlanıyor",
    } as const;
    for (const [kind, title] of Object.entries(titles)) {
      const { unmount } = await renderThemed(<StateScreen kind={kind as keyof typeof titles} />);
      expect(screen.getByText(title)).toBeTruthy();
      await unmount();
    }
  });
});

describe("TabBar", () => {
  it("shows the five member tabs and marks the active one", async () => {
    const onPress = jest.fn();
    await renderThemed(
      <TabBar items={memberTabs(messages.tr)} active="program" onPress={onPress} label="Alt menü" />,
    );
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.props.accessibilityLabel)).toEqual([
      "Bugün",
      "Program",
      "AI koçum",
      "Keşfet",
      "Canlı ders",
    ]);
    expect(screen.getByRole("tab", { name: "Program" }).props.accessibilityState).toEqual({ selected: true });
    await fireEvent.press(screen.getByRole("tab", { name: "Canlı ders" }));
    expect(onPress).toHaveBeenCalledWith("live");
  });

  it("reads the trainer request count with the tab", async () => {
    const items = trainerTabs(messages.tr).map((x) => (x.key === "requests" ? { ...x, badge: 3 } : x));
    await renderThemed(
      <TabBar items={items} active="index" onPress={() => {}} label="Eğitmen alt menüsü" />,
      "dark",
    );
    expect(screen.getByRole("tab", { name: "Talepler, 3" })).toBeTruthy();
    expect(screen.getAllByRole("tab")).toHaveLength(3);
  });
});
