# Automatisches Aktien-Screening

Laeuft per GitHub Actions alle 10 Minuten an Handelstagen (Mo–Fr).
Das Skript prueft die Berliner Zeit selbst und arbeitet nur in den
Handelsfenstern: DAX 09:00–17:30, US 15:30–22:00, Schlusslauf ab 22:00.
Ausserhalb beendet es sich sofort.

## Spuren (klar getrennt)

- **Pullback im Aufwaertstrend** (S&P 500 + Nasdaq-100, Ueberschneidungen einmal):
  Schluss ueber SMA50 ueber SMA200, 5–10 % unter dem 20-Tage-Hoch,
  hoechstens 3 % ueber SMA50, RSI 40–60, stabilisierende Kerze.
- **Goersch-Setup**: gleicher Aufwaertstrend, 3–10 % Ruecksetzer,
  Schluss ueber dem Vortageshoch, Sektor (3-Monats-Rendite des Sektor-ETF,
  RSL-Naeherung) in der staerkeren Haelfte. Ziele 1:1 und 2:1.
- **Fruehe Trendwende** (unbestaetigt, Gegentrend, max. 3 pro Lauf):
  mind. 15 % unter 52-Wochen-Hoch, SMA20 zurueckeroebert, hoeheres Tief,
  RSI 40–65, noch unter SMA200.
- **DAX-Pullback**: DAX 40 (Xetra-Symbole, `.DE`), gleiche Pullback-Kriterien.
- **Trendwende-Watchlist**: feste Signal-/Invalidierungsmarken in
  `watchlist.json` (Tagesschluss-Basis).

## Marktfilter

US: SPY **und** RSP ueber SMA50 und VIX unter 20, sonst keine
handelbaren Pullback-/Goersch-Treffer (Fruehe Trendwende wird trotzdem
ausgewiesen). DAX: DAX ueber SMA50 und VDAX unter 20.
SPY/QQQ/DIA/RSP und VIX stehen in jedem Bericht.

## Meldungen

- Jeder Lauf schreibt `reports/latest.md` (+ Zeitstempel-Datei) und
  committet Bericht und `state.json` ins Repo.
- Nur bei **neuen** handelbaren Treffern (Dedupe pro Tag in `state.json`)
  wird ein GitHub-Issue erstellt – GitHub schickt dafuer eine
  E-Mail-/App-Benachrichtigung, wenn du das Repo beobachtest (Watch).
- Keine Treffer = kein Issue, also Stille wie bisher.

## Daten und Grenzen

- Quelle: Yahoo Finance Chart-API, inoffiziell und ggf. verzoegert;
  kein Echtzeit-Feed, keine Xetra-Schlussauktion.
- SentiSense ist hier **nicht** angebunden (kein API-Key im Repo);
  Stimmung laeuft ueber VIX/VDAX und den Marktfilter.
- GitHub-Cron ist nicht minutengenau und kann Laeufe verzoegern
  oder unter Last auslassen; an Feiertagen findet das Skript schlicht
  keine neue Kerze bzw. keine Treffer.
- Universum in `universe_us.csv` (Stand: Erstellung, S&P 500 +
  Nasdaq-100 von Wikipedia); DAX-Liste in `screener.py`.
  Nach Index-Reviews aktualisieren.
- Keine Anlageberatung, keine Orders.

## Kosten

- **Oeffentliches Repo:** GitHub Actions unbegrenzt kostenlos,
  aber Code, Watchlist-Marken und Berichte sind fuer jeden sichtbar.
- **Privates Repo:** 2.000 kostenlose Minuten/Monat (Free-Plan).
  Alle 10 Minuten an Handelstagen sprengt das deutlich; dann Takt
  auf z. B. stuendlich oder nur Schlusslauf reduzieren.

## Lokal testen

```bash
python3 screener.py --mode us --force --limit 30
python3 screener.py --mode dax --force
python3 -m pytest tests/   # optional, falls pytest vorhanden
```
