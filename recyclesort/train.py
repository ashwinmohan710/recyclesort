"""Fine-tune a sorter on TACO cut-outs and score it on held-out photos: python -m recyclesort.train"""

import json

import numpy as np
import torch
from torch import nn
from torchvision.models import MobileNet_V3_Large_Weights, mobilenet_v3_large

from .taco import BINS, ROOT, fetch_images, objects
from .vision import SIZE, on_belt, prepare


def views(crop: np.ndarray):
    """The same item turned and mirrored."""
    for turn in range(4):
        turned = np.rot90(crop, turn)
        yield turned if turn % 2 == 0 else turned[:, ::-1]


FROZEN = 13  # the first blocks keep their ImageNet weights
EPOCHS = 7


@torch.no_grad()
def embed(frozen: nn.Module, crops: list[np.ndarray]) -> torch.Tensor:
    """Run the frozen blocks once and keep their output, halved to save memory."""
    return frozen(torch.from_numpy(np.stack(crops))).half()


def main() -> None:
    torch.manual_seed(5)
    fetch_images()
    model = mobilenet_v3_large(weights=MobileNet_V3_Large_Weights.IMAGENET1K_V2)
    frozen = model.features[:FROZEN].eval()
    features = {"train": [], "test": []}
    labels = {"train": [], "test": []}
    pending = {"train": [], "test": []}

    def flush(split: str) -> None:
        if pending[split]:
            features[split].append(embed(frozen, pending[split]))
            pending[split] = []

    for count, (split, name, cut) in enumerate(objects()):
        crop = on_belt(cut)
        for view in views(crop) if split == "train" else [crop]:
            pending[split].append(prepare(np.ascontiguousarray(view)))
            labels[split].append(BINS.index(name))
        if len(pending[split]) >= 64:
            flush(split)
        if count % 500 == 0:
            print("objects", count, flush=True)
    flush("train")
    flush("test")
    x, y = torch.cat(features.pop("train")), torch.tensor(labels["train"])
    test_x, test_y = torch.cat(features.pop("test")), torch.tensor(labels["test"])

    tail = nn.Sequential(
        model.features[FROZEN:], model.avgpool, nn.Flatten(), nn.Dropout(0.4), nn.Linear(960, len(BINS))
    )
    weights = (len(y) / len(BINS) / torch.bincount(y, minlength=len(BINS)).float()).pow(0.5)
    loss_fn = nn.CrossEntropyLoss(weight=weights, label_smoothing=0.05)
    new_layer = list(tail[-1].parameters())
    optimizer = torch.optim.AdamW(
        [{"params": list(tail[0].parameters()), "lr": 1e-4}, {"params": new_layer, "lr": 2e-3}],
        weight_decay=0.05,
    )
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, EPOCHS * (len(y) // 64))
    for epoch in range(EPOCHS):
        tail.train()
        for batch in torch.randperm(len(y)).split(64)[: len(y) // 64]:
            optimizer.zero_grad()
            loss = loss_fn(tail(x[batch].float()), y[batch])
            loss.backward()
            optimizer.step()
            schedule.step()
        print("epoch", epoch + 1, round(loss.item(), 3), flush=True)
    tail.eval()
    with torch.no_grad():
        guess = torch.cat([tail(chunk.float()).argmax(1) for chunk in test_x.split(128)])
    matrix = np.zeros((len(BINS), len(BINS)), int)
    np.add.at(matrix, (test_y.numpy(), guess.numpy()), 1)
    result = {
        "held_out_objects": len(test_y),
        "accuracy": round(float((guess == test_y).float().mean()), 4),
        "always_guess_plastic": round(float((test_y == 0).float().mean()), 4),
        "recall": {
            name: round(float(matrix[i, i] / max(matrix[i].sum(), 1)), 3) for i, name in enumerate(BINS)
        },
        "objects_per_bin": {name: int(matrix[i].sum()) for i, name in enumerate(BINS)},
    }
    (ROOT / "results" / "classifier.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result))
    full = nn.Sequential(frozen, tail).eval()
    torch.onnx.export(
        full,
        torch.zeros(1, 3, SIZE, SIZE),
        ROOT / "models" / "sorter.onnx",
        input_names=["image"],
        output_names=["logits"],
        dynamo=False,
    )


if __name__ == "__main__":
    main()
