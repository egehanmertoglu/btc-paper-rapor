"""Backtest sermaye eğrileri (bot.py kuralları, %0.1 komisyon) -> bt_grafik.html
mini: cd ~/ajan-ordusu && uv run python ~/btc-arastirma/bt_grafik.py"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import arastir as A
import plotly.graph_objects as go
SINYAL = "--sinyal" in sys.argv  # stop/hedef yok, tam sermaye, sadece çıkış sinyali
from plotly.subplots import make_subplots

A.TFMS["1d"] = 86_400_000
for n, (ent, ext) in list(A.BASE_S.items()):
    A.VARYANT[n + " |long"] = (lambda s, i, e=ent: s["c"][i] > 0 and e(s, i), ext)
ts = lambda k, i: datetime.fromtimestamp(k[i][0] / 1000, timezone.utc)
f = make_subplots(rows=3, cols=1, vertical_spacing=0.07, subplot_titles=(
    "GÜNLÜK 2017-2026: sermaye (2000$ başlangıç) — Donchian long-only = yeni bot", "1 SAATLİK 3 yıl", "15 DAKİKALIK 3 yıl"))
for row, tf, yil, adlar in ((1, "1d", 10, ["donchian |long", "donch+hacim |long", "donch+trend |long", "bollinger", "rsi+sma200", "ema20/50"]),
                            (2, "1h", 3, list(A.BASE_S)), (3, "15m", 3, list(A.BASE_S))):
    A.YIL = yil
    k = A.veri(tf)
    hes, lg = A.kos(k, 0.001, adlar, SINYAL)
    for a in adlar:
        eq, xs, ys = A.START, [ts(k, 210)], [A.START]
        for _, p, _, ci in sorted(lg[a], key=lambda t: t[3]):
            eq += p; xs.append(ts(k, ci)); ys.append(eq)
        pk = dd = 0
        for y in ys:
            pk = max(pk, y); dd = max(dd, 1 - y / pk)
        kz = sum(p > 0 for _, p, *_ in lg[a])
        print(f"{tf:4s} {a:20s} toplam {100 * (ys[-1] / A.START - 1):+8.0f}%  işlem {len(lg[a]):5d}  kazanma %{100 * kz / max(1, len(lg[a])):3.0f}  maxDD %{100 * dd:3.0f}")
        f.add_scatter(x=xs, y=ys, mode="lines", name=f"{tf} {a} ({100 * (ys[-1] / A.START - 1):+.0f}%, DD {100 * dd:.0f}%)", legendgroup=tf, row=row, col=1)
    q = A.START / float(k[210][4])  # al-ve-tut: tüm sermaye BTC
    st = max(1, len(k) // 2000)
    print(f"{tf:4s} al-ve-tut            toplam {100 * (float(k[-1][4]) / float(k[210][4]) - 1):+8.0f}%")
    f.add_scatter(x=[ts(k, i) for i in range(210, len(k), st)], y=[q * float(k[i][4]) for i in range(210, len(k), st)],
                  mode="lines", name=f"{tf} al-ve-tut", line=dict(dash="dot", color="gray"), legendgroup=tf, row=row, col=1)
    f.update_yaxes(type="log", title_text="$ (log)", row=row, col=1)
f.update_layout(template="plotly_dark", height=1500, title="BTC backtest — " + ("STOP/HEDEF YOK, tam sermaye, sadece çıkış sinyali" if SINYAL else "2×ATR stop / 3×ATR hedef, %1 risk") + ", %0.1 komisyon")
out = Path(__file__).parent / ("bt_grafik_sinyal.html" if SINYAL else "bt_grafik.html")
f.write_html(out, include_plotlyjs="cdn")
print(out)
