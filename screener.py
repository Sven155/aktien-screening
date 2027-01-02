#!/usr/bin/env python3
"""Automatisches Aktien-Screening (Pullback / Goersch / Fruehe Trendwende / DAX).

Datenquelle: Yahoo Finance Chart-API (inoffiziell, kann verzoegert sein).
Keine Anlageberatung, keine Orderausfuehrung.
"""
import argparse, csv, json, math, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
ROOT = os.path.dirname(os.path.abspath(__file__))
SECTOR_ETF = {
    "Information Technology": "XLK", "Technology": "XLK", "Health Care": "XLV",
    "Financials": "XLF", "Consumer Discretionary": "XLY", "Consumer Staples": "XLP",
    "Energy": "XLE", "Industrials": "XLI", "Materials": "XLB",
    "Communication Services": "XLC", "Utilities": "XLU", "Real Estate": "XLRE",
}
DAX = "ADS AIR ALV BAS BAYN BEI BMW BNR CBK CON DB1 DBK DHL DTE DTG ENR EOAN FRE G1A G24 HEN3 HNR1 HOT IFX MBG MRK MTX MUV2 P911 QIA RHM RWE SAP SHL SIE SRT3 SY1 VNA VOW3 ZAL".split()

def fetch(symbol, rng="2y", min_rows=210):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(symbol) + f"?range={rng}&interval=1d&includePrePost=false")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.load(r)
    res = data["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    rows = []
    for i, ts in enumerate(res["timestamp"]):
        vals = [q[k][i] for k in ("open", "high", "low", "close")]
        if any(v is None for v in vals):
            continue
        rows.append({"date": datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                     "open": vals[0], "high": vals[1], "low": vals[2], "close": vals[3]})
    if len(rows) < min_rows:
        raise ValueError(f"{symbol}: nur {len(rows)} Kerzen")
    return rows

def sma(vals, n): return sum(vals[-n:]) / n

def rsi(closes, n=14):
    gains, losses = [], []
    for a, b in zip(closes[-n-1:-1], closes[-n:]):
        d = b - a; gains.append(max(d, 0)); losses.append(max(-d, 0))
    if sum(losses) == 0: return 100.0
    rs = (sum(gains)/n) / (sum(losses)/n)
    return 100 - 100/(1+rs)

def indicators(rows):
    c = [r["close"] for r in rows]; h = [r["high"] for r in rows]; l = [r["low"] for r in rows]
    return {
        "date": rows[-1]["date"], "close": c[-1], "prev_close": c[-2],
        "open": rows[-1]["open"], "high": h[-1], "low": l[-1],
        "prev_high": h[-2], "prev_low": l[-2],
        "sma20": sma(c, 20), "sma50": sma(c, 50), "sma200": sma(c, 200),
        "rsi": rsi(c), "high20": max(h[-20:]), "high20_prev": max(h[-21:-1]),
        "high52": max(h[-252:]), "low10": min(l[-10:]),
        "ret_1m": c[-1]/c[-22]-1, "ret_3m": c[-1]/c[-64]-1,
        "green": c[-1] > rows[-1]["open"] or c[-1] > c[-2],
        "higher_low": l[-1] > min(l[-6:-1]),
    }

def pct(a, b): return (a/b - 1) * 100

def classify(ind, sector_strong=True):
    """Gibt Liste von (Setup, Begruendung, Stop) zurueck."""
    out = []
    p, s50, s200 = ind["close"], ind["sma50"], ind["sma200"]
    pullback = -pct(p, ind["high20"])          # % unter 20-Tage-Hoch
    pullback_prev = -pct(ind["prev_close"], ind["high20_prev"])
    uptrend = p > s50 > s200
    dist_sma50 = pct(p, s50)
    # Pullback im Aufwaertstrend
    if (uptrend and 5 <= pullback <= 10 and 0 <= dist_sma50 <= 3
            and 40 <= ind["rsi"] <= 60 and ind["green"]):
        out.append(("Pullback", f"{pullback:.1f}% unter 20T-Hoch, {dist_sma50:+.1f}% ueber SMA50, RSI {ind['rsi']:.0f}",
                    min(ind["low10"], s50) * 0.995))
    # Goersch: Ausbruch ueber Vortageshoch nach 3-10% Ruecksetzer
    if (uptrend and 3 <= pullback_prev <= 10 and p > ind["prev_high"] and sector_strong):
        out.append(("Goersch", f"Schluss ueber Vortageshoch {ind['prev_high']:.2f} nach {pullback_prev:.1f}% Ruecksetzer, Sektor stark",
                    ind["prev_low"] * 0.995))
    # Fruehes Trendwendesignal (unbestaetigt, Gegentrend)
    below52 = -pct(p, ind["high52"])
    if (below52 >= 15 and p > ind["sma20"] and ind["higher_low"]
            and 40 <= ind["rsi"] <= 65 and p < s200):
        out.append(("Fruehe Trendwende", f"{below52:.0f}% unter 52W-Hoch, SMA20 zurueckeroebert, hoeheres Tief, RSI {ind['rsi']:.0f}",
                    ind["low10"] * 0.995))
    return out

def load_universe():
    with open(os.path.join(ROOT, "universe_us.csv"), newline="") as f:
        return list(csv.DictReader(f))

def load_watchlist():
    path = os.path.join(ROOT, "watchlist.json")
    if not os.path.exists(path): return []
    with open(path) as f: return json.load(f)

def market_filter():
    info, ok = {}, True
    for sym in ("SPY", "QQQ", "DIA", "RSP"):
        ind = indicators(fetch(sym))
        info[sym] = {"close": round(ind["close"], 2), "sma50": round(ind["sma50"], 2),
                     "above_sma50": ind["close"] > ind["sma50"]}
    try:
        vix = indicators(fetch("^VIX", "6mo", min_rows=30))["close"]
    except Exception:
        vix = None
    info["VIX"] = round(vix, 2) if vix else None
    # Filter offen: SPY und RSP ueber SMA50 und VIX unter 20
    ok = info["SPY"]["above_sma50"] and info["RSP"]["above_sma50"] and (vix is None or vix < 20)
    return ok, info

def sector_strength():
    """Sektor-ETFs nach 3-Monats-Rendite; obere Haelfte = stark (RSL-Naeherung)."""
    rets = {}
    for etf in sorted(set(SECTOR_ETF.values())):
        try: rets[etf] = indicators(fetch(etf))["ret_3m"]
        except Exception: pass
    ranked = sorted(rets, key=rets.get, reverse=True)
    return set(ranked[:len(ranked)//2]), {k: round(v*100, 1) for k, v in rets.items()}

def scan(symbols, sector_of, strong_etfs, workers=12):
    hits, errors = [], 0
    def job(sym):
        return sym, indicators(fetch(sym))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(job, s): s for s in symbols}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                _, ind = fut.result()
            except Exception:
                errors += 1; continue
            etf = SECTOR_ETF.get(sector_of.get(sym, ""), None)
            for setup, why, stop in classify(ind, sector_strong=(etf in strong_etfs if etf else True)):
                risk = ind["close"] - stop
                hits.append({"symbol": sym, "setup": setup, "close": round(ind["close"], 2),
                             "date": ind["date"], "why": why, "stop": round(stop, 2),
                             "target1": round(ind["close"] + risk, 2),
                             "target2": round(ind["close"] + 2*risk, 2),
                             "rsi": round(ind["rsi"], 1)})
    return hits, errors

def watchlist_check():
    out = []
    for w in load_watchlist():
        try: ind = indicators(fetch(w["symbol"]))
        except Exception as e:
            out.append({**w, "error": str(e)}); continue
        status = "offen"
        if w.get("signal_above") and ind["close"] > w["signal_above"]: status = "SIGNAL (Schluss ueber Marke)"
        if w.get("invalidation_below") and ind["close"] < w["invalidation_below"]: status = "INVALIDIERT (Schluss unter Marke)"
        out.append({**w, "close": round(ind["close"], 2), "date": ind["date"], "status": status})
    return out

def in_window(now, start, end):
    return start <= now.strftime("%H:%M") <= end

def modes_for(now):
    """Alle aktiven Modi zur Berliner Zeit.

    DAX (09:00-17:30) und US (15:30-22:00) ueberlappen nachmittags,
    deshalb eine Liste statt eines einzelnen Modus. Der Schlusslauf
    laeuft erst ab 22:05, damit die US-Tageskerze abgeschlossen ist.
    """
    if now.weekday() >= 5:
        return []
    modes = []
    if in_window(now, "09:00", "17:30"): modes.append("dax")
    if in_window(now, "15:30", "21:59"): modes.append("us")
    if in_window(now, "22:05", "22:40"): modes.append("close")
    return modes

def run_mode(mode, args, now):
    """Ein Screening-Lauf; gibt (Bericht, neue Treffer) zurueck."""

    result = {"run_at_berlin": now.isoformat(timespec="seconds"), "mode": mode, "hits": []}
    if mode in ("us", "close"):
        open_filter, minfo = market_filter()
        strong, srets = sector_strength()
        result["market_filter_open"] = open_filter
        result["market"] = minfo; result["sector_3m_pct"] = srets
        universe = load_universe()
        if args.limit: universe = universe[:args.limit]
        sector_of = {r["symbol"]: r["sector"] for r in universe}
        hits, errors = scan([r["symbol"] for r in universe], sector_of, strong)
        # Fruehe Trendwende: max. 3, staerkste zuerst (RSI naehe 55, groesserer Abstand zum 52W-Hoch)
        early = sorted([h for h in hits if h["setup"] == "Fruehe Trendwende"],
                       key=lambda h: abs(h["rsi"] - 55))[:3]
        hits = [h for h in hits if h["setup"] != "Fruehe Trendwende"] + early
        result["hits"] = sorted(hits, key=lambda h: (h["setup"], h["symbol"]))
        result["errors"] = errors
        result["watchlist"] = watchlist_check()
        result["actionable"] = [h for h in result["hits"]
                                if open_filter or h["setup"] == "Fruehe Trendwende"]
    if mode == "dax":
        dax_ind = indicators(fetch("^GDAXI"))
        try: vdax = indicators(fetch("^VDAXI", "6mo", min_rows=30))["close"]
        except Exception: vdax = None
        open_filter = dax_ind["close"] > dax_ind["sma50"] and (vdax is None or vdax < 20)
        result["market_filter_open"] = open_filter
        result["market"] = {"DAX": round(dax_ind["close"], 2), "DAX_SMA50": round(dax_ind["sma50"], 2),
                            "VDAX": round(vdax, 2) if vdax else None}
        hits, errors = scan([s + ".DE" for s in DAX], {}, set())
        result["hits"] = [h for h in hits if h["setup"] == "Pullback"]
        for h in result["hits"]: h["setup"] = "DAX-Pullback"
        result["errors"] = errors
        result["actionable"] = result["hits"] if open_filter else []

    # Dedupe: gleiches Setup+Symbol am selben Tag nur einmal melden
    state_path = os.path.join(ROOT, "state.json")
    state = {}
    if os.path.exists(state_path):
        with open(state_path) as f: state = json.load(f)
    today = now.date().isoformat()
    seen = set(state.get(today, []))
    new = [h for h in result["actionable"] if f'{h["setup"]}:{h["symbol"]}' not in seen]
    result["new_actionable"] = new
    state = {today: sorted(seen | {f'{h["setup"]}:{h["symbol"]}' for h in new})}
    with open(state_path, "w") as f: json.dump(state, f, indent=1)

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    stamp = now.strftime("%Y-%m-%d_%H%M")
    with open(os.path.join(ROOT, "reports", f"{stamp}_{mode}.json"), "w") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    with open(os.path.join(ROOT, "reports", "latest.json"), "w") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)

    lines = [f"# Screening {mode.upper()} – {now:%d.%m.%Y %H:%M} Uhr (Berlin)", "",
             f"Marktfilter: {'OFFEN' if result['market_filter_open'] else 'GESCHLOSSEN'}  ",
             f"Markt: `{json.dumps(result['market'], ensure_ascii=False)}`", ""]
    if result["hits"]:
        lines += ["| Setup | Symbol | Schluss | Stop | Ziel 1 (1:1) | Ziel 2 (2:1) | Begruendung |",
                  "|---|---|---|---|---|---|---|"]
        for h in result["hits"]:
            lines.append(f"| {h['setup']} | {h['symbol']} | {h['close']} | {h['stop']} | "
                         f"{h['target1']} | {h['target2']} | {h['why']} |")
    else:
        lines.append("Keine Treffer.")
    if result.get("watchlist"):
        lines += ["", "## Trendwende-Watchlist", ""]
        for w in result["watchlist"]:
            lines.append(f"- {w['symbol']}: {w.get('close','?')} – {w.get('status','Fehler')}")
    lines += ["", "_Daten: Yahoo Finance (inoffiziell, ggf. verzoegert). Keine Anlageberatung._"]
    report = "\n".join(lines)
    with open(os.path.join(ROOT, "reports", f"{stamp}_{mode}.md"), "w") as f: f.write(report)
    with open(os.path.join(ROOT, "reports", "latest.md"), "w") as f: f.write(report)
    print(report)
    return report, new

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["auto", "us", "dax", "close"], default="auto")
    ap.add_argument("--limit", type=int, default=0, help="nur erste N US-Titel (Test)")
    ap.add_argument("--force", action="store_true", help="Zeitfenster ignorieren")
    args = ap.parse_args()
    now = datetime.now(BERLIN)
    if args.mode == "auto":
        modes = modes_for(now)
        if not modes:
            print(f"Ausserhalb der Handelszeiten ({now:%H:%M} Berlin), kein Lauf."); return
    elif not args.force and now.weekday() >= 5:
        print("Wochenende, kein Lauf."); return
    else:
        modes = [args.mode]
    # Signal fuer die GitHub-Action: Issue nur bei neuen, handelbaren
    # Treffern; bei mehreren Modi (DAX+US-Ueberlappung) gesammelt,
    # damit ein Modus ohne Treffer den Alert des anderen nicht loescht.
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    alert_path = os.path.join(ROOT, "reports", "alert.md")
    if os.path.exists(alert_path):
        os.remove(alert_path)
    alerts = []
    for mode in modes:
        report, new = run_mode(mode, args, now)
        if new:
            alerts.append(report + "\n\nNeue Treffer: " +
                          ", ".join(f'{h["setup"]} {h["symbol"]}' for h in new))
    if alerts:
        with open(alert_path, "w") as f:
            f.write("\n\n---\n\n".join(alerts))
        print(f"\nALERT: neue handelbare Treffer in {len(alerts)} Modus/Modi")

if __name__ == "__main__":
    main()
