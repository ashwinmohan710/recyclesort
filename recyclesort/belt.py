"""Lay held-out litter cut-outs on a belt, run the vision on that picture: python -m recyclesort.belt"""

import json

import cv2
import numpy as np

from .taco import BINS, ROOT, objects
from .vision import BELT, Sorter, find_items

HEIGHT = 360  # pixels across the belt, standing for 0.45 m
SPACING = 300  # pixels between items along the belt
ITEMS = 40


def lay_out(cuts: list[tuple[str, np.ndarray]], rng: np.random.Generator):
    belt = np.full((HEIGHT, SPACING * (len(cuts) + 1), 3), BELT, np.uint8)
    truth = []
    for n, (name, cut) in enumerate(cuts):
        height, width = cut.shape[:2]
        scale = rng.uniform(100, 165) / max(height, width)
        cut = cv2.resize(cut, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        height, width = cut.shape[:2]
        x = int(SPACING * (n + 1) - width / 2 + rng.integers(-30, 31))
        y = int(rng.integers(20, HEIGHT - height - 20))
        region = belt[y : y + height, x : x + width]
        region[:] = np.where(cut[..., 3:] > 127, cut[..., :3], region)
        truth.append({"bin": name, "centre": [x + width / 2, y + height / 2]})
    return belt, truth


def main() -> None:
    rng = np.random.default_rng(11)
    held_out = [(name, cut) for split, name, cut in objects() if split == "test" and min(cut.shape[:2]) >= 40]
    chosen = [held_out[i] for i in rng.choice(len(held_out), ITEMS, replace=False)]
    belt, truth = lay_out(chosen, rng)
    sorter = Sorter()
    found = find_items(belt)
    items = []
    for real in truth:
        near = [f for f in found if inside(real["centre"], f["box"])]
        item = {"id": len(items), "truth": real["bin"], "x": real["centre"][0], "y": real["centre"][1]}
        if near:
            guess, confidence = sorter.classify(near[0]["cut"])
            item |= {"seen": True, "guess": guess, "confidence": round(confidence, 3)}
            item |= {"box": near[0]["box"], "outline": near[0]["outline"]}
        else:
            item |= {"seen": False}
        items.append(item)
    out = ROOT / "recordings"
    out.mkdir(exist_ok=True)
    cv2.imwrite(str(out / "belt.jpg"), belt, [cv2.IMWRITE_JPEG_QUALITY, 88])
    seen = [i for i in items if i["seen"]]
    summary = {
        "total": len(items),
        "found": len(seen),
        "sorted_right": sum(i["guess"] == i["truth"] for i in seen),
    }
    (out / "belt.json").write_text(
        json.dumps({"width": belt.shape[1], "height": HEIGHT, "bins": BINS, "items": items, **summary})
    )
    # Where across the belt each item sits decides how far the arm reaches.
    jobs = [f"{i['id']} {0.40 + 0.20 * i['y'] / HEIGHT:.3f} {i['guess']}" for i in seen]
    (out / "jobs.txt").write_text("\n".join(jobs) + "\n")
    print(summary)


def inside(point: list[float], box: list[int]) -> bool:
    x, y, w, h = box
    return x <= point[0] <= x + w and y <= point[1] <= y + h


if __name__ == "__main__":
    main()
