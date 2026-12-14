"use client";

import { useSyncExternalStore } from "react";
import { Moon, Sun } from "lucide-react";

import { Button } from "@/components/ui/button";
import { prefersLessMotion } from "@/lib/motion";
import { THEME_KEY, type Theme } from "@/lib/theme";

const root = () => document.documentElement;
const current = (): Theme => (root().dataset.theme === "light" ? "light" : "dark");

function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(root(), { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

function choose(theme: Theme, from: DOMRect) {
  const apply = () => {
    root().dataset.theme = theme;
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // Storage can be blocked: the choice then lasts until the page is closed.
    }
  };
  if (typeof document.startViewTransition !== "function" || prefersLessMotion()) return apply();
  // The new theme opens as a circle from the button that was pressed.
  root().style.setProperty("--iris-x", `${from.left + from.width / 2}px`);
  root().style.setProperty("--iris-y", `${from.top + from.height / 2}px`);
  root().classList.add("iris");
  void document.startViewTransition(apply).finished.finally(() => root().classList.remove("iris"));
}

export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribe, current, (): Theme => "dark");
  const next: Theme = theme === "dark" ? "light" : "dark";
  const Icon = next === "light" ? Sun : Moon;
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={`Use the ${next} theme`}
      onClick={(event) => choose(next, event.currentTarget.getBoundingClientRect())}
    >
      <Icon aria-hidden="true" className="size-5" />
    </Button>
  );
}
