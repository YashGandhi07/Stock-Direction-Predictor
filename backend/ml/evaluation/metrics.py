"""Evaluation metrics: never report accuracy alone."""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


@dataclass
class FoldMetrics:
    fold: int
    train_size: int
    test_size: int
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float | None
    confusion_matrix: list

    def to_dict(self):
        return asdict(self)


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray, y_proba: np.ndarray | None, fold: int, train_size: int) -> FoldMetrics:
    try:
        auc = roc_auc_score(y_true, y_proba[:, 1]) if y_proba is not None and len(np.unique(y_true)) > 1 else None
    except ValueError:
        auc = None
    return FoldMetrics(
        fold=fold,
        train_size=train_size,
        test_size=len(y_true),
        accuracy=accuracy_score(y_true, y_pred),
        precision=precision_score(y_true, y_pred, zero_division=0),
        recall=recall_score(y_true, y_pred, zero_division=0),
        f1=f1_score(y_true, y_pred, zero_division=0),
        roc_auc=auc,
        confusion_matrix=confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
    )
