import numpy as np, pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import engine as E

W = 4

def swings(h, l, w=W):
    n = len(h); hi, lo = [], []
    for i in range(w, n - w):
        if h[i] > h[i - w:i].max() and h[i] >= h[i + 1:i + w + 1].max(): hi.append(i)
        if l[i] < l[i - w:i].min() and l[i] <= l[i + 1:i + w + 1].min(): lo.append(i)
    return hi, lo

def _div(d, hi, lo):
    n = len(d); out = []
    high, low, close = d.high.to_numpy(float), d.low.to_numpy(float), d.close.to_numpy(float)
    for ad, arr, wr in [("RSI", d.rsi.to_numpy(float), 2.0), ("MACD", d.macd.to_numpy(float), 1.5)]:
        thr = lambda a: 2.0 if ad == "RSI" else 0.1 * max(abs(a), 1e-9)
        L = [i for i in lo if i >= n - 90]
        if len(L) >= 2:
            a, b = L[-2], L[-1]
            if n - 1 - b <= 12 and 5 <= b - a <= 60 and np.isfinite(arr[a]) and np.isfinite(arr[b]) and close[-1] > low[b] * 0.985:
                if low[b] < low[a] * 0.998 and arr[b] > arr[a] + thr(arr[a]):
                    out.append(dict(tip=f"Boğa uyumsuzluğu ({ad})", ind=ad, yon=1, w=wr, i1=a, i2=b, kind="dip", ack=f"Fiyat daha düşük dip yaptı ama {ad} daha yüksek dip yaptı: satış baskısı zayıflıyor olabilir."))
                elif low[b] > low[a] * 1.002 and arr[b] < arr[a] - thr(arr[a]):
                    out.append(dict(tip=f"Gizli boğa uyumsuzluğu ({ad})", ind=ad, yon=1, w=wr / 2, i1=a, i2=b, kind="dip", ack=f"Fiyat daha yüksek dipte, {ad} daha düşük: yükseliş trendinin devamına işaret edebilir."))
        H = [i for i in hi if i >= n - 90]
        if len(H) >= 2:
            a, b = H[-2], H[-1]
            if n - 1 - b <= 12 and 5 <= b - a <= 60 and np.isfinite(arr[a]) and np.isfinite(arr[b]) and close[-1] < high[b] * 1.015:
                if high[b] > high[a] * 1.002 and arr[b] < arr[a] - thr(arr[a]):
                    out.append(dict(tip=f"Ayı uyumsuzluğu ({ad})", ind=ad, yon=-1, w=wr, i1=a, i2=b, kind="tepe", ack=f"Fiyat daha yüksek tepe yaptı ama {ad} daha düşük tepe yaptı: alım gücü zayıflıyor olabilir."))
                elif high[b] < high[a] * 0.998 and arr[b] > arr[a] + thr(arr[a]):
                    out.append(dict(tip=f"Gizli ayı uyumsuzluğu ({ad})", ind=ad, yon=-1, w=wr / 2, i1=a, i2=b, kind="tepe", ack=f"Fiyat daha düşük tepede, {ad} daha yüksek: düşüş trendinin devamına işaret edebilir."))
    return out

def _ctx(c, i, k=5):
    if i - k < 0: return 0
    r = c[i - 1] / c[i - 1 - k] - 1 if i - 1 - k >= 0 else 0
    return 1 if r > 0.025 else -1 if r < -0.025 else 0

def _candle_at(o, h, l, c, i, avgb):
    out = []
    rng = h[i] - l[i]
    if rng <= 0: return out
    body = abs(c[i] - o[i]); up = h[i] - max(o[i], c[i]); lw = min(o[i], c[i]) - l[i]; ctx = _ctx(c, i)
    green, red = c[i] > o[i], c[i] < o[i]
    if body <= 0.1 * rng:
        out.append(("Doji (kararsızlık)", -ctx * 0.5 if ctx else 0, 0.5))
    elif lw >= 2 * body and up <= 0.35 * body + 1e-9 and body > 0:
        if ctx <= 0 and ctx == -1: out.append(("Çekiç", 1, 1.0))
        elif ctx == 1: out.append(("Asılı adam", -1, 0.7))
    elif up >= 2 * body and lw <= 0.35 * body + 1e-9 and body > 0:
        if ctx == 1: out.append(("Kayan yıldız", -1, 1.0))
        elif ctx == -1: out.append(("Ters çekiç", 1, 0.6))
    if body >= 0.9 * rng and body > 1.2 * avgb: out.append(("Güçlü boğa mumu (marubozu)" if green else "Güçlü ayı mumu (marubozu)", 1 if green else -1, 0.5))
    if i >= 1:
        pb = abs(c[i - 1] - o[i - 1]); pg, pr = c[i - 1] > o[i - 1], c[i - 1] < o[i - 1]
        if pr and green and c[i] >= o[i - 1] and o[i] <= c[i - 1] and body > pb: out.append(("Yutan boğa", 1, 1.5 if ctx == -1 else 0.8))
        if pg and red and c[i] <= o[i - 1] and o[i] >= c[i - 1] and body > pb: out.append(("Yutan ayı", -1, 1.5 if ctx == 1 else 0.8))
        mid = (o[i - 1] + c[i - 1]) / 2
        if pr and pb > avgb and green and o[i] < c[i - 1] and mid < c[i] < o[i - 1]: out.append(("Delen mum (piercing)", 1, 1.0))
        if pg and pb > avgb and red and o[i] > c[i - 1] and o[i - 1] < c[i] < mid: out.append(("Kara bulut örtüsü", -1, 1.0))
        if pb > avgb and body < pb * 0.6 and max(o[i], c[i]) < max(o[i - 1], c[i - 1]) and min(o[i], c[i]) > min(o[i - 1], c[i - 1]):
            if pr and green and ctx == -1: out.append(("Boğa haramisi", 1, 0.7))
            if pg and red and ctx == 1: out.append(("Ayı haramisi", -1, 0.7))
    if i >= 2:
        b1 = abs(c[i - 2] - o[i - 2]); b2 = abs(c[i - 1] - o[i - 1]); m1 = (o[i - 2] + c[i - 2]) / 2
        if c[i - 2] < o[i - 2] and b1 > avgb and b2 < 0.5 * b1 and max(o[i - 1], c[i - 1]) < c[i - 2] * 1.005 and green and c[i] > m1: out.append(("Sabah yıldızı", 1, 1.5))
        if c[i - 2] > o[i - 2] and b1 > avgb and b2 < 0.5 * b1 and min(o[i - 1], c[i - 1]) > c[i - 2] * 0.995 and red and c[i] < m1: out.append(("Akşam yıldızı", -1, 1.5))
        g3 = all(c[j] > o[j] for j in (i - 2, i - 1, i)) and c[i] > c[i - 1] > c[i - 2] and o[i - 1] > o[i - 2] and o[i] > o[i - 1] and o[i - 1] < c[i - 2] and o[i] < c[i - 1]
        r3 = all(c[j] < o[j] for j in (i - 2, i - 1, i)) and c[i] < c[i - 1] < c[i - 2] and o[i - 1] < o[i - 2] and o[i] < o[i - 1] and o[i - 1] > c[i - 2] and o[i] > c[i - 1]
        if g3: out.append(("Üç beyaz asker", 1, 1.2))
        if r3: out.append(("Üç kara karga", -1, 1.2))
    return out

