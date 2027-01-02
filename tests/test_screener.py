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

from datetime import datetime
from zoneinfo import ZoneInfo
from screener import modes_for

def _berlin(day, hh, mm):
    return datetime(2027, 1, day, hh, mm, tzinfo=ZoneInfo("Europe/Berlin"))

def test_modes_overlap_dax_us():
    # Montag 04.01.2027: nachmittags muessen DAX und US beide laufen
    assert modes_for(_berlin(4, 9, 0)) == ["dax"]
    assert modes_for(_berlin(4, 15, 30)) == ["dax", "us"]
    assert modes_for(_berlin(4, 17, 30)) == ["dax", "us"]
    assert modes_for(_berlin(4, 17, 40)) == ["us"]
    assert modes_for(_berlin(4, 21, 50)) == ["us"]

def test_modes_close_run():
    assert modes_for(_berlin(4, 22, 0)) == []
    assert modes_for(_berlin(4, 22, 10)) == ["close"]
    assert modes_for(_berlin(4, 22, 40)) == ["close"]
    assert modes_for(_berlin(4, 22, 50)) == []

def test_modes_weekend():
    assert modes_for(_berlin(2, 16, 0)) == []  # Samstag
