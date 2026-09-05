"""Walk-forward (expanding window) time-series cross-validation.

Standard k-fold shuffles rows randomly, which for a time series means training
on the future and testing on the past -- a subtle but fatal leak. Walk-forward
splits instead always train on a contiguous past block and test on the block
immediately after it, mimicking how the model would actually be used.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Fold:
    train_idx: np.ndarray
    test_idx: np.ndarray


def walk_forward_splits(n_samples: int, n_splits: int = 5, min_train_size: int | None = None, gap: int = 0) -> list[Fold]:
    """Generate `n_splits` expanding-window folds over `n_samples` ordered rows.

    `gap` rows are dropped between train and test to avoid boundary leakage from
    labels whose horizon overlaps the split point (e.g. a 5-day-ahead label
    computed near the edge of the train block).
    """
    if min_train_size is None:
        min_train_size = n_samples // (n_splits + 1)

    remaining = n_samples - min_train_size - gap
    if remaining <= 0:
        raise ValueError("Not enough samples for the requested min_train_size/n_splits")
    test_size = remaining // n_splits

    folds = []
    train_end = min_train_size
    for _ in range(n_splits):
        test_start = train_end + gap
        test_end = test_start + test_size
        if test_end > n_samples:
            break
        folds.append(
            Fold(
                train_idx=np.arange(0, train_end),
                test_idx=np.arange(test_start, test_end),
            )
        )
        train_end = test_end  # next train block absorbs this test block
    return folds