def _candles(d):
    o, h, l, c = [d[k].to_numpy(float) for k in ("open", "high", "low", "close")]
    n = len(d); avgb = float(np.mean(np.abs(c[-15:-1] - o[-15:-1]))) if n > 16 else 0.0
    res = []
    for lag in (0, 1):
        for ad, yon, w in _candle_at(o, h, l, c, n - 1 - lag, avgb):
            res.append(dict(ad=ad, yon=yon, w=w * (1.0 if lag == 0 else 0.6), lag=lag, idx=n - 1 - lag))
    return res

def _events(d, hi, lo):
    n = len(d); c = d.close.to_numpy(float); ev = []
    def crossed(a, b, k):
        a, b = a.to_numpy(float), b.to_numpy(float)
        for j in range(n - k, n):
            if a[j] > b[j] and a[j - 1] <= b[j - 1]: return 1, n - 1 - j
            if a[j] < b[j] and a[j - 1] >= b[j - 1]: return -1, n - 1 - j
        return 0, 0
    for nm, a, b, k, w in [("EMA20/EMA50 kesişimi", d.ema20, d.ema50, 5, 1.0), ("EMA50/EMA200 kesişimi", d.ema50, d.ema200, 10, 1.5),
                           ("Fiyat EMA50'yi kesti", d.close, d.ema50, 4, 0.8), ("Fiyat EMA200'ü kesti", d.close, d.ema200, 4, 1.0), ("MACD sinyal kesişimi", d.macd, d.msig, 4, 0.7)]:
        y, lag = crossed(a, b, k)
        if y: ev.append(dict(ad=nm + (" (yukarı)" if y > 0 else " (aşağı)"), yon=y, w=w, lag=lag))
    y, lag = crossed(d.pdi, d.mdi, 4)
    if y and d.adx.iloc[-1] > 20: ev.append(dict(ad="+DI/-DI kesişimi" + (" (yukarı)" if y > 0 else " (aşağı)"), yon=y, w=0.8, lag=lag))
    hh = [i for i in hi if i < n - 3]; ll = [i for i in lo if i < n - 3]
    if hh:
        lv = d.high.iloc[hh[-1]]
        if c[-1] > lv and c[-4] <= lv: ev.append(dict(ad=f"Yapı kırılımı: son tepe {lv:.2f} aşıldı", yon=1, w=1.5, lag=0))
    if ll:
        lv = d.low.iloc[ll[-1]]
        if c[-1] < lv and c[-4] >= lv: ev.append(dict(ad=f"Yapı kırılımı: son dip {lv:.2f} kırıldı", yon=-1, w=1.5, lag=0))
    return ev


def _traps(d, hi, lo, dv):
    n = len(d); c = d.close.to_numpy(float); h = d.high.to_numpy(float); l = d.low.to_numpy(float); o = d.open.to_numpy(float); v = d.volume.to_numpy(float)
    vm = d.volma.to_numpy(float); out = []
    lv = [p for p, k in E.levels(d) if k >= 2]
    sup = sorted(set(round(p, 4) for p in lv)); res = sup
    volr = lambda i: v[i] / vm[i] if np.isfinite(vm[i]) and vm[i] > 0 else 1.0
    bt = None
    for L in sup:
        for k in range(n - 6, n - 1):
            if c[k] < L * 0.99 and c[k - 1] > L * 0.99 and c[max(0, k - 12):k].max() > L * 1.01 and c[-1] > L * 1.002:
                w = 2.0 + (0.5 if volr(n - 1) > 1.2 else 0) + (0.3 if c[-1] > o[-1] else 0) + (0.3 if any(i["yon"] > 0 for i in dv) else 0)
                if bt is None or k > bt[1]: bt = (L, k, w)
    if bt:
        L, k, w = bt
        out.append(dict(tip="Ayı tuzağı (gerçekleşti)", yon=1, w=w, seviye=L, idx=k, ack=f"Fiyat {L:.2f} desteğinin altına kapanışla indi, {n-1-k} gün içinde desteğin üstüne döndü: satış kırılımı sahte çıktı, yukarı yönlü dönüş sinyali olabilir."))
    if not bt:
        for L in sup:
            for k in range(n - 3, n):
                rg = h[k] - l[k]
                if rg > 0 and l[k] < L * 0.995 and c[k] >= L and (c[k] - l[k]) > 0.6 * rg:
                    out.append(dict(tip="Destek altı iğne (ayı tuzağı olasılığı)", yon=1, w=1.0, seviye=L, idx=k, ack=f"{L:.2f} desteğinin altına iğne atıldı ama kapanış desteğin üstünde: satıcılar tutunamadı.")); break
            if out: break
    ut = None
    for R in res:
        for k in range(n - 6, n - 1):
            if c[k] > R * 1.01 and c[k - 1] < R * 1.01 and c[max(0, k - 12):k].max() < R * 1.02 and c[-1] < R * 0.998:
                w = 2.0 + (0.5 if volr(k) < 0.9 else 0) + (0.3 if c[-1] < o[-1] else 0) + (0.3 if any(i["yon"] < 0 for i in dv) else 0)
                if ut is None or k > ut[1]: ut = (R, k, w)
    if ut:
        R, k, w = ut
        out.append(dict(tip="Boğa tuzağı (gerçekleşti)", yon=-1, w=w, seviye=R, idx=k, ack=f"Fiyat {R:.2f} direncinin üstüne çıkıp {n-1-k} gün içinde altına döndü: yukarı kırılım başarısız oldu, alıcılar tuzağa düşmüş olabilir."))
    else:
        for R in res:
            for k in range(n - 3, n):
                rg = h[k] - l[k]
                if rg > 0 and h[k] > R * 1.005 and c[k] < R and (h[k] - max(o[k], c[k])) > 0.6 * rg:
                    out.append(dict(tip="Direnç üstü iğne (boğa tuzağı olasılığı)", yon=-1, w=1.0, seviye=R, idx=k, ack=f"{R:.2f} direncinin üstüne iğne atıldı ama kapanış direncin altında: alıcılar tutunamadı.")); break
            if len(out) and out[-1]["yon"] < 0: break
    c0 = c[-1]; r3 = float(np.nanmean([volr(i) for i in range(n - 3, n)]))
    below = [L for L in sup if L < c0 and c0 / L - 1 < 0.02]
    if below and not bt and (d.rsi.iloc[-1] < 38 or any(i["yon"] > 0 for i in dv)) and r3 < 0.9:
        L = max(below); out.append(dict(tip="Ayı tuzağı riski (önceden uyarı)", yon=1, w=0.7, seviye=L, idx=n - 1, ack=f"Fiyat {L:.2f} desteğine çok yakın, momentum zayıflıyor ve satış hacmi kuruyor. Destek kırılırsa bu sahte kırılım (ayı tuzağı) olabilir; kapanışla teyit beklemek gerekir."))
    br = [R for R in res if c0 > R * 1.003 and c0 < R * 1.04 and c[max(0, n - 6):].min() < R * 1.0 + 1e-9 and c[-6:-1].min() < R]
    if br and not ut and r3 < 1.0:
        R = min(br); out.append(dict(tip="Boğa tuzağı riski (hacimsiz kırılım)", yon=-1, w=0.7, seviye=R, idx=n - 1, ack=f"Fiyat {R:.2f} direncini yeni aştı ama kırılım hacimle desteklenmiyor. Fiyat dirence geri dönerse boğa tuzağı olur."))
    near = [R for R in res if R > c0 and R / c0 - 1 < 0.02]
    if near and not ut and not br and (d.rsi.iloc[-1] > 68 or any(i["yon"] < 0 for i in dv)):
        R = min(near); out.append(dict(tip="Boğa tuzağı riski (dirence yakın, momentum zayıf)", yon=-1, w=0.7, seviye=R, idx=n - 1, ack=f"Fiyat {R:.2f} direncine yakın ve momentum zayıflıyor. Kırılım gelirse hacim teyidi aranmalı."))
    return out[:4]

