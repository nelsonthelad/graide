"""Shared ResNet-18 architecture, tensor preparation, and inference checkpoint."""

import pickle
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

import torch
from PIL import Image
from torch import nn
from torchvision.models import ResNet18_Weights, resnet18
from torchvision.transforms import (
    Compose,
    InterpolationMode,
    Normalize,
    Resize,
    ToTensor,
)

from ..config import GRADE_CLASSES
from ..preprocessing import HEIGHT, WIDTH

INPUT_SIZE = (224, 160)  # height, width
CHECKPOINT_FORMAT = {
    "schema_version": 1,
    "architecture": "resnet18-shared-ordered-concat",
    "class_order": list(GRADE_CLASSES),
    "input_size": list(INPUT_SIZE),
}
_TRANSFORM = Compose(
    [
        Resize(INPUT_SIZE, interpolation=InterpolationMode.BILINEAR, antialias=True),
        ToTensor(),
        Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
    ]
)


class GlobalAveragePool(nn.Module):
    def forward(self, features):
        # ResNet's 1×1 average pool is a spatial mean with a deterministic CUDA backward.
        return features.mean(dim=(-2, -1), keepdim=True)


class PairedResNet18(nn.Module):
    """Encode both sides with shared weights and classify ordered embeddings."""

    def __init__(self, weights: ResNet18_Weights | None):
        super().__init__()
        self.encoder = resnet18(weights=weights)
        features = self.encoder.fc.in_features
        self.encoder.avgpool = GlobalAveragePool()
        self.encoder.fc = nn.Identity()
        self.classifier = nn.Linear(2 * features, len(GRADE_CLASSES))

    def forward(self, front, back):
        encoded = self.encoder(torch.cat((front, back), dim=0))
        front_embedding, back_embedding = encoded.chunk(2, dim=0)
        return self.classifier(torch.cat((front_embedding, back_embedding), dim=1))


def image_tensor(path: Path) -> torch.Tensor:
    """Convert a whole rectified card to an RGB input tensor without cropping."""
    with Image.open(path) as image:
        if image.size != (WIDTH, HEIGHT):
            raise ValueError(f"{path}: expected a {WIDTH}×{HEIGHT} rectified card")
        return _TRANSFORM(image.convert("RGB"))


def save_checkpoint(path: Path, model: PairedResNet18, metadata: dict) -> None:
    """Atomically save portable tensor weights and versioned run metadata."""
    state = {name: tensor.detach().cpu() for name, tensor in model.state_dict().items()}
    with TemporaryDirectory(dir=path.parent) as folder:
        temporary = Path(folder) / path.name
        torch.save(
            {**CHECKPOINT_FORMAT, "state_dict": state, "training": metadata}, temporary
        )
        temporary.replace(path)


def read_checkpoint(
    checkpoint: Path | BinaryIO, device: str = "cpu"
) -> tuple[PairedResNet18, dict]:
    try:
        record = torch.load(checkpoint, map_location="cpu", weights_only=True)
    except (pickle.UnpicklingError, EOFError) as exc:
        raise ValueError("Unable to read paired model checkpoint") from exc
    if (
        not isinstance(record, dict)
        or any(record.get(key) != value for key, value in CHECKPOINT_FORMAT.items())
        or not isinstance(record.get("training"), dict)
        or not isinstance(record.get("state_dict"), dict)
    ):
        raise ValueError("Incompatible paired model checkpoint")
    model = PairedResNet18(weights=None)
    model.load_state_dict(record["state_dict"], strict=True)
    return model.to(device).eval(), record["training"]


@torch.inference_mode()
def predict_pair(
    model: PairedResNet18, front: Path, back: Path, device: str
) -> list[float]:
    inputs = [image_tensor(path).unsqueeze(0).to(device) for path in (front, back)]
    return model(*inputs).softmax(dim=1)[0].tolist()


def load_paired_model(checkpoint: Path, device: str = "cpu"):
    """Load a checkpoint and return the demo's front/back path predictor."""
    model, _ = read_checkpoint(checkpoint, device=device)

    def predict(front: Path, back: Path) -> dict:
        values = predict_pair(model, front, back, device)
        return {"probabilities": dict(zip(GRADE_CLASSES, values, strict=True))}

    return predict
