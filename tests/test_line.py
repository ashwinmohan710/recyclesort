import json

import numpy as np

from recyclesort.belt import lay_out
from recyclesort.taco import BINS, ROOT, bin_for, split_of
from recyclesort.vision import SIZE, Sorter, find_items, on_belt


def square(colour, side=80):
    cut = np.zeros((side, side, 4), np.uint8)
    cut[..., :3] = colour
    cut[..., 3] = 255
    return cut


def test_litter_types_go_to_the_right_bin():
    assert bin_for("Bottle", "Glass bottle") == "glass"
    assert bin_for("Bottle", "Clear plastic bottle") == "plastic"
    assert bin_for("Can", "Drink can") == "metal"
    assert bin_for("Cup", "Paper cup") == "paper"
    assert bin_for("Cigarette", "Cigarette") == "other"


def test_a_photo_is_on_one_side_of_the_split_only():
    assert {split_of(i) for i in range(40)} == {"train", "test"}
    assert split_of(12) == split_of(12)


def test_every_item_on_the_belt_is_found():
    cuts = [("metal", square((200, 200, 200))), ("paper", square((20, 120, 230)))]
    belt, truth = lay_out(cuts, np.random.default_rng(0))
    found = find_items(belt)
    assert len(found) == len(truth) == 2
    for real, item in zip(truth, found, strict=True):
        x, y, w, h = item["box"]
        assert x <= real["centre"][0] <= x + w and y <= real["centre"][1] <= y + h


def test_sorter_answers_with_a_bin():
    assert on_belt(square((10, 10, 10))).shape == (SIZE, SIZE, 3)
    name, confidence = Sorter().classify(square((200, 200, 200)))
    assert name in BINS and 0 < confidence <= 1


def test_every_item_the_camera_saw_has_a_planned_motion():
    belt = json.loads((ROOT / "recordings" / "belt.json").read_text())
    jobs = [line.split() for line in (ROOT / "recordings" / "jobs.txt").read_text().splitlines()]
    assert [int(j[0]) for j in jobs] == [i["id"] for i in belt["items"] if i["seen"]]
    path = ROOT / "recordings" / "cycles.json"
    if path.exists():  # written by the MoveIt job in CI
        cycles = json.loads(path.read_text())["cycles"]
        assert [(c["item"], c["bin"]) for c in cycles] == [(int(j[0]), j[2]) for j in jobs]
