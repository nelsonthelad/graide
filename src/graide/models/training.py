"""Train on frozen training pairs and select a checkpoint by validation loss."""

import os
import platform
import random
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path

import numpy as np
import torch
import torchvision
from PIL import __version__ as pillow_version
from torch.nn import functional as F
from torch.utils.data import DataLoader
from torchvision.models import ResNet18_Weights

from ..config import GRADE_CLASSES
from ..evaluation.artifacts import json_bytes, publish
from ..evaluation.metrics import label_counts
from .data import PairDataset, PreparedDataset
from .paired import PairedResNet18, save_checkpoint


@dataclass(frozen=True)
class TrainingConfig:
    seed: int = 42
    epochs: int = 15
    batch_size: int = 8
    learning_rate: float = 1e-4
    device: str = "cpu"
    scratch: bool = False


def _training_epoch(model, batches, optimizer, weights, device):
    model.train()
    loss_sum, weight_sum = 0.0, 0.0
    for front, back, target in batches:
        front, back, target = front.to(device), back.to(device), target.to(device)
        optimizer.zero_grad()
        logits = model(front, back)
        weighted_loss = F.cross_entropy(logits, target, weight=weights, reduction="sum")
        batch_weight = weights[target].sum()
        loss = weighted_loss / batch_weight
        if not isfinite(loss.item()):
            raise ValueError("Training loss is not finite")
        loss.backward()
        optimizer.step()
        loss_sum += weighted_loss.item()
        weight_sum += batch_weight.item()
    return loss_sum / weight_sum


@torch.inference_mode()
def _validation_loss(model, batches, device):
    model.eval()
    loss_sum = 0.0
    for front, back, target in batches:
        logits = model(front.to(device), back.to(device))
        loss_sum += F.cross_entropy(logits, target.to(device), reduction="sum").item()
    loss = loss_sum / len(batches.dataset)
    if not isfinite(loss):
        raise ValueError("Validation loss is not finite")
    return loss


def train(dataset: PreparedDataset, output: Path, config: TrainingConfig) -> bool:
    """Return whether a validation-selected checkpoint was produced."""
    if config.epochs < 1 or config.batch_size < 1 or not 0 <= config.seed < 2**32:
        raise ValueError(
            "Epochs and batch size must be positive and seed must be from 0 through 2^32 - 1"
        )
    if not isfinite(config.learning_rate) or config.learning_rate <= 0:
        raise ValueError("Learning rate must be positive and finite")

    training = dataset.samples["train"]
    validation = dataset.samples["val"]
    counts = label_counts(sample.psa_class for sample in training)
    observed = sum(count > 0 for count in counts.values())
    class_weights = {
        label: len(training) / (observed * count) if count else 0.0
        for label, count in counts.items()
    }
    report = {
        "schema_version": 1,
        "fingerprints": dataset.fingerprint,
        "configuration": {
            **asdict(config),
            "initialization": "random (smoke test)"
            if config.scratch
            else "IMAGENET1K_V1",
            "optimizer": "AdamW",
            "weight_decay": 0.01,
            "augmentation": "none",
            "checkpoint_selection": "minimum unweighted validation cross-entropy",
        },
        "versions": {
            "python": platform.python_version(),
            "torch": str(torch.__version__),
            "torchvision": str(torchvision.__version__),
            "pillow": pillow_version,
            "numpy": np.__version__,
            "cuda": torch.version.cuda,
        },
        "class_order": list(GRADE_CLASSES),
        "training_class_counts": counts,
        "class_weights": class_weights,
        "support": dataset.support(),
        "split_limitations": dataset.split["coverage"]["limitations"],
        "history": [],
        "best_epoch": None,
        "checkpoint": None,
    }
    output.mkdir(parents=True, exist_ok=False)
    report_path = output / "training.json"
    if not training or not validation:
        report.update(
            status="unavailable",
            reason="Eligible training and validation pairs are required",
        )
        publish(report_path, json_bytes(report))
        return False
    report["status"] = "running"
    publish(report_path, json_bytes(report))

    use_deterministic = torch.are_deterministic_algorithms_enabled()
    warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
    try:
        if config.device == "cuda":
            os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
            if not torch.cuda.is_available():
                raise ValueError("CUDA is unavailable in this runtime")
        random.seed(config.seed)
        np.random.seed(config.seed)
        torch.manual_seed(config.seed)
        torch.use_deterministic_algorithms(True)

        train_batches = DataLoader(
            PairDataset(training),
            batch_size=config.batch_size,
            shuffle=True,
            generator=torch.Generator().manual_seed(config.seed),
        )
        val_batches = DataLoader(PairDataset(validation), batch_size=config.batch_size)
        weights = None if config.scratch else ResNet18_Weights.IMAGENET1K_V1
        model = PairedResNet18(weights=weights).to(config.device)
        optimizer = torch.optim.AdamW(
            model.parameters(), lr=config.learning_rate, weight_decay=0.01
        )
        class_weights_tensor = torch.tensor(
            [class_weights[label] for label in GRADE_CLASSES], device=config.device
        )
        best_loss = float("inf")
        for epoch in range(1, config.epochs + 1):
            train_loss = _training_epoch(
                model, train_batches, optimizer, class_weights_tensor, config.device
            )
            val_loss = _validation_loss(model, val_batches, config.device)
            report["history"].append(
                {"epoch": epoch, "train_loss": train_loss, "validation_loss": val_loss}
            )
            if val_loss < best_loss:
                best_loss = val_loss
                report.update(best_epoch=epoch, checkpoint="best.pt")
                save_checkpoint(
                    output / "best.pt",
                    model,
                    {
                        "fingerprints": dataset.fingerprint,
                        "epoch": epoch,
                        "validation_loss": val_loss,
                        "configuration": report["configuration"],
                        "versions": report["versions"],
                    },
                )
            publish(report_path, json_bytes(report))
            print(
                f"Epoch {epoch}/{config.epochs}  train loss {train_loss:.4f}  validation loss {val_loss:.4f}",
                flush=True,
            )
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        report.update(
            status="interrupted" if isinstance(exc, KeyboardInterrupt) else "failed",
            reason=str(exc),
        )
        publish(report_path, json_bytes(report))
        raise
    finally:
        torch.use_deterministic_algorithms(use_deterministic, warn_only=warn_only)
    report["status"] = "complete"
    publish(report_path, json_bytes(report))
    return True
