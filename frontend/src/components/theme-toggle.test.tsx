import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ThemeToggle } from "@/components/theme-toggle";
import { THEME_KEY, THEME_SCRIPT } from "@/lib/theme";

const theme = () => document.documentElement.dataset.theme;

beforeEach(() => {
  localStorage.clear();
  document.documentElement.dataset.theme = "dark";
});

describe("the theme button", () => {
  it("changes the theme, says what it will do next, and remembers the choice", async () => {
    render(<ThemeToggle />);
    await userEvent.click(screen.getByRole("button", { name: "Use the light theme" }));
    expect(theme()).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
    await userEvent.click(screen.getByRole("button", { name: "Use the dark theme" }));
    expect(theme()).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
  });

  it("still works when the browser refuses to store anything", async () => {
    const refuse = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    render(<ThemeToggle />);
    await userEvent.click(screen.getByRole("button", { name: "Use the light theme" }));
    expect(theme()).toBe("light");
    refuse.mockRestore();
  });
});

describe("the script that runs before the page is drawn", () => {
  const run = () => new Function(THEME_SCRIPT)();

  it("restores a saved light theme", () => {
    localStorage.setItem(THEME_KEY, "light");
    run();
    expect(theme()).toBe("light");
  });

  it("ignores anything else that was saved", () => {
    localStorage.setItem(THEME_KEY, "<img onerror=alert(1)>");
    run();
    expect(theme()).toBe("dark");
  });
});
