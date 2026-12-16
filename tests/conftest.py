"""Données de test synthétiques partagées."""

import numpy as np
import pandas as pd
import pytest


def make_ohlcv(closes, spread=1.0, start="2024-01-01", freq="4h") -> pd.DataFrame:
    """Construit un DataFrame OHLCV à partir d'une liste de clôtures."""
    closes = np.asarray(closes, dtype=float)
    opens = np.concatenate([[closes[0]], closes[:-1]])
    idx = pd.date_range(start, periods=len(closes), freq=freq, tz="UTC")
    return pd.DataFrame(
        {
            "open": opens,
            "high": np.maximum(opens, closes) + spread,
            "low": np.minimum(opens, closes) - spread,
            "close": closes,
            "volume": 1.0,
        },
        index=idx,
    )


@pytest.fixture
def ohlcv_factory():
    return make_ohlcv
