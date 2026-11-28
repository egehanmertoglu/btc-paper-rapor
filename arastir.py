"""BTC strateji araştırması: bot.py'deki AYNI kurallar, 3 yıllık Binance verisi, komisyon senaryoları,
rejim (Kaufman verimlilik oranı) ayrımı ve önceden sabitlenmiş iyileştirmeler. Parametre taraması YOK (overfit).
python3 arastir.py  ->  sonuc.md + sonuc.json (veri önbelleği: veri_<tf>.json)"""
import json
import time
import urllib.request
from pathlib import Path

src = (Path.home() / "btc-paper" / "bot.py").read_text()
exec(src[:src.index("FRESH = ")])  # bot.py ile birebir aynı strateji/komisyon/pozisyon kodu (canlı döngü hariç)
OUT = Path(__file__).parent  # bot.py'nin D/LOG'u exec ile buraya düşer; log() sadece live=True'da yazar

YIL, ER_N, ER_ESIK = 3, 20, 0.30  # ER eşiği literatür ön değeri, optimize EDİLMEDİ
TFMS = {"15m": 900_000, "1h": 3_600_000}


def veri(tf):
    f = OUT / f"veri_{tf}.json"
    if f.exists():
        return json.loads(f.read_text())
    son = int(time.time() * 1000)
    t, k = son - YIL * 365 * 86_400_000, []
    while t < son:
        u = f"https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval={tf}&startTime={t}&limit=1000"
        b = json.load(urllib.request.urlopen(u, timeout=30))
        if not b:
            break
        k += b
        t = b[-1][0] + TFMS[tf]
        time.sleep(0.2)
    k = k[:-1]  # açık mum
    f.write_text(json.dumps(k))
    return k


def er(c, i, n=ER_N):
    yol = sum(abs(c[j] - c[j - 1]) for j in range(i - n + 1, i + 1))
    return 0.0 if yol == 0 else abs(c[i] - c[i - n]) / yol


assert abs(er([1, 2, 3, 4, 5], 4, 4) - 1.0) < 1e-12 and er([1, 2, 1, 2, 1], 4, 4) == 0.0

BASE_S = dict(STRATS)
VARYANT = {}
for n, (ent, ext) in BASE_S.items():
    VARYANT[n] = (ent, ext)
    if n in ("bollinger", "rsi+sma200"):  # ortalamaya dönüş: sadece yatay piyasada
        VARYANT[n + " |yatay"] = (lambda s, i, e=ent: e(s, i) and er(s["c"], i) < ER_ESIK, ext)
    else:  # trend/kırılım: sadece trendli piyasada
        VARYANT[n + " |trend"] = (lambda s, i, e=ent: e(s, i) and er(s["c"], i) >= ER_ESIK, ext)


def kos(k, fee, adlar, sinyal_cikis=False):
    """sinyal_cikis=True: stop/hedef YOK, tüm sermaye ile girer, sadece stratejinin çıkış sinyalinde kapanır."""
    global FEE
    FEE = fee  # close() modül genelindeki FEE'yi okur
    S, n0 = series(k), 210
    STRATS.clear(); STRATS.update(VARYANT)
    hes = {a: new() for a in adlar}
    log_ = {a: [] for a in adlar}  # (giriş_i, pnl, giriş anındaki ER, çıkış_i)
    for i in range(n0, len(k)):
        for a in adlar:
            h = hes[a]
            onceki_n, onceki_eq, acik = h["n"], h["eq"], h["pos"]
            manage(h, S[1]["l"][i], S[1]["h"][i], False, "")
            on_bar(h, a, S, i, False, "")
            if h["pos"] is not None and h["pos"] is not acik:  # yeni giriş (aynı barda kapanıp açılan dahil)
                h["pos"]["_i"], h["pos"]["_er"] = i, er(S[1]["c"], i)
                if sinyal_cikis:
                    p = h["pos"]; p["stop"], p["tp"], p["q"] = -1e18, 1e18, h["eq"] * 0.99 / abs(p["entry"])
            if h["n"] > onceki_n:
                log_[a].append((acik["_i"], h["eq"] - onceki_eq, acik["_er"], i))
    for a, h in hes.items():
        if h["pos"]:
            p = h["pos"]; e0 = h["eq"]
            close(h, S[p["d"]]["c"][-1], "son", False, "")
            log_[a].append((p["_i"], h["eq"] - e0, p["_er"], len(k) - 1))
    return hes, log_


def ozet(islemler, a0, a1):
    x = [p for i, p, *_ in islemler if a0 <= i < a1]
    kaz, kay = sum(p for p in x if p > 0), -sum(p for p in x if p < 0)
    eq = pk = dd = 0.0
    for p in x:
        eq += p; pk = max(pk, eq); dd = max(dd, pk - eq)
    return dict(n=len(x), net=round(sum(x), 1), pct=round(100 * sum(x) / START, 1), kazanma=round(100 * sum(p > 0 for p in x) / len(x)) if x else 0,
                PF=round(kaz / kay, 2) if kay else None, ort=round(sum(x) / len(x), 2) if x else 0, maxDD_pct=round(100 * dd / START, 1))


def main():
    out, md = {}, ["# BTC strateji araştırması (bot.py kuralları, 3 yıl Binance BTCUSDT)\n",
                   f"Rejim: Kaufman ER({ER_N}) < {ER_ESIK} = yatay. Yarılar: 1. yarı = keşif, 2. yarı = test (dokunulmadı).\n"]
    for tf in ("1h", "15m"):
        k = veri(tf)
        t0, t1 = time.strftime("%Y-%m-%d", time.gmtime(k[0][0] / 1000)), time.strftime("%Y-%m-%d", time.gmtime(k[-1][0] / 1000))
        orta = 210 + (len(k) - 210) // 2
        bh1, bh2 = bh_pnl(float(k[210][4]), float(k[orta][4])), bh_pnl(float(k[orta][4]), float(k[-1][4]))
        md.append(f"\n## {tf}  ({t0} → {t1}, {len(k)} mum)  al-ve-tut: 1.yarı {100 * bh1 / START:+.1f}%  2.yarı {100 * bh2 / START:+.1f}%\n")
        for fee in (0.001, 0.0004):
            hes, lg = kos(k, fee, list(VARYANT))
            md.append(f"\n### komisyon %{fee * 100:g} (tek yön)\n\n| strateji | 1.yarı n | net% | PF | kazanma% | 2.yarı n | net% | PF | maxDD% | yatayda ort$ | trendde ort$ |\n|---|---|---|---|---|---|---|---|---|---|---|\n")
            for a in VARYANT:
                o1, o2 = ozet(lg[a], 0, orta), ozet(lg[a], orta, 10**9)
                ya = [p for _, p, e, _ in lg[a] if e < ER_ESIK]; tr = [p for _, p, e, _ in lg[a] if e >= ER_ESIK]
                f_ = lambda v: f"{sum(v) / len(v):+.2f} ({len(v)})" if v else "-"
                md.append(f"| {a} | {o1['n']} | {o1['pct']:+} | {o1['PF']} | {o1['kazanma']} | {o2['n']} | {o2['pct']:+} | {o2['PF']} | {o2['maxDD_pct']} | {f_(ya)} | {f_(tr)} |\n")
                out[f"{tf} fee{fee} {a}"] = dict(y1=o1, y2=o2)
    (OUT / "sonuc.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    (OUT / "sonuc.md").write_text("".join(md))
    print("".join(md))


if __name__ == "__main__":
    main()
