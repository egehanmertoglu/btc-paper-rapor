#!/usr/bin/env python3
# BTC PAPER forward test (gerçek emir YOK), 4 gün, launchd com.egehan.btc-paper ile. 5 teknik x 2 zaman dilimi, her biri kendi sanal 2000$'ı, long+short.
# Short = ters çevrilmiş seri (-low,-high,-close) üstünde aynı sinyal; EMA/Donchian/RSI/BB bu dönüşümde simetrik.
# Kaynak: Risks 2020 8(2):44 (intraday < günlük, B&H kıyas şart); CoinQuant 2016-26 BTCUSDT (Donchian20+hacim 1h, BB10 1h).
import json, re, subprocess, time, urllib.request, datetime as dt, os, statistics as st

BASE = "https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval={}&limit={}"
TFS = ["15m", "1h"]
START, RISK, FEE, MAXDD = 2000.0, 0.01, 0.001, 0.03
D = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(D, "trades.log")
STATE = os.path.join(D, "state.json")
DAYS = 4


def log(m):
    line = f"{dt.datetime.now():%m-%d %H:%M:%S} {m}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")
    if m.startswith(("AÇ", "KAPAT", "GÜNLÜK")):
        notify(m)


def notify(m):
    if dt.datetime.now().hour >= 10:  # kullanıcı: 00:00-10:00 arası bildirim yok
        subprocess.run(["osascript", "-e", f"display notification {json.dumps(m, ensure_ascii=False)} with title \"BTC paper\""])


def ema(xs, n):
    k, e, out = 2 / (n + 1), xs[0], []
    for x in xs:
        e = x * k + e * (1 - k)
        out.append(e)
    return out


def sma(xs, n, i):
    return sum(xs[i - n + 1:i + 1]) / n


def rsi(c, n, i):
    g = l = 0.0
    for j in range(i - n + 1, i + 1):
        d = c[j] - c[j - 1]
        g, l = g + max(d, 0), l + max(-d, 0)
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def atr(h, l, c, i, n=14):
    return sum(max(h[j] - l[j], abs(h[j] - c[j - 1]), abs(l[j] - c[j - 1])) for j in range(i - n + 1, i + 1)) / n


def bb_lo(c, i, n=10):
    return sma(c, n, i) - 2 * st.pstdev(c[i - n + 1:i + 1])


def prep(h, l, c, v):
    return dict(h=h, l=l, c=c, v=v, e20=ema(c, 20), e50=ema(c, 50))


def series(k):
    h, l, c, v = ([float(x[j]) for x in k] for j in (2, 3, 4, 5))
    return {1: prep(h, l, c, v), -1: prep([-x for x in l], [-x for x in h], [-x for x in c], v)}


STRATS = {  # (giriş, çıkış) kapanmış mum i üzerinde
    "ema20/50": (lambda s, i: s["e20"][i - 1] <= s["e50"][i - 1] and s["e20"][i] > s["e50"][i],
                 lambda s, i: s["e20"][i] < s["e50"][i]),
    "donchian": (lambda s, i: s["c"][i] > max(s["h"][i - 20:i]),
                 lambda s, i: s["c"][i] < min(s["l"][i - 10:i])),
    "donch+hacim": (lambda s, i: s["c"][i] > max(s["h"][i - 20:i]) and s["v"][i] > sum(s["v"][i - 20:i]) / 20,
                    lambda s, i: s["c"][i] < min(s["l"][i - 10:i])),
    "donch+trend": (lambda s, i: s["c"][i] > max(s["h"][i - 20:i]) and s["e20"][i] > s["e50"][i],
                    lambda s, i: s["c"][i] < min(s["l"][i - 10:i])),
    "rsi+sma200": (lambda s, i: s["c"][i] > sma(s["c"], 200, i) and rsi(s["c"], 14, i - 1) >= 30 > rsi(s["c"], 14, i),
                   lambda s, i: rsi(s["c"], 14, i) > 70),
    "bollinger": (lambda s, i: s["c"][i] < bb_lo(s["c"], i),
                  lambda s, i: s["c"][i] > sma(s["c"], 10, i)),
}


def new():
    return dict(eq=START, pos=None, n=0, w=0, peak=START, mdd=0.0)


