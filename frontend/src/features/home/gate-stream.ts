/**
 * The stream behind the gate: short streaks that flow in from the left, pile up while the gate is
 * shut, and pass only while it is open. Plain canvas, no library, and it stops when out of sight.
 */
export type StreamMode = "shut" | "open" | "back";
export type Stream = { setMode: (mode: StreamMode) => void; stop: () => void };

type Streak = {
  lane: number;
  x: number;
  speed: number;
  pace: number;
  /** How far before the gate it stops, in pixels. */
  stopAt: number;
  alpha: number;
  waited: number;
  patience: number;
  phase: number;
  refused: number;
};
type Rgb = [number, number, number];

const PHONE = 860;
const colour = (name: string): Rgb => {
  const hex = getComputedStyle(document.documentElement).getPropertyValue(name).trim().slice(1);
  return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb;
};

function reset(streak: Streak, width: number, x: number): Streak {
  return Object.assign(streak, {
    lane: (Math.random() + Math.random() + Math.random() - 1.5) / 1.1,
    x,
    speed: 2,
    pace: 0.6 + Math.random() * 0.9,
    stopAt: 14 + Math.random() ** 2.2 * Math.min(230, width * 0.3),
    alpha: 0,
    waited: 0,
    patience: 200 + Math.random() * 420,
    phase: Math.random() * 6.3,
    refused: 0,
  });
}

export function startStream(canvas: HTMLCanvasElement, gate: HTMLElement): Stream {
  const g = canvas.getContext("2d");
  if (!g) return { setMode: () => {}, stop: () => {} };

  let mode: StreamMode = "shut";
  let width = 0;
  let height = 0;
  let gateX = 0;
  let gateY = 0;
  let frame = 0;
  let last = 0;
  let colours = {
    idle: [0, 0, 0] as Rgb,
    wait: [0, 0, 0] as Rgb,
    go: [0, 0, 0] as Rgb,
    no: [0, 0, 0] as Rgb,
  };
  const streaks: Streak[] = [];

  const readColours = () => {
    colours = {
      idle: colour("--muted-foreground"),
      wait: colour("--waiting"),
      go: colour("--primary"),
      no: colour("--danger"),
    };
  };
  const measure = () => {
    const density = Math.min(devicePixelRatio || 1, 2);
    const box = canvas.getBoundingClientRect();
    const spot = gate.getBoundingClientRect();
    width = box.width;
    height = box.height;
    canvas.width = width * density;
    canvas.height = height * density;
    g.setTransform(density, 0, 0, density, 0, 0);
    gateX = spot.left - box.left;
    gateY = spot.top - box.top;
    const wanted = width < PHONE ? 150 : 420;
    while (streaks.length < wanted)
      streaks.push(reset({} as Streak, width, Math.random() * (gateX - 260)));
    streaks.length = wanted;
  };
  const yAt = (s: Streak, x: number, time: number) => {
    const d = Math.min(1, Math.abs(x - gateX) / (width * 0.5));
    const spread = (width < PHONE ? 52 : 78) + d * d * (3 - 2 * d) * height * 0.2;
    return gateY + s.lane * spread + Math.sin(x * 0.006 + s.phase + time * 0.0012) * (3 + d * 20);
  };

  function move(s: Streak, dt: number) {
    const before = s.x < gateX - 4;
    let target = mode === "open" ? s.pace * 11 : s.pace * 4;
    if (before && mode !== "open") {
      target = Math.min(target, Math.max(0, (gateX - s.stopAt - s.x) * 0.06));
      if (mode === "back" && s.x > gateX - 420) {
        target = -s.pace * 9;
        s.refused = 1;
      }
      if (target < 0.15) s.waited += dt;
    }
    s.speed += (target - s.speed) * 0.1 * dt;
    s.x += s.speed * dt;
    // The promise: while the gate is shut, nothing passes.
    if (before && mode !== "open" && s.x > gateX - 12) {
      s.x = gateX - 12;
      s.speed = 0;
    }
    if (mode !== "back") s.refused *= 0.95 ** dt;
    const gone = s.waited > s.patience;
    s.alpha += ((gone ? 0 : 1) - s.alpha) * 0.05 * dt;
    if (s.x > width + 60 || s.x < -280 || (gone && s.alpha < 0.03))
      reset(s, width, -Math.random() * 260);
  }

  function paint(s: Streak, time: number) {
    const passed = s.x >= gateX - 4;
    const near = Math.max(0, 1 - (gateX - s.x) / (width * 0.3));
    const mix = Math.min(1, near * 1.4);
    const [r, gr, b] = passed
      ? colours.go
      : s.refused > 0.1
        ? colours.no
        : colours.idle.map((v, i) => Math.round(v + (colours.wait[i] - v) * mix));
    const restless = Math.abs(s.speed) < 0.4 ? Math.sin(time * 0.005 + s.phase * 9) * 1.6 : 0;
    const tail = s.x - s.speed * 7;
    g!.strokeStyle = `rgba(${r},${gr},${b},${s.alpha * (passed ? 0.9 : 0.3 + near * 0.6)})`;
    g!.lineWidth = 1.3 + s.pace * 1.5;
    g!.beginPath();
    g!.moveTo(tail, yAt(s, tail, time) + restless);
    g!.lineTo(s.x + 0.1, yAt(s, s.x, time) + restless);
    g!.stroke();
  }

  function draw(time: number) {
    const dt = Math.min(2.5, (time - last) / 16.7 || 1);
    last = time;
    g!.clearRect(0, 0, width, height);
    g!.lineCap = "round";
    for (const s of streaks) {
      move(s, dt);
      paint(s, time);
    }
    frame = requestAnimationFrame(draw);
  }

  readColours();
  measure();
  const resized = new ResizeObserver(measure);
  resized.observe(canvas);
  const themed = new MutationObserver(readColours);
  themed.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  // Out of sight means no work at all, which matters on a small phone's battery.
  const seen = new IntersectionObserver(([entry]) => {
    cancelAnimationFrame(frame);
    if (entry.isIntersecting) frame = requestAnimationFrame(draw);
  });
  seen.observe(canvas);

  return {
    setMode: (next) => {
      mode = next;
    },
    stop: () => {
      cancelAnimationFrame(frame);
      resized.disconnect();
      themed.disconnect();
      seen.disconnect();
    },
  };
}
