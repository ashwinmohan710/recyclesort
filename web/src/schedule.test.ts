import assert from "node:assert/strict";
import { test } from "node:test";
import { jointsAt, schedule } from "./schedule.ts";

const cycle = (item: number, bin: string) => ({ item, bin, seconds: 10, grip: 2, release: 7, points: [] });
const item = (id: number, x: number, truth: string) => ({ id, x, y: 0, seen: true, truth });

test("an item that arrives while the arm is busy is missed", () => {
  const jobs = schedule([item(0, 100, "metal"), item(1, 200, "metal")], [cycle(0, "metal"), cycle(1, "metal")], 100, 5);
  assert.deepEqual(jobs.map((j) => j.outcome), ["picked", "arm busy"]);
});

test("a slower belt lets the arm catch both, and a wrong guess is counted", () => {
  const jobs = schedule([item(0, 100, "metal"), item(1, 200, "glass")], [cycle(0, "metal"), cycle(1, "plastic")], 5, 5);
  assert.deepEqual(jobs.map((j) => j.outcome), ["picked", "wrong bin"]);
});

test("joint angles are interpolated", () => {
  const points = [[0, 0, 0, 0, 0, 0, 0, 0, "reach"], [2, 2, 0, 0, 0, 0, 0, 0, "reach"]];
  assert.equal(jointsAt({ ...cycle(0, "metal"), points }, 1)[0], 1);
});