def close(a, xs, why, live, tag):
    p = a["pos"]
    pnl = p["q"] * (xs - p["entry"]) - FEE * p["q"] * (abs(p["entry"]) + abs(xs))
    a["eq"] += pnl
    a["n"] += 1
    a["w"] += pnl > 0
    a["peak"] = max(a["peak"], a["eq"])
    a["mdd"] = max(a["mdd"], 1 - a["eq"] / a["peak"])
    a["pos"] = None
    if live:
        log(f"KAPAT {tag} {'LONG' if p['d'] == 1 else 'SHORT'} {why} @ {abs(xs):.0f}  pnl {pnl:+.2f}$  bakiye {a['eq']:.2f}")


def manage(a, lo, hi, live, tag):
    p = a["pos"]
    if not p:
        return
    sl, sh = (lo, hi) if p["d"] == 1 else (-hi, -lo)
    if sl <= p["stop"]:  # aynı mumda ikisi de olduysa önce stop (temkinli)
        close(a, sl if live else p["stop"], "stop", live, tag)
    elif sh >= p["tp"]:
        close(a, sh if live else p["tp"], "hedef", live, tag)


def on_bar(a, name, S, i, live, tag, blocked=False):
    ent, ext = STRATS[name]
    p = a["pos"]
    if p:
        s = S[p["d"]]
        if ext(s, i):
            close(a, s["c"][i], "çıkış sinyali", live, tag)
        return
    if live and (blocked or a["eq"] <= START * (1 - MAXDD)):
        return
    for d in (1, -1):
        s = S[d]
        if ent(s, i):
            x, at = s["c"][i], atr(s["h"], s["l"], s["c"], i)
            q = min(a["eq"] * RISK / (2 * at), a["eq"] * 0.99 / abs(x))
            a["pos"] = dict(d=d, q=q, entry=x, stop=x - 2 * at, tp=x + 3 * at)
            if live:
                log(f"AÇ {tag} {'LONG' if d == 1 else 'SHORT'} @ {abs(x):.0f}  miktar {q:.4f}  stop {abs(x - 2 * at):.0f}  hedef {abs(x + 3 * at):.0f}")
            return


def fetch(tf, n):
    return json.load(urllib.request.urlopen(BASE.format(tf, n), timeout=15))


def report(title, accs, bh):
    log(f"=== {title} | al-ve-tut: {bh:+.2f}$")
    for tag, a in sorted(accs.items(), key=lambda x: -x[1]["eq"]):
        wr = 100 * a["w"] / a["n"] if a["n"] else 0
        op = "" if not a["pos"] else (" [açık LONG]" if a["pos"]["d"] == 1 else " [açık SHORT]")
        log(f"  {tag:22s} {a['eq'] - START:+8.2f}$  işlem {a['n']:3d}  kazanma %{wr:3.0f}  maxDD %{100 * a['mdd']:.1f}{op}")


def bh_pnl(p0, p1):
    q = START * 0.99 / p0
    return q * (p1 - p0) - FEE * q * (p0 + p1)


# self-check
_a = new(); _a["pos"] = dict(d=-1, q=1.0, entry=-100.0, stop=-102.0, tp=-90.0)
close(_a, -90.0, "t", False, "t")
assert abs(_a["eq"] - (START + 10 - FEE * 190)) < 1e-9  # short 100->90 = +10 - komisyon
_c = [float(x) for x in (1, 3, 2, 5, 4, 6)]
assert abs(rsi([-x for x in _c], 4, 5) - (100 - rsi(_c, 4, 5))) < 1e-9  # ayna simetrisi
assert min(START * RISK / (2 * 500), START * 0.99 / 50000) == 0.02

FRESH = not os.path.exists(STATE)
# 1) backtest (sadece ilk başlangıçta): son 1000 mum (15m≈10 gün, 1h≈42 gün) — küçük örnek, kanıt zayıf
for tf in TFS if FRESH else []:
    try:
        k = fetch(tf, 1000)[:-1]
    except Exception as e:
        log(f"backtest veri hatası {tf} {e}")
        continue
    S, accs = series(k), {f"{n} {tf}": new() for n in STRATS}
    for i in range(210, len(k)):
        for n in STRATS:
            a = accs[f"{n} {tf}"]
            manage(a, S[1]["l"][i], S[1]["h"][i], False, "")
            on_bar(a, n, S, i, False, "")
    for a in accs.values():
        if a["pos"]:
            close(a, S[a["pos"]["d"]]["c"][-1], "son", False, "")
    report(f"BACKTEST {tf} ({len(k) - 210} mum)", accs, bh_pnl(S[1]["c"][210], S[1]["c"][-1]))

