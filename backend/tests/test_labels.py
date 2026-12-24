"""Label tests: a row whose future close is unknown must not be trained on."""
import pandas as pd
import pytest

from backend.ml.features.build import DEFAULT_HORIZONS, build_dataset, build_labels
from backend.tests.test_no_leakage import _make_prices


def test_labels_compare_against_the_close_h_rows_ahead():
    prices = pd.DataFrame({"close": [10.0, 11.0, 9.0, 9.0]})

    labels = build_labels(prices, horizons=(1,))["target_1d"]

    assert labels.iloc[:3].tolist() == [1, 0, 0]
    assert labels.isna().tolist() == [False, False, False, True]


@pytest.mark.parametrize("horizon", DEFAULT_HORIZONS)
def test_dataset_ends_at_the_last_row_with_a_known_outcome(horizon):
    prices = _make_prices(n=200)

    dataset = build_dataset(prices, horizons=(horizon,))

    assert dataset.index[-1] == prices.index[-1 - horizon]
    assert not dataset.isna().any(axis=None)
