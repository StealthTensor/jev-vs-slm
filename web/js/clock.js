// Every animation asks this clock for the time. Normally it is real time.
// The clip recorder switches it to manual, so each video frame is drawn exactly.
let manual = null;
const waiting = new Set();

export const now = () => (manual === null ? performance.now() : manual);

const nextFrame = () => new Promise((resolve) => {
  if (manual === null) requestAnimationFrame(resolve);
  else waiting.add(resolve);
});

export async function sleep(ms, signal) {
  const end = now() + ms;
  while (now() < end) {
    signal?.throwIfAborted();
    await nextFrame();
  }
}

export const easeOut = (t) => 1 - (1 - t) ** 3;
export const easeInOut = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
export const easeIn = (t) => t ** 3;
const still = matchMedia("(prefers-reduced-motion: reduce)");

/** Call draw(0..1) every frame for `ms`. Always finishes on draw(1). */
export async function tween(ms, draw, signal, ease = easeOut) {
  const start = now();
  const length = still.matches && manual === null ? 0 : ms;
  while (now() - start < length) {
    signal?.throwIfAborted();
    draw(ease((now() - start) / length));
    await nextFrame();
  }
  draw(1);
}

/** Like tween, for a list: each item starts `gap` ms after the one before. draw(item, 0..1) */
export async function stagger(items, ms, gap, draw, ease = easeOut) {
  const total = ms + gap * Math.max(0, items.length - 1);
  const local = (t, index) => Math.min(1, Math.max(0, (t * total - gap * index) / ms));
  await tween(total, (t) => items.forEach((item, index) => draw(item, ease(local(t, index)))), undefined, (t) => t);
}

export function goManual() {
  manual = 0;
}

/** Move manual time forward and let everything that was waiting draw itself. */
export async function advance(ms) {
  manual += ms;
  const ready = [...waiting];
  waiting.clear();
  ready.forEach((resolve) => resolve());
  await new Promise((resolve) => setTimeout(resolve));
}