# 2) canlı paper forward test
FEEDS = ["https://www.coindesk.com/arc/outboundfeeds/rss/", "https://cointelegraph.com/rss"]
BAD = re.compile(r"hack|exploit|\bbans?\b|crash|plunge|liquidat|sec sues|lawsuit|insolven|bankrupt|outage|halt|sell-?off|dump", re.I)
assert BAD.search("Exchange hacked") and not BAD.search("Bitcoin rallies") and not BAD.search("tokenized bank deposits")
seen = set()


def news_block():
    # shortcut: anahtar kelime filtresi (0 token), LLM duygu analizi değil; isabet düşükse LLM'e geç
    hits = []
    for u in FEEDS:
        try:
            x = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla"}), timeout=15).read().decode("utf-8", "ignore")
        except Exception as e:
            log(f"haber hatası {u} {e}")
            continue
        for t in re.findall(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", x)[2:25]:
            if t not in seen:
                seen.add(t)
                log(f"haber: {t}")
                if BAD.search(t) and re.search(r"bitcoin|btc|crypto|binance|exchange|fed", t, re.I):
                    hits.append(t)
    return hits


accs = {f"{n} {tf}": new() for tf in TFS for n in STRATS}
last = {tf: None for tf in TFS}
p0 = px = None
END, daily = dt.datetime.now() + dt.timedelta(days=DAYS), ""
if not FRESH:
    z = json.load(open(STATE))
    accs.update(z["accs"]); last.update(z["last"]); p0, daily = z["p0"], z["daily"]
    END = dt.datetime.fromisoformat(z["end"])
    log(f"state yüklendi, açık pozisyon {sum(1 for a in accs.values() if a['pos'])}")
news_until = news_next = rep_next = dt.datetime.min
log(f"CANLI başladı, bitiş {END:%m-%d %H:%M}, {len(accs)} hesap x {START}$")
while dt.datetime.now() < END:
    now = dt.datetime.now()
    if now >= news_next:
        warm = news_next == dt.datetime.min
        news_next = now + dt.timedelta(hours=1)
        hits = news_block()
        if hits and not warm:  # ilk çekişteki başlıklar eski, kilit sebebi değil
            news_until = now + dt.timedelta(hours=1)
            log(f"NEGATİF HABER -> 1 saat yeni giriş yok: {hits}")
    for tf in TFS:
        try:
            k = fetch(tf, 300)
        except Exception as e:
            log(f"veri hatası {tf} {e}")
            continue
        px = float(k[-1][4])
        p0 = p0 or px
        for n in STRATS:
            manage(accs[f"{n} {tf}"], px, px, True, f"{n} {tf}")
        k = k[:-1]
        if k[-1][0] != last[tf]:
            first = last[tf] is None
            last[tf] = k[-1][0]
            if not first:  # başlangıçta eski mumda sinyal üretme
                S = series(k)
                for n in STRATS:
                    on_bar(accs[f"{n} {tf}"], n, S, len(k) - 1, True, f"{n} {tf}", now < news_until)
    if now >= rep_next and px:
        rep_next = now + dt.timedelta(hours=1)
        report(f"SKOR {now:%H:%M} BTC {px:.0f}", accs, bh_pnl(p0, px))
    if now.hour >= 10 and daily != f"{now:%F}" and px:
        daily = f"{now:%F}"
        top = sorted(accs.items(), key=lambda x: -x[1]["eq"])[:3]
        log("GÜNLÜK en iyi: " + ", ".join(f"{t} {a['eq'] - START:+.0f}$" for t, a in top) + f" | al-ve-tut {bh_pnl(p0, px):+.0f}$")
    tmp = STATE + ".tmp"
    json.dump(dict(accs=accs, last=last, p0=p0, daily=daily, end=END.isoformat()), open(tmp, "w"))
    os.replace(tmp, STATE)  # atomik: çökmede state bozulmaz
    time.sleep(60)

for tag, a in accs.items():
    if a["pos"] and px:
        close(a, px * a["pos"]["d"], "bitiş", True, tag)
if px:  # süre dolduktan sonraki yeniden başlatmada px yok, rapor zaten yazıldı
    report(f"FİNAL {dt.datetime.now():%H:%M} BTC {px:.0f}", accs, bh_pnl(p0, px))