def _stops(d, sup, lo):
    c0 = float(d.close.iloc[-1]); a = float(d.atr.iloc[-1]); atr_s = c0 - 2 * a; ch = float(d.high.tail(22).max()) - 3 * a
    cand = [p * 0.99 for p, k in sup if p < c0]; yapi = max(cand) if cand else (float(d.low.iloc[lo[-1]]) * 0.99 if lo and d.low.iloc[lo[-1]] < c0 else atr_s)
    return dict(atr=atr_s, trailing=ch, yapi=yapi)

def analyze(d, hz=(5, 21)):
    n = len(d); c = d.close.to_numpy(float); hgh, low = d.high.to_numpy(float), d.low.to_numpy(float)
    hi, lo = swings(hgh, low)
    state, st_w = "Yatay / karışık", 0.0
    if len(hi) >= 2 and len(lo) >= 2:
        hh = hgh[hi[-1]] > hgh[hi[-2]]; hl = low[lo[-1]] > low[lo[-2]]
        if hh and hl: state, st_w = "Yükselen trend (yüksek tepe + yüksek dip)", 1.5
        elif (not hh) and (not hl): state, st_w = "Düşen trend (düşük tepe + düşük dip)", -1.5
    x = d.iloc[-1]
    ema_w = 1.0 if x.ema20 > x.ema50 > x.ema200 else -1.0 if x.ema20 < x.ema50 < x.ema200 else 0.0
    dv, cd, ev = _div(d, hi, lo), _candles(d), _events(d, hi, lo)
    sup, res = E.sr(d); tz = _traps(d, hi, lo, dv); stops = _stops(d, sup, lo)
    c0 = float(c[-1]); ns = sup[0][0] if sup else np.nan; nr = res[0][0] if res else np.nan
    lvl_w = 0.0; lvl_t = []
    if pd.notna(ns) and (c0 / ns - 1) < 0.02: lvl_w += 0.5; lvl_t.append(f"Fiyat desteğe yakın ({ns:.2f})")
    if pd.notna(nr) and (nr / c0 - 1) < 0.02: lvl_w -= 0.5; lvl_t.append(f"Fiyat dirence yakın ({nr:.2f})")
    rsi_w = 0.5 if x.rsi < 30 else -0.5 if x.rsi > 70 else 0.0
    sd = sum(i["yon"] * i["w"] for i in dv); sc = float(np.clip(sum(i["yon"] * i["w"] for i in cd), -2.5, 2.5)); se = float(np.clip(sum(i["yon"] * i["w"] for i in ev), -3.0, 3.0))
    stz = float(np.clip(sum(i["yon"] * i["w"] for i in tz), -3.0, 3.0))
    raw = st_w + ema_w + float(np.clip(sd, -3.5, 3.5)) + sc + se + stz + lvl_w + rsi_w
    puan = float(np.clip(raw / 8 * 100, -100, 100))
    yonler = [np.sign(v) for v in (st_w + ema_w, sd, sc, se, stz) if v != 0]
    ref = np.sign(puan) if puan != 0 else 0
    teyit = sum(1 for v in yonler if v == ref) if ref else 0
    grp = sum(1 for v in (sd, sc, se, stz) if v != 0)
    yon = "Yukarı" if puan >= 30 else "Aşağı" if puan <= -30 else "Belirsiz"
    trend_yon = np.sign(st_w + ema_w)
    if yon == "Belirsiz": sinyal = "Net sinyal yok"
    elif grp == 0: sinyal = "Trend devamı (yeni tetikleyici yok)"
    elif trend_yon and trend_yon != np.sign(puan): sinyal = "Olası dönüş: " + ("yukarı" if puan > 0 else "aşağı")
    else: sinyal = "Trend teyidi: " + ("yukarı" if puan > 0 else "aşağı")
    sig = float(np.std(np.diff(np.log(c[-61:])))) if n > 62 else float(np.nan)
    rg = {}
    for nm, h in (("1H", hz[0]), ("1A", hz[1])):
        rg[nm] = (c0 * float(np.exp(-sig * np.sqrt(h))), c0 * float(np.exp(sig * np.sqrt(h)))) if np.isfinite(sig) else (np.nan, np.nan)
    sondip = float(low[lo[-1]]) if lo else np.nan; sontepe = float(hgh[hi[-1]]) if hi else np.nan
    return dict(puan=puan, yon=yon, sinyal=sinyal, teyit=teyit, state=state, div=dv, candles=cd, events=ev, lvl=lvl_t, sup=sup, res=res,
                traps=tz, stops=stops, hi=hi, lo=lo, range=rg, sigma=sig, sondip=sondip, sontepe=sontepe, close=c0, rsi=float(x.rsi), adx=float(x.adx))

