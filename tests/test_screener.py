import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from screener import classify, rsi, sma

def ind(**kw):
    base = dict(date="2027-01-04", close=100.0, prev_close=99.0, open=99.0,
                high=101.0, low=98.5, prev_high=99.5, prev_low=97.0,
                sma20=98.0, sma50=98.5, sma200=90.0, rsi=50.0,
                high20=107.0, high20_prev=107.0, high52=120.0, low10=96.0,
                ret_1m=0.0, ret_3m=0.0, green=True, higher_low=True)
    base.update(kw); return base

def test_pullback():
    setups = [s for s, _, _ in classify(ind())]
    assert "Pullback" in setups

def test_goersch_needs_sector():
    assert "Goersch" in [s for s, _, _ in classify(ind(), sector_strong=True)]
    assert "Goersch" not in [s for s, _, _ in classify(ind(), sector_strong=False)]

def test_no_pullback_below_sma50():
    assert "Pullback" not in [s for s, _, _ in classify(ind(close=97.0))]

def test_early_trend_reversal():
    setups = [s for s, _, _ in classify(ind(close=80.0, sma20=78.0, sma50=85.0,
                                            sma200=95.0, high20=88.0, high52=110.0))]
    assert "Fruehe Trendwende" in setups

def test_indicators():
    assert sma([1, 2, 3, 4], 2) == 3.5
    assert rsi(list(range(1, 30))) == 100.0
