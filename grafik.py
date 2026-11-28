"""BTC paper forward test grafiği: trades.log -> grafik.html (strateji PnL eğrileri + BTC + işlemler).
cd ~/ajan-ordusu && uv run python ~/btc-paper-rapor/grafik.py"""
import re
from datetime import datetime
from pathlib import Path

import plotly.graph_objects as go
from plotly.subplots import make_subplots

D = Path(__file__).parent
T = lambda s: datetime.strptime("2026-" + s, "%Y-%m-%d %H:%M:%S")
skor = re.compile(r"^(\d\d-\d\d \d\d:\d\d:\d\d) === SKOR \S+ BTC (\d+) \| al-ve-tut: ([+-][\d.]+)\$")
sat = re.compile(r"^(\d\d-\d\d \d\d:\d\d:\d\d)\s{3}(\S+ \d+[mh])\s+([+-][\d.]+)\$")
islem = re.compile(r"^(\d\d-\d\d \d\d:\d\d:\d\d) (AÇ|KAPAT) (\S+ \d+[mh]) (LONG|SHORT).*?@ (\d+)(?:.*pnl ([+-][\d.]+)\$)?")

btc, bh, pnl, ops = [], [], {}, []
for ln in (D / "trades.log").read_text().splitlines():
    if m := skor.match(ln):
        t = T(m[1]); btc.append((t, int(m[2]))); bh.append((t, float(m[3])))
    elif m := sat.match(ln):
        pnl.setdefault(m[2], []).append((T(m[1]), float(m[3])))
    elif m := islem.match(ln):
        ops.append((T(m[1]), m[2], m[3], m[4], int(m[5]), m[6]))
assert btc and pnl, "log biçimi değişmiş: SKOR satırı bulunamadı"

f = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.6, 0.4], vertical_spacing=0.05,
                  subplot_titles=("Strateji kâr/zarar ($, her biri 2000$ sanal)", "BTC fiyatı ve işlemler"))
for k, v in sorted(pnl.items(), key=lambda kv: -kv[1][-1][1]):
    if any(y for _, y in v):  # hiç işlem yapmayanlar düz 0, kalabalık etmesin
        f.add_scatter(x=[a for a, _ in v], y=[b for _, b in v], name=f"{k} ({v[-1][1]:+.2f}$)", mode="lines", row=1, col=1)
f.add_scatter(x=[a for a, _ in bh], y=[b for _, b in bh], name=f"al-ve-tut ({bh[-1][1]:+.2f}$)",
              line=dict(dash="dot", color="gray"), row=1, col=1)
f.add_scatter(x=[a for a, _ in btc], y=[b for _, b in btc], name="BTC", line=dict(color="orange"), row=2, col=1)
for tur, sem, renk in [("AÇ", "triangle-up", "green"), ("KAPAT", "x", "red")]:
    o = [x for x in ops if x[1] == tur]
    f.add_scatter(x=[x[0] for x in o], y=[x[4] for x in o], mode="markers", name=tur,
                  marker=dict(symbol=sem, size=10, color=renk),
                  text=[f"{x[2]} {x[3]}" + (f" pnl {x[5]}$" if x[5] else "") for x in o], row=2, col=1)
f.update_layout(template="plotly_dark", height=850, title=f"BTC paper forward test — son: {btc[-1][0]:%d.%m %H:%M}, {len(ops)} kayıt")
f.write_html(D / "grafik.html", include_plotlyjs="cdn")
print(D / "grafik.html", len(pnl), "strateji", len(ops), "işlem kaydı")
