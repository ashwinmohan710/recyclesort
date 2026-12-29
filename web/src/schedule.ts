/** Decide which items the arm can reach in time at a given belt speed. */

export type Item = { id: number; x: number; y: number; seen: boolean; truth: string; guess?: string };
export type Cycle = { item: number; bin: string; seconds: number; grip: number; release: number; points: (number | string)[][] };
export type Job = {
  item: Item;
  arrives: number; // when the item reaches the pick line
  cycle?: Cycle;
  start?: number; // when the arm must set off to meet it
  outcome: "picked" | "wrong bin" | "arm busy" | "not seen";
};

export function schedule(items: Item[], cycles: Cycle[], speed: number, lead: number): Job[] {
  const byItem = new Map(cycles.map((c) => [c.item, c]));
  let free = 0;
  return [...items]
    .sort((a, b) => a.x - b.x)
    .map((item): Job => {
      const arrives = lead + item.x / speed;
      const cycle = byItem.get(item.id);
      if (!item.seen || !cycle) return { item, arrives, outcome: "not seen" };
      const start = arrives - cycle.grip;
      if (start < free) return { item, arrives, outcome: "arm busy" };
      free = start + cycle.seconds;
      return { item, arrives, cycle, start, outcome: cycle.bin === item.truth ? "picked" : "wrong bin" };
    });
}

/** Joint angles at a time within a cycle, by linear interpolation between planned points. */
export function jointsAt(cycle: Cycle, t: number): number[] {
  const points = cycle.points as number[][];
  let i = points.findIndex((p) => p[0] >= t);
  if (i === -1) i = points.length - 1;
  const b = points[i];
  const a = points[Math.max(i - 1, 0)];
  const span = b[0] - a[0];
  const f = span > 0 ? Math.min(Math.max((t - a[0]) / span, 0), 1) : 1;
  return b.slice(1, 8).map((q, j) => a[j + 1] + (q - a[j + 1]) * f);
}
