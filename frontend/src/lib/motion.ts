/** True when movement should be left out: the person asked their device for less, or cannot say. */
export function prefersLessMotion(): boolean {
  if (typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
