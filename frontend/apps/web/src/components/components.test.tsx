import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderUi } from "../test/render";
import { Button } from "./Button/Button";
import { Chip } from "./Chip/Chip";
import { CoachMark } from "./CoachMark/CoachMark";
import { Field } from "./Field/Field";
import { ErrorState } from "./StateScreen/StateScreen";

describe("base components", () => {
  it("a loading button is disabled and busy", () => {
    renderUi(<Button loading>Kaydet</Button>);
    const b = screen.getByRole("button", { name: "Kaydet" });
    expect(b).toBeDisabled();
    expect(b).toHaveAttribute("aria-busy", "true");
  });

  it("a chip exposes its selection as aria-pressed", async () => {
    const onClick = vi.fn();
    renderUi(
      <Chip selected onClick={onClick}>
        Yoga
      </Chip>,
    );
    const chip = screen.getByRole("button", { name: "Yoga" });
    expect(chip).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(chip);
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("a field links its label, hint and error", () => {
    renderUi(<Field label="E-posta" hint="Giriş için" error="Geçersiz e-posta" />);
    const input = screen.getByLabelText("E-posta");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("Giriş için Geçersiz e-posta");
  });

  it("the error state offers a retry and shows the request id", async () => {
    const retry = vi.fn();
    renderUi(<ErrorState onRetry={retry} code="rid-9" />);
    expect(screen.getByRole("alert")).toHaveTextContent("rid-9");
    await userEvent.click(screen.getByRole("button", { name: "Tekrar dene" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("coach marks are labelled images", () => {
    renderUi(<CoachMark who="tempo" />);
    expect(screen.getByRole("img", { name: "Tempo" })).toBeInTheDocument();
  });
});