def explain(sym, a):
    p = [f"**{sym}**: {a['state']}. Güncel radar puanı {a['puan']:+.0f} (−100 aşağı, +100 yukarı); yön **{a['yon']}**, durum: {a['sinyal']}."]
    if a["div"]: p.append("Uyumsuzluk: " + " ".join(i["tip"] + " – " + i["ack"] for i in a["div"]))
    if a["candles"]: p.append("Mum formasyonu: " + ", ".join(f"{i['ad']} ({'bugün' if i['lag'] == 0 else 'dün'})" for i in a["candles"]) + ".")
    if a["traps"]: p.append("Tuzak analizi: " + " ".join(i["tip"] + " – " + i["ack"] for i in a["traps"]))
    if a["events"]: p.append("Trend değişimi işaretleri: " + "; ".join(i["ad"] for i in a["events"]) + ".")
    if a["lvl"]: p.append("; ".join(a["lvl"]) + ".")
    sp = a["stops"]; p.append(f"Zarar kes referansları: yapı stopu {sp['yapi']:.2f}, 2 ATR stopu {sp['atr']:.2f}, iz süren (trailing) stop {sp['trailing']:.2f}. Kapanış yapı stopunun altına inerse mevcut yükseliş senaryosu bozulur.")
    if not (a["div"] or a["candles"] or a["events"] or a["traps"]): p.append("Bugün belirgin bir uyumsuzluk, mum formasyonu ya da trend değişimi tespit edilmedi.")
    r1, r2 = a["range"]["1H"], a["range"]["1A"]
    if np.isfinite(r1[0]): p.append(f"Geçmiş oynaklığa göre yaklaşık %68'lik aralık: 1 hafta {r1[0]:.2f} – {r1[1]:.2f}, 1 ay {r2[0]:.2f} – {r2[1]:.2f}. Bu istatistiksel bir bant, tahmin değildir.")
    return p

def scan(symbols):
    rows = []
    for s in symbols:
        try:
            df = E.prices(s)
            if len(df) < 150: continue
            d = E.indicators(df); a = analyze(d)
            r1, r2 = a["range"]["1H"], a["range"]["1A"]
            sd = a["sup"][0][0] if a["sup"] else np.nan; rd = a["res"][0][0] if a["res"] else np.nan
            rows.append(dict(Sembol=s, Fiyat=round(a["close"], 2), RadarPuan=round(a["puan"], 0), Yon=a["yon"], Sinyal=a["sinyal"], Teyit=a["teyit"], Trend=a["state"].split(" (")[0],
                Uyumsuzluk=", ".join(i["tip"] for i in a["div"]), Mum=", ".join(i["ad"] for i in a["candles"]), TrendDegisimi="; ".join(i["ad"] for i in a["events"]),
                Destek=round(sd, 2) if pd.notna(sd) else np.nan, Direnc=round(rd, 2) if pd.notna(rd) else np.nan, SonDip=round(a["sondip"], 2), SonTepe=round(a["sontepe"], 2),
                Alt1H=round(r1[0], 2), Ust1H=round(r1[1], 2), Alt1A=round(r2[0], 2), Ust1A=round(r2[1], 2), RSI=round(a["rsi"], 0),
                IslemHacmi=round(float(d.volma.iloc[-1] * d.close.iloc[-1] / 1e6), 1) if pd.notna(d.volma.iloc[-1]) else np.nan,
                Tuzak="; ".join(i["tip"] for i in a["traps"]), TuzakYon=int(np.sign(sum(i["yon"] * i["w"] for i in a["traps"]))) if a["traps"] else 0, StopYapi=round(a["stops"]["yapi"], 2), StopATR=round(a["stops"]["atr"], 2), nTuzak=len(a["traps"]), nDiv=len(a["div"]), nMum=len(a["candles"]), nOlay=len(a["events"]), Getiri3A=float(d.close.iloc[-1] / d.close.iloc[-64] - 1) if len(d) > 64 else np.nan))
        except Exception:
            continue
    return pd.DataFrame(rows)

def haftalik(df):
    w = df[["open", "high", "low", "close", "volume"]].resample("W-FRI").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna(subset=["close"])
    return E.indicators(w)

