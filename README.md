# btc-paper-rapor

BTC strategy research and a paper-trading forward test (no real orders). Compares EMA, Donchian, RSI and Bollinger strategies on 3 years of Binance BTCUSDT (1h / 1d), with in-sample/out-of-sample halves and a regime filter (Kaufman ER).

## Run
    python3 arastir.py      # 1h research -> sonuc.md
    python3 arastir_1d.py   # 1d research -> sonuc_1d.md
    python3 bot.py          # paper forward test, logs to trades.log
    python3 grafik.py       # equity chart -> grafik.html
