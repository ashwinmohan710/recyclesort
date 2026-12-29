"""Find items on the belt with OpenCV and sort them with a small network."""

from pathlib import Path

import cv2
import numpy as np
import onnxruntime

from .taco import BINS, ROOT

SIZE = 160
BELT = (52, 50, 48)  # the belt's colour (BGR); training cut-outs sit on the same
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def on_belt(cut: np.ndarray) -> np.ndarray:
    """Centre a cut-out (BGR plus alpha) on a square of belt."""
    height, width = cut.shape[:2]
    side = int(max(height, width) * 1.15) + 2
    square = np.full((side, side, 3), BELT, np.uint8)
    top, left = (side - height) // 2, (side - width) // 2
    mask = cut[..., 3:] > 127
    region = square[top : top + height, left : left + width]
    region[:] = np.where(mask, cut[..., :3], region)
    return cv2.resize(square, (SIZE, SIZE), interpolation=cv2.INTER_AREA)


def prepare(crop: np.ndarray) -> np.ndarray:
    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    return ((rgb - MEAN) / STD).transpose(2, 0, 1)


class Sorter:
    def __init__(self, model: Path = ROOT / "models" / "sorter.onnx") -> None:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = onnxruntime.InferenceSession(str(model), options)

    def classify(self, cut: np.ndarray) -> tuple[str, float]:
        logits = self.session.run(None, {"image": prepare(on_belt(cut))[None]})[0][0]
        probs = np.exp(logits - logits.max())
        probs /= probs.sum()
        return BINS[int(probs.argmax())], float(probs.max())


def find_items(frame: np.ndarray, minimum_area: int = 300) -> list[dict]:
    """Everything on the belt that is not belt: a box and a cut-out for each."""
    difference = cv2.absdiff(frame, np.full_like(frame, BELT)).max(axis=2)
    mask = (difference > 14).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    items = []
    for contour in contours:
        if cv2.contourArea(contour) < minimum_area:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        filled = np.zeros(mask.shape, np.uint8)
        cv2.drawContours(filled, [contour], -1, 255, -1)
        cut = np.dstack([frame[y : y + h, x : x + w], filled[y : y + h, x : x + w]])
        outline = cv2.approxPolyDP(contour, 2, True).reshape(-1, 2)
        items.append({"box": [x, y, w, h], "outline": outline.tolist(), "cut": cut})
    return sorted(items, key=lambda item: item["box"][0])