def chart(sym, bars=130, freq="D"):
    df = E.prices(sym)
    if freq == "W": d = haftalik(df); bars = min(bars, 104); hz = (4, 13); lab = ("1 ay", "3 ay"); ahead = pd.Timedelta(days=84)
    else: d = E.indicators(df); hz = (5, 21); lab = ("1 hafta", "1 ay"); ahead = pd.Timedelta(days=16)
    a = analyze(d, hz); n = len(d); s0 = max(0, n - bars); t = d.iloc[s0:]; ix = t.index
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.6, 0.2, 0.2])
    fig.add_trace(go.Candlestick(x=ix, open=t.open, high=t.high, low=t.low, close=t.close, name="Fiyat"), row=1, col=1)
    for nm, k, col in [("EMA 20", "ema20", "#ffb300"), ("EMA 50", "ema50", "#42a5f5"), ("EMA 200", "ema200", "#ef5350")]:
        fig.add_scatter(x=ix, y=t[k], name=nm, mode="lines", line=dict(color=col, width=1.2), row=1, col=1)
    for p_, tc in a["sup"]: fig.add_hline(y=p_, line=dict(color="#4caf50", dash="dash", width=1), annotation_text=f"Destek {p_:.2f}", annotation_position="left", row=1, col=1)
    for p_, tc in a["res"]: fig.add_hline(y=p_, line=dict(color="#ef5350", dash="dash", width=1), annotation_text=f"Direnç {p_:.2f}", annotation_position="left", row=1, col=1)
    th = [i for i in a["hi"] if i >= s0]; tl = [i for i in a["lo"] if i >= s0]
    fig.add_scatter(x=d.index[th], y=d.high.iloc[th] * 1.008, mode="markers", name="Tepe", marker=dict(symbol="triangle-down", size=9, color="#ff7043"), row=1, col=1)
    fig.add_scatter(x=d.index[tl], y=d.low.iloc[tl] * 0.992, mode="markers", name="Dip", marker=dict(symbol="triangle-up", size=9, color="#66bb6a"), row=1, col=1)
    for i in a["div"]:
        col = "#00e676" if i["yon"] > 0 else "#ff1744"; k = "low" if i["kind"] == "dip" else "high"
        fig.add_scatter(x=[d.index[i["i1"]], d.index[i["i2"]]], y=[d[k].iloc[i["i1"]], d[k].iloc[i["i2"]]], mode="lines", name=i["tip"], line=dict(color=col, width=2, dash="dot"), row=1, col=1)
        r_ = 2 if i["ind"] == "RSI" else 3; arr = d.rsi if i["ind"] == "RSI" else d.macd
        fig.add_scatter(x=[d.index[i["i1"]], d.index[i["i2"]]], y=[arr.iloc[i["i1"]], arr.iloc[i["i2"]]], mode="lines+markers", line=dict(color=col, width=2), showlegend=False, row=r_, col=1)
    for cd in a["candles"]:
        j = cd["idx"]; col = "#00e676" if cd["yon"] > 0 else "#ff1744" if cd["yon"] < 0 else "#bdbdbd"
        fig.add_scatter(x=[d.index[j]], y=[d.high.iloc[j] * 1.02], mode="markers+text", text=[cd["ad"]], textposition="top center", textfont=dict(size=10, color=col), marker=dict(size=7, color=col), showlegend=False, row=1, col=1)
    for tp in a["traps"]:
        if tp["idx"] >= s0 and tp["idx"] < n:
            col = "#00e676" if tp["yon"] > 0 else "#ff1744"; j = tp["idx"]
            fig.add_hline(y=tp["seviye"], line=dict(color=col, dash="dot", width=1), row=1, col=1)
            fig.add_scatter(x=[d.index[j]], y=[d.low.iloc[j] * 0.97 if tp["yon"] > 0 else d.high.iloc[j] * 1.03], mode="markers+text", text=[tp["tip"].split(" (")[0]], textposition="bottom center" if tp["yon"] > 0 else "top center",
                            marker=dict(symbol="star", size=13, color=col), textfont=dict(size=10, color=col), showlegend=False, row=1, col=1)
    last = ix[-1]; end = last + ahead; r1, r2 = a["range"]["1H"], a["range"]["1A"]
    if np.isfinite(r2[0]):
        fig.add_shape(type="rect", x0=last, x1=end, y0=r2[0], y1=r2[1], fillcolor="rgba(120,120,255,0.08)", line=dict(color="rgba(120,120,255,0.5)", dash="dot", width=1), row=1, col=1)
        fig.add_shape(type="rect", x0=last, x1=end, y0=r1[0], y1=r1[1], fillcolor="rgba(255,193,7,0.15)", line=dict(color="rgba(255,193,7,0.7)", width=1), row=1, col=1)
        fig.add_annotation(x=end, y=r1[1], text=f"{lab[0]} bandı", showarrow=False, xanchor="right", yanchor="bottom", font=dict(size=10), row=1, col=1)
        fig.add_annotation(x=end, y=r2[1], text=f"{lab[1]} bandı", showarrow=False, xanchor="right", yanchor="bottom", font=dict(size=10), row=1, col=1)
    fig.add_scatter(x=ix, y=t.rsi, name="RSI", line=dict(color="#ab47bc"), row=2, col=1)
    fig.add_hline(y=70, line=dict(color="#ef5350", dash="dot", width=1), row=2, col=1); fig.add_hline(y=30, line=dict(color="#4caf50", dash="dot", width=1), row=2, col=1)
    fig.add_scatter(x=ix, y=t.macd, name="MACD", line=dict(color="#42a5f5"), row=3, col=1); fig.add_scatter(x=ix, y=t.msig, name="Sinyal", line=dict(color="#ffb300"), row=3, col=1)
    fig.update_layout(height=760, xaxis_rangeslider_visible=False, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"), dragmode=False)
    fig.update_xaxes(range=[ix[0], end], **({} if freq == "W" else dict(rangebreaks=[dict(bounds=["sat", "mon"])])))
    return fig, a


ENFL = 0.30

def _levels(h, l, w, tol=0.025):
    pts = []
    for i in range(w, len(h) - w):
        if h[i] == h[i - w:i + w + 1].max(): pts.append(h[i])
        if l[i] == l[i - w:i + w + 1].min(): pts.append(l[i])
    cl = []
    for p in sorted(pts):
        if cl and abs(p / np.mean(cl[-1]) - 1) < tol: cl[-1].append(p)
        else: cl.append([p])
    return [(float(np.mean(c)), len(c)) for c in cl]

def _near(lv, c, extra_up=None, extra_dn=None):
    up = sorted([p for p, k in lv if p > c * 1.003]); dn = sorted([p for p, k in lv if p < c * 0.997], reverse=True)
    if extra_up is not None and extra_up > c * 1.003 and extra_up not in up: up = sorted(up + [extra_up])
    if extra_dn is not None and extra_dn < c * 0.997 and extra_dn not in dn: dn = sorted(dn + [extra_dn], reverse=True)
    return up, dn

def _yon(p, th=25): return "Yukarı" if p >= th else "Aşağı" if p <= -th else "Yatay / belirsiz"

def ufuklar(d):
    c = d.close.to_numpy(float); c0 = float(c[-1]); out = []
    ay = analyze(d); neden = [ay["state"]]
    if ay["div"]: neden += [i["tip"] for i in ay["div"]]
    if ay["candles"]: neden += [i["ad"] for i in ay["candles"]]
    if ay["events"]: neden += [i["ad"] for i in ay["events"]]
    neden += ay["lvl"]
    up, dn = _near([(p, k) for p, k in ay["sup"] + ay["res"]], c0)
    out.append(dict(ad="Yakın vade", sure="1-4 hafta · günlük grafik", puan=ay["puan"], yon=_yon(ay["puan"], 30), neden=neden, up=up[:2], dn=dn[:2], sinyal=ay["sinyal"]))
    raw = d[["open", "high", "low", "close", "volume"]]
    try: wk = haftalik(raw)
    except Exception: wk = None
    if wk is not None and len(wk) >= 40:
        wc, wh, wl = wk.close.to_numpy(float), wk.high.to_numpy(float), wk.low.to_numpy(float); x = wk.iloc[-1]
        hi, lo = swings(wh, wl, 2); raw_s = 0.0; nd = []
        if len(hi) >= 2 and len(lo) >= 2:
            hh = wh[hi[-1]] > wh[hi[-2]]; hl = wl[lo[-1]] > wl[lo[-2]]
            if hh and hl: raw_s += 1.5; nd.append("Haftalık yapı: yüksek tepe + yüksek dip")
            elif (not hh) and (not hl): raw_s -= 1.5; nd.append("Haftalık yapı: düşük tepe + düşük dip")
            else: nd.append("Haftalık yapı karışık")
        e10, e30 = wk.close.ewm(span=10, adjust=False).mean(), wk.close.ewm(span=30, adjust=False).mean()
        raw_s += 1.0 if e10.iloc[-1] > e30.iloc[-1] else -1.0; nd.append("Haftalık EMA10 " + (">" if e10.iloc[-1] > e30.iloc[-1] else "<") + " EMA30")
        raw_s += 0.5 if wc[-1] > e30.iloc[-1] else -0.5
        mh = wk.mhist; raw_s += (0.5 if mh.iloc[-1] > 0 else -0.5) + (0.5 if mh.iloc[-1] > mh.iloc[-2] else -0.5); nd.append("Haftalık MACD histogramı " + ("pozitif" if mh.iloc[-1] > 0 else "negatif") + (", yükseliyor" if mh.iloc[-1] > mh.iloc[-2] else ", düşüyor"))
        rs = float(x.rsi)
        raw_s += 0.5 if rs > 55 else -0.5 if rs < 45 else 0; nd.append(f"Haftalık RSI {rs:.0f}" + (" (aşırı alım bölgesi)" if rs > 70 else " (aşırı satım bölgesi)" if rs < 30 else ""))
        if rs > 70: raw_s -= 0.3
        r26 = wc[-26:]; pos = (wc[-1] - r26.min()) / (r26.max() - r26.min() + 1e-9); raw_s += 0.5 if pos > 0.7 else -0.5 if pos < 0.3 else 0
        nd.append(f"26 haftalık aralığın %{pos*100:.0f} seviyesinde")
        dvw = _div(wk, swings(wh, wl, 3)[0], swings(wh, wl, 3)[1])
        for i in dvw: raw_s += i["yon"] * i["w"] * 0.8; nd.append("Haftalık " + i["tip"])
        lv = _levels(wh, wl, 3); up, dn = _near(lv, c0)
        p = float(np.clip(raw_s / 6 * 100, -100, 100))
        out.append(dict(ad="Orta vade", sure="1-3 ay · haftalık grafik", puan=p, yon=_yon(p), neden=nd, up=up[:2], dn=dn[:2], sinyal=""))
    else: out.append(dict(ad="Orta vade", sure="1-3 ay · haftalık grafik", puan=np.nan, yon="Veri yetersiz", neden=["Haftalık analiz için yeterli geçmiş yok"], up=[], dn=[], sinyal=""))
    if len(d) >= 255 and wk is not None and len(wk) >= 50:
        raw_s = 0.0; nd = []
        e200 = d.ema200; sl = float(e200.iloc[-1] / e200.iloc[-21] - 1)
        raw_s += 1.0 if sl > 0.01 else -1.0 if sl < -0.01 else 0; nd.append(f"EMA200 eğimi son 1 ayda %{sl*100:+.1f}")
        raw_s += 1.0 if c0 > e200.iloc[-1] else -1.0; nd.append("Fiyat EMA200 " + ("üstünde" if c0 > e200.iloc[-1] else "altında"))
        hi52, lo52 = float(d.high.tail(252).max()), float(d.low.tail(252).min()); pos = (c0 - lo52) / (hi52 - lo52 + 1e-9)
        raw_s += 1.0 if pos > 0.65 else -1.0 if pos < 0.35 else 0; nd.append(f"52 haftalık aralığın %{pos*100:.0f} seviyesinde")
        ret = float(c0 / c[-253] - 1) if len(c) > 253 else float(c0 / c[0] - 1)
        raw_s += 1.0 if ret > ENFL else -1.0 if ret < 0 else 0; nd.append(f"12 aylık getiri %{ret*100:.0f} (enflasyon ≈ %{ENFL*100:.0f} referansıyla " + ("üstünde)" if ret > ENFL else "altında)"))
        dd = c0 / hi52 - 1
        if dd < -0.30: raw_s -= 0.5; nd.append(f"52 haftalık zirveden %{dd*100:.0f} geride")
        wh, wl = wk.high.to_numpy(float), wk.low.to_numpy(float); hi, lo = swings(wh, wl, 5)
        if len(hi) >= 2 and len(lo) >= 2:
            hh = wh[hi[-1]] > wh[hi[-2]]; hl = wl[lo[-1]] > wl[lo[-2]]
            if hh and hl: raw_s += 1.0; nd.append("Uzun vadeli yapı: yükselen tepe ve dipler")
            elif (not hh) and (not hl): raw_s -= 1.0; nd.append("Uzun vadeli yapı: alçalan tepe ve dipler")
        lv = _levels(wh, wl, 5, 0.04); up, dn = _near(lv, c0, hi52, lo52)
        p = float(np.clip(raw_s / 5.5 * 100, -100, 100))
        out.append(dict(ad="Uzak vade", sure="6-12 ay · haftalık/aylık yapı", puan=p, yon=_yon(p), neden=nd, up=up[:2], dn=dn[:2], sinyal=""))
    else: out.append(dict(ad="Uzak vade", sure="6-12 ay · haftalık/aylık yapı", puan=np.nan, yon="Veri yetersiz", neden=["Uzun vadeli okuma için en az ~1 yıllık geçmiş gerekir"], up=[], dn=[], sinyal=""))
    return out, ay

def ekstra(d, R_=None):
    c = d.close; v = d.volume; x = d.iloc[-1]; e = {}
    obv = (np.sign(c.diff().fillna(0)) * v).cumsum(); po = float(c.iloc[-1] / c.iloc[-21] - 1); oo = float(obv.iloc[-1] - obv.iloc[-21])
    e["hacim"] = "Hacim fiyat hareketini teyit ediyor" if (po > 0 and oo > 0) or (po < 0 and oo < 0) else "Hacim fiyatla uyumsuz (OBV ters yönde)"
    bw = d.bw.dropna().tail(250); pct = float((bw <= d.bw.iloc[-1]).mean()) if len(bw) > 50 else np.nan
    e["oynaklik"] = "Bollinger bandı çok dar: oynaklık genişlemesi öncesi sıkışma olabilir" if pct < 0.2 else "Bollinger bandı geniş: oynaklık yüksek bölgede" if pct > 0.8 else "Oynaklık normal aralıkta"
    e["atr"] = float(x.atr / x.close * 100)
    sup, res = E.sr(d); c0 = float(c.iloc[-1])
    e["stop"] = c0 - 2 * float(x.atr)
    if sup and res:
        up = res[0][0] - c0; dn = c0 - sup[0][0]; e["rr"] = up / dn if dn > 0 else np.nan
    else: e["rr"] = np.nan
    if R_ is not None and "Getiri3A" in R_ and len(R_) > 20:
        g = float(c0 / c.iloc[-64] - 1) if len(c) > 64 else np.nan
        e["rs"] = float((R_.Getiri3A.dropna() <= g).mean() * 100) if pd.notna(g) else np.nan; e["g3"] = g
    else: e["rs"] = np.nan; e["g3"] = np.nan
    return e

def gecmis(d, adim=3, ileri=10, geri=700):
    n = len(d); rows = []; c = d.close.to_numpy(float)
    for i in range(max(160, n - geri), n - ileri, adim):
        try: p = analyze(d.iloc[:i + 1])["puan"]
        except Exception: continue
        rows.append((p, c[i + ileri] / c[i] - 1))
    if not rows: return pd.DataFrame()
    t = pd.DataFrame(rows, columns=["puan", "getiri"]); out = []
    for ad, m in [("Radar yukarı (≥ +30)", t.puan >= 30), ("Radar aşağı (≤ −30)", t.puan <= -30), ("Belirsiz", t.puan.abs() < 30), ("Tüm günler", t.puan.notna())]:
        s = t[m]
        out.append(dict(Durum=ad, Gozlem=len(s), Ort_10G=round(float(s.getiri.mean() * 100), 2) if len(s) else np.nan, Medyan_10G=round(float(s.getiri.median() * 100), 2) if len(s) else np.nan, Pozitif_Orani=round(float((s.getiri > 0).mean() * 100), 0) if len(s) else np.nan))
    return pd.DataFrame(out)

def _fmt(l): return ", ".join(f"{p:.2f}" for p in l) if l else "—"

def analist_notu(sym, uf, ek, c0):
    out = []
    for h in uf:
        if pd.isna(h["puan"]): out.append(f"**{h['ad']} ({h['sure']})**: {h['neden'][0]}."); continue
        up, dn = h["up"], h["dn"]
        t = f"**{h['ad']} ({h['sure']})** — yön: **{h['yon']}**, puan {h['puan']:+.0f}. Öne çıkanlar: " + "; ".join(h["neden"][:6]) + ". "
        if up: t += f"Yukarı senaryo: {up[0]:.2f} üzerinde kalıcılık olursa sıradaki bölge {up[1]:.2f}" if len(up) > 1 else f"Yukarı senaryo: {up[0]:.2f} üzerinde kalıcılık"
        if up: t += ". "
        if dn: t += f"Aşağı senaryo: {dn[0]:.2f} altında kapanış yapı bozulması sayılır, sıradaki bölge {dn[1]:.2f}." if len(dn) > 1 else f"Aşağı senaryo: {dn[0]:.2f} altında kapanış yapı bozulması sayılır."
        out.append(t)
    ys = [h["yon"] for h in uf if h["yon"] in ("Yukarı", "Aşağı")]
    if len(ys) >= 2 and len(set(ys)) == 1 and len(ys) == sum(1 for h in uf if pd.notna(h["puan"])): out.append(f"**Zaman dilimi uyumu:** Tüm ufuklar {ys[0].lower()} yönde hizalı; bu genelde tek ufuktaki sinyalden daha güvenilir bir tablo sayılır.")
    elif len(set(ys)) > 1: out.append("**Zaman dilimi uyumu:** Ufuklar birbirinden ayrışıyor; kısa vadeli hareket uzun vadeli yöne ters olabilir, bu yüzden sinyaller daha temkinli okunmalı.")
    n = [ek["hacim"], ek["oynaklik"]]
    if pd.notna(ek.get("rs")): n.append(f"Son 3 ay getirisi evren içinde %{ek['rs']:.0f}. yüzdelik dilimde (100 = en güçlü)")
    if pd.notna(ek.get("rr")): n.append(f"En yakın destek/direnç oranına göre getiri/risk ≈ {ek['rr']:.1f}")
    n.append(f"Günlük ATR %{ek['atr']:.1f}; 2 ATR altı {ek['stop']:.2f}")
    out.append("**Analist notları:** " + "; ".join(n) + ".")
    return out

def veri_paketi(sym, uf, ek, c0, ge, ay=None, ozet=""):
    L = [f"Hisse: {sym}; son fiyat {c0:.2f} TL."]
    if ay is not None:
        L.append("Tuzaklar: " + ("; ".join(i["tip"] + " @" + f"{i['seviye']:.2f}" for i in ay["traps"]) or "yok") + f". Zarar kes referansları: yapı {ay['stops']['yapi']:.2f}, 2ATR {ay['stops']['atr']:.2f}, iz süren {ay['stops']['trailing']:.2f}.")
    if ozet: L.append(ozet)
    for h in uf: L.append(f"{h['ad']} ({h['sure']}): yön={h['yon']}, puan={h['puan'] if pd.isna(h['puan']) else round(h['puan'])}; gerekçeler={'; '.join(h['neden'][:8])}; yukarı seviyeler={_fmt(h['up'])}; aşağı seviyeler={_fmt(h['dn'])}")
    L.append(f"Hacim: {ek['hacim']}. Oynaklık: {ek['oynaklik']}. ATR%={ek['atr']:.1f}. Getiri/risk={ek['rr'] if pd.isna(ek['rr']) else round(ek['rr'], 2)}. Göreceli güç yüzdelik={ek['rs'] if pd.isna(ek['rs']) else round(ek['rs'])}.")
    if ge is not None and len(ge): L.append("Geçmiş radar performansı (10 gün ileri): " + "; ".join(f"{r.Durum}: n={r.Gozlem}, medyan %{r.Medyan_10G}, pozitif oranı %{r.Pozitif_Orani}" for r in ge.itertuples()))
    return "\n".join(L)

def llm_yorum(paket, anahtar, model="gpt-4o-mini"):
    from openai import OpenAI
    sis = ("Sen deneyimli bir teknik analistsin. Sadece verilen verileri kullan, veri uydurma. Türkçe yaz. Yakın (1-4 hafta), orta (1-3 ay) ve uzak (6-12 ay) vade için ayrı ayrı grafik okuması yap; "
           "her ufuk için ana senaryo, alternatif senaryo ve geçersizlik seviyesini ver. Çelişen sinyalleri ve verinin sınırlarını belirt. Yatırım tavsiyesi, al/sat çağrısı veya kesin fiyat hedefi verme. Enflasyonun (~%30) nominal getirileri şişirdiğini hatırla. En fazla 350 kelime.")
    cl = OpenAI(api_key=anahtar)
    rsp = cl.chat.completions.create(model=model, messages=[{"role": "system", "content": sis}, {"role": "user", "content": paket}], temperature=0.3, max_tokens=900)
    return rsp.choices[0].message.content


def derin_tarama(symbols, R_=None, progress=None):
    rows = []; N = len(symbols)
    for k, s in enumerate(symbols):
        try:
            df = E.prices(s)
            if len(df) < 150: continue
            d = E.indicators(df); uf, ay = ufuklar(d); ek = ekstra(d, R_)
            ys = [h["yon"] for h in uf]; dv_ = [h for h in uf if pd.notna(h["puan"])]
            yk = [h["yon"] for h in dv_ if h["yon"] in ("Yukarı", "Aşağı")]
            hiz = "3/3 yukarı" if len(dv_) == 3 and ys.count("Yukarı") == 3 else "3/3 aşağı" if len(dv_) == 3 and ys.count("Aşağı") == 3 else "2/3 yukarı" if yk.count("Yukarı") == 2 else "2/3 aşağı" if yk.count("Aşağı") == 2 else "Karışık"
            rows.append(dict(Sembol=s, Fiyat=round(ay["close"], 2), Yakin=uf[0]["yon"], YakinPuan=round(uf[0]["puan"]), Orta=uf[1]["yon"], OrtaPuan=None if pd.isna(uf[1]["puan"]) else round(uf[1]["puan"]),
                Uzak=uf[2]["yon"], UzakPuan=None if pd.isna(uf[2]["puan"]) else round(uf[2]["puan"]), Hizalama=hiz, RadarPuan=round(ay["puan"]), Tuzak="; ".join(i["tip"] for i in ay["traps"]),
                TuzakYon=int(np.sign(sum(i["yon"] * i["w"] for i in ay["traps"]))) if ay["traps"] else 0, Hacim="Teyitli" if ek["hacim"].startswith("Hacim fiyat") else "Uyumsuz", Sikisma=ek["oynaklik"].startswith("Bollinger bandı çok dar"),
                GetiriRisk=None if pd.isna(ek["rr"]) else round(ek["rr"], 1), GoreceliGuc=None if pd.isna(ek["rs"]) else round(ek["rs"]), StopYapi=round(ay["stops"]["yapi"], 2), StopATR=round(ay["stops"]["atr"], 2),
                IslemHacmi=round(float(d.volma.iloc[-1] * d.close.iloc[-1] / 1e6), 1) if pd.notna(d.volma.iloc[-1]) else np.nan))
        except Exception:
            pass
        if progress and k % 10 == 0: progress((k + 1) / N, s)
    return pd.DataFrame(rows)

def pozisyon_durum(sym, maliyet, max_zarar=0.08):
    df = E.prices(sym)
    if len(df) < 120: return None
    d = E.indicators(df); a = analyze(d); c0 = float(d.close.iloc[-1]); st_ = a["stops"]; kz = c0 / maliyet - 1 if maliyet else np.nan
    kirmizi, sari = [], []
    if c0 < st_["yapi"]: kirmizi.append(f"Kapanış yapı stopunun ({st_['yapi']:.2f}) altında")
    if pd.notna(kz) and kz <= -max_zarar: kirmizi.append(f"Maliyete göre %{kz*100:.1f} zarar, sınır %{max_zarar*100:.0f}")
    if any(i["tip"].startswith("Boğa tuzağı (") for i in a["traps"]): kirmizi.append("Boğa tuzağı gerçekleşti")
    if a["puan"] <= -50 and "Düşen" in a["state"]: kirmizi.append(f"Radar puanı {a['puan']:+.0f} ve düşen trend")
    if c0 < st_["trailing"]: sari.append(f"Fiyat iz süren stopun ({st_['trailing']:.2f}) altında")
    if st_["yapi"] <= c0 < st_["yapi"] * 1.03: sari.append("Fiyat yapı stopuna %3'ten yakın")
    if a["puan"] <= -25: sari.append(f"Radar puanı {a['puan']:+.0f}")
    for i in a["div"] + a["candles"] + a["traps"]:
        if i["yon"] < 0 and (i.get("lag", 0) == 0): sari.append(i.get("tip", i.get("ad")))
    durum = "🔴 Zarar kes uyarısı" if kirmizi else "🟡 Dikkat" if sari else "🟢 Normal"
    return dict(Sembol=sym, Maliyet=maliyet, Fiyat=round(c0, 2), KarZarar=round(kz * 100, 1) if pd.notna(kz) else np.nan, Durum=durum, YapiStop=round(st_["yapi"], 2), ATRStop=round(st_["atr"], 2),
                IzStop=round(st_["trailing"], 2), RadarPuan=round(a["puan"]), Neden="; ".join(kirmizi + sari) if (kirmizi or sari) else "Stop seviyeleri üstünde, bearish tetikleyici yok")

def evren_ozeti(R_, DT=None):
    if R_ is None or R_.empty: return ""
    t = f"Evren: {len(R_)} hisse tarandı. Yukarı yönlü: {int((R_.Yon == 'Yukarı').sum())}, aşağı yönlü: {int((R_.Yon == 'Aşağı').sum())}, belirsiz: {int((R_.Yon == 'Belirsiz').sum())}. "
    t += f"Ayı tuzağı gerçekleşen: {int(R_.Tuzak.str.contains('Ayı tuzağı \\(', na=False).sum())}; boğa tuzağı gerçekleşen: {int(R_.Tuzak.str.contains('Boğa tuzağı \\(', na=False).sum())}. "
    t += f"Boğa uyumsuzluğu: {int(R_.Uyumsuzluk.str.contains('Boğa', na=False).sum())}, ayı uyumsuzluğu: {int(R_.Uyumsuzluk.str.contains('Ayı', na=False).sum())}."
    return t

def gemini_yorum(paket, anahtar, model=None):
    import requests
    base = "https://generativelanguage.googleapis.com/v1beta"; hdr = {"x-goog-api-key": anahtar, "Content-Type": "application/json"}
    adaylar = [model] if model else []
    try:
        rr = requests.get(base + "/models", headers=hdr, params={"pageSize": 200}, timeout=20).json()
        ms = []
        for m in rr.get("models", []):
            nm = m.get("name", "").replace("models/", "")
            if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in nm and not any(x in nm for x in ("tts", "live", "image", "omni", "audio", "native", "embedding", "robotics", "computer", "exp")):
                ms.append(nm)
        adaylar += sorted(sorted(set(ms), reverse=True), key=lambda x: ("lite" in x) + ("preview" in x))[:4]
    except Exception:
        pass
    adaylar += ["gemini-3.6-flash", "gemini-2.5-flash"]
    sis = ("Sen deneyimli bir teknik analistsin. Sadece verilen verileri kullan, veri uydurma. Türkçe yaz. Yakın (1-4 hafta), orta (1-3 ay) ve uzak (6-12 ay) vade için ayrı ayrı grafik okuması yap; her vade için ana senaryo, "
           "alternatif senaryo ve geçersizlik seviyesini ver. Tuzak (ayı/boğa tuzağı) bulgularını ve zarar kes referanslarını mutlaka yorumla; çelişen sinyalleri ve verinin sınırlarını belirt. Yatırım tavsiyesi, al/sat çağrısı veya kesin fiyat hedefi verme; "
           "zarar kes seviyeleri risk yönetimi referansıdır. Enflasyonun (~%30) nominal getirileri şişirdiğini hatırla. En fazla 400 kelime.")
    govde = {"systemInstruction": {"parts": [{"text": sis}]}, "contents": [{"role": "user", "parts": [{"text": paket}]}], "generationConfig": {"temperature": 0.3, "maxOutputTokens": 1800}}
    son = "model bulunamadı"
    for m in dict.fromkeys(adaylar):
        try:
            rp = requests.post(f"{base}/models/{m}:generateContent", headers=hdr, json=govde, timeout=60)
            if rp.status_code == 200:
                cs = rp.json().get("candidates", [])
                if cs:
                    tx = "".join(p.get("text", "") for p in cs[0].get("content", {}).get("parts", []))
                    if tx.strip(): return tx, m
                son = f"{m}: boş yanıt"
            else:
                son = f"{m}: HTTP {rp.status_code} {rp.text[:160]}"
                if rp.status_code in (401, 403): break
        except Exception as ex:
            son = f"{m}: {type(ex).__name__}"
    raise RuntimeError(son)
