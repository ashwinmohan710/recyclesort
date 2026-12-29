"""The TACO litter photos: downloading them and cutting out each labelled object."""

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ANNOTATIONS = "https://raw.githubusercontent.com/pedropro/TACO/master/data/annotations.json"
BINS = ["plastic", "metal", "paper", "glass", "other"]

GLASS = {"Glass bottle", "Broken glass", "Glass jar", "Glass cup"}
METAL = {"Aluminium foil", "Metal bottle cap", "Aerosol", "Drink can", "Food Can", "Metal lid", "Pop tab",
         "Scrap metal", "Aluminium blister pack"}  # fmt: skip
PAPER_GROUPS = {"Carton", "Paper", "Paper bag"}
PAPER = {"Paper cup", "Paper straw"}
OTHER_GROUPS = {"Cigarette", "Unlabeled litter", "Food waste", "Shoe", "Rope & strings", "Battery"}


def bin_for(group: str, name: str) -> str:
    if name in GLASS:
        return "glass"
    if name in METAL:
        return "metal"
    if group in PAPER_GROUPS or name in PAPER:
        return "paper"
    if group in OTHER_GROUPS:
        return "other"
    return "plastic"


def get(url: str, path: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; RecycleSort/1.0)"})
    with urllib.request.urlopen(request, timeout=60) as response:
        partial = path.with_suffix(".part")
        partial.write_bytes(response.read())
        partial.rename(path)


def annotations() -> dict:
    DATA.mkdir(exist_ok=True)
    path = DATA / "annotations.json"
    if not path.exists():
        get(ANNOTATIONS, path)
    return json.loads(path.read_text())


def split_of(image_id: int) -> str:
    """Split by photo, so two objects from one photo never land on both sides."""
    bucket = image_id * 7919 % 20
    return "test" if bucket < 4 else "train"


def fetch_images() -> None:
    folder = DATA / "images"
    folder.mkdir(parents=True, exist_ok=True)

    def one(image: dict) -> None:
        path = folder / f"{image['id']}.jpg"
        url = image.get("flickr_640_url") or image.get("flickr_url")
        if path.exists() or not url:
            return
        try:
            get(url, path)
        except OSError as error:
            print("skipped", image["id"], error)
            return
        if not image.get("flickr_640_url"):  # only the full-size original exists: shrink it
            photo = cv2.imread(str(path), cv2.IMREAD_COLOR)  # applies the camera's rotation tag
            if photo is not None and photo.shape[1] > 960:
                height = round(photo.shape[0] * 960 / photo.shape[1])
                cv2.imwrite(str(path), cv2.resize(photo, (960, height), interpolation=cv2.INTER_AREA))

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, annotations()["images"]))


def objects():
    """Yield (split, bin, cut-out with alpha) for every labelled object big enough to see."""
    data = annotations()
    categories = {c["id"]: (c["supercategory"], c["name"]) for c in data["categories"]}
    images = {i["id"]: i for i in data["images"]}
    by_image: dict[int, list] = {}
    for item in data["annotations"]:
        by_image.setdefault(item["image_id"], []).append(item)
    for image_id, items in sorted(by_image.items()):
        path = DATA / "images" / f"{image_id}.jpg"
        photo = (
            cv2.imread(str(path), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION) if path.exists() else None
        )
        if photo is None:
            continue
        scale = photo.shape[1] / images[image_id]["width"]
        for item in items:
            polygons = [(np.array(p).reshape(-1, 2) * scale).astype(np.int32) for p in item["segmentation"]]
            mask = np.zeros(photo.shape[:2], np.uint8)
            cv2.fillPoly(mask, polygons, 255)
            x, y, w, h = cv2.boundingRect(mask)
            if min(w, h) < 12:
                continue
            cut = np.dstack([photo[y : y + h, x : x + w], mask[y : y + h, x : x + w]])
            yield split_of(image_id), bin_for(*categories[item["category_id"]]), cut
