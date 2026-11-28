"""Günlük (1d) BTC testi: aynı bot.py kuralları + long-only varyantları, 2017-08'den bugüne (birden çok boğa/ayı döngüsü).
Hipotez (önceden yazıldı): gün içi kurallar komisyonda eriyor; düşük işlem sıklığı + trend takibi günlükte daha iyi olmalı.
python3 arastir_1d.py -> sonuc_1d.md"""
import arastir as A

A.TFMS["1d"] = 86_400_000
A.YIL = 10  # Binance BTCUSDT 2017-08-17'de başlar; öncesi boş döner
for n, (ent, ext) in list(A.BASE_S.items()):
    A.VARYANT[n + " |long"] = (lambda s, i, e=ent: s["c"][i] > 0 and e(s, i), ext)  # ayna seride c<0 -> short kapalı
for n in [n for n in A.VARYANT if "|yatay" in n or "|trend" in n]:
    del A.VARYANT[n]

k = A.veri("1d")
md = [f"# BTC 1d ({len(k)} mum), komisyon senaryoları; 1.yarı / 2.yarı ayrı\n"]
orta = 210 + (len(k) - 210) // 2
for a0, a1, ad in ((210, orta, "1.yarı"), (orta, len(k) - 1, "2.yarı")):
    md.append(f"al-ve-tut {ad}: {100 * A.bh_pnl(float(k[a0][4]), float(k[a1][4])) / A.START:+.1f}%\n")
for fee in (0.001, 0.0004):
    hes, lg = A.kos(k, fee, list(A.VARYANT))
    md.append(f"\n## komisyon %{fee * 100:g}\n\n| strateji | 1.yarı n | net% | PF | 2.yarı n | net% | PF | maxDD% | toplam% |\n|---|---|---|---|---|---|---|---|---|\n")
    for a in A.VARYANT:
        o1, o2 = A.ozet(lg[a], 0, orta), A.ozet(lg[a], orta, 10**9)
        md.append(f"| {a} | {o1['n']} | {o1['pct']:+} | {o1['PF']} | {o2['n']} | {o2['pct']:+} | {o2['PF']} | {o2['maxDD_pct']} | {100 * (hes[a]['eq'] / A.START - 1):+.1f} |\n")
(A.OUT / "sonuc_1d.md").write_text("".join(md))
print("".join(md))
