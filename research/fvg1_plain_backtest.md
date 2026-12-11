# FVG1 plain backtest: 3 months, GBP/USD and EUR/USD (research only)

Run 11 Dec 2026 on Twelve Data 15-minute candles, 9 Sep to 11 Dec 2026 (68 trading days per pair).
Question: what if you take FVG1 in its own direction as soon as it forms, with no sweep (raid) check and no DXY check?

Rules: FVG1 = first 15m gap whose first candle starts 07:00-10:00 UK. Stop 1 pip beyond candle 1. Anything still open is closed at 12:00 UK. 1 pip cost per trade.
Only 15m candles: when stop and target fall in the same candle it counts as a loss. No spread or slippage beyond the 1 pip.

| Version | Pair | Trades | Win % | Net pips | Avg pips | Net R |
|---|---|---|---|---|---|---|
| Market entry, 2R | GBP/USD | 63 | 16 | -19 | -0.3 | -3.2 |
| Market entry, 2R | EUR/USD | 65 | 14 | +135 | +2.1 | +9.8 |
| Market entry, 2R | Both | 128 | 15 | +116 | +0.9 | +6.6 |
| Market entry, 1R | Both | 128 | 37 | +65 | +0.5 | -3.7 |
| Limit at gap edge, 2R | Both | 97 (31 no fill) | 22 | +112 | +1.2 | +7.5 |
| Limit at gap edge, 1R | Both | 97 (31 no fill) | 47 | +29 | +0.3 | -1.4 |

Market entry at 2R: over half the trades (67 of 128) hit neither target nor stop by 12:00.

Reading: about break-even (+0.05R a trade at market, 2R). All the profit came from EUR/USD; GBP/USD lost. Three months is too short to say whether that split is real.
Compared with the filtered rule's 5-year backtest (about +0.86 pips a trade, about 50 trades a year, 47% wins at 2R), this has a similar pip average but about 2 trades a day, so far more cost and longer losing runs.

Files: fvg1_plain_backtest.py (the backtest) and fvg1_plain_backtest_trades.csv (one row per pair per day: A = market entry, B = limit; 1/2 = target in R).
The raw candles were not committed. To rerun, refetch the six 15min files (GBP/USD and EUR/USD; start/end dates 2026-09-10 to 2026-10-11, 2026-10-10 to 2026-11-11, 2026-11-10 to 2026-12-12; outputsize 5000) into one folder as GBPUSD_a/b/c.txt and EURUSD_a/b/c.txt, then:
python3 -B research/fvg1_plain_backtest.py <folder> --csv research/fvg1_plain_backtest_trades.csv
