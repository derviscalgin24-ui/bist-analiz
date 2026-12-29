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

def analyze(d):
    d = d.dropna(subset=["close", "ema200", "rsi", "atr"]) if False else d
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
    sup, res = E.sr(d)
    c0 = float(c[-1]); ns = sup[0][0] if sup else np.nan; nr = res[0][0] if res else np.nan
    lvl_w = 0.0; lvl_t = []
    if pd.notna(ns) and (c0 / ns - 1) < 0.02: lvl_w += 0.5; lvl_t.append(f"Fiyat desteğe yakın ({ns:.2f})")
    if pd.notna(nr) and (nr / c0 - 1) < 0.02: lvl_w -= 0.5; lvl_t.append(f"Fiyat dirence yakın ({nr:.2f})")
    rsi_w = 0.5 if x.rsi < 30 else -0.5 if x.rsi > 70 else 0.0
    sd = sum(i["yon"] * i["w"] for i in dv); sc = float(np.clip(sum(i["yon"] * i["w"] for i in cd), -2.5, 2.5)); se = float(np.clip(sum(i["yon"] * i["w"] for i in ev), -3.0, 3.0))
    raw = st_w + ema_w + float(np.clip(sd, -3.5, 3.5)) + sc + se + lvl_w + rsi_w
    puan = float(np.clip(raw / 8 * 100, -100, 100))
    yonler = [np.sign(v) for v in (st_w + ema_w, sd, sc, se) if v != 0]
    ref = np.sign(puan) if puan != 0 else 0
    teyit = sum(1 for v in yonler if v == ref) if ref else 0
    grp = sum(1 for v in (sd, sc, se) if v != 0)
    yon = "Yukarı" if puan >= 30 else "Aşağı" if puan <= -30 else "Belirsiz"
    trend_yon = np.sign(st_w + ema_w)
    if yon == "Belirsiz": sinyal = "Net sinyal yok"
    elif grp == 0: sinyal = "Trend devamı (yeni tetikleyici yok)"
    elif trend_yon and trend_yon != np.sign(puan): sinyal = "Olası dönüş: " + ("yukarı" if puan > 0 else "aşağı")
    else: sinyal = "Trend teyidi: " + ("yukarı" if puan > 0 else "aşağı")
    sig = float(np.std(np.diff(np.log(c[-61:])))) if n > 62 else float(np.nan)
    rg = {}
    for nm, h in (("1H", 5), ("1A", 21)):
        rg[nm] = (c0 * float(np.exp(-sig * np.sqrt(h))), c0 * float(np.exp(sig * np.sqrt(h)))) if np.isfinite(sig) else (np.nan, np.nan)
    sondip = float(low[lo[-1]]) if lo else np.nan; sontepe = float(hgh[hi[-1]]) if hi else np.nan
    return dict(puan=puan, yon=yon, sinyal=sinyal, teyit=teyit, state=state, div=dv, candles=cd, events=ev, lvl=lvl_t, sup=sup, res=res,
                hi=hi, lo=lo, range=rg, sigma=sig, sondip=sondip, sontepe=sontepe, close=c0, rsi=float(x.rsi), adx=float(x.adx))

def explain(sym, a):
    p = [f"**{sym}**: {a['state']}. Güncel radar puanı {a['puan']:+.0f} (−100 aşağı, +100 yukarı); yön **{a['yon']}**, durum: {a['sinyal']}."]
    if a["div"]: p.append("Uyumsuzluk: " + " ".join(i["tip"] + " – " + i["ack"] for i in a["div"]))
    if a["candles"]: p.append("Mum formasyonu: " + ", ".join(f"{i['ad']} ({'bugün' if i['lag'] == 0 else 'dün'})" for i in a["candles"]) + ".")
    if a["events"]: p.append("Trend değişimi işaretleri: " + "; ".join(i["ad"] for i in a["events"]) + ".")
    if a["lvl"]: p.append("; ".join(a["lvl"]) + ".")
    if not (a["div"] or a["candles"] or a["events"]): p.append("Bugün belirgin bir uyumsuzluk, mum formasyonu ya da trend değişimi tespit edilmedi.")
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
                nDiv=len(a["div"]), nMum=len(a["candles"]), nOlay=len(a["events"])))
        except Exception:
            continue
    return pd.DataFrame(rows)

def chart(sym, bars=130):
    df = E.prices(sym); d = E.indicators(df); a = analyze(d); n = len(d); s0 = max(0, n - bars); t = d.iloc[s0:]; ix = t.index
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
    last = ix[-1]; end = last + pd.Timedelta(days=16); r1, r2 = a["range"]["1H"], a["range"]["1A"]
    if np.isfinite(r2[0]):
        fig.add_shape(type="rect", x0=last, x1=end, y0=r2[0], y1=r2[1], fillcolor="rgba(120,120,255,0.08)", line=dict(color="rgba(120,120,255,0.5)", dash="dot", width=1), row=1, col=1)
        fig.add_shape(type="rect", x0=last, x1=end, y0=r1[0], y1=r1[1], fillcolor="rgba(255,193,7,0.15)", line=dict(color="rgba(255,193,7,0.7)", width=1), row=1, col=1)
        fig.add_annotation(x=end, y=r1[1], text="1 hafta bandı", showarrow=False, xanchor="right", yanchor="bottom", font=dict(size=10), row=1, col=1)
        fig.add_annotation(x=end, y=r2[1], text="1 ay bandı", showarrow=False, xanchor="right", yanchor="bottom", font=dict(size=10), row=1, col=1)
    fig.add_scatter(x=ix, y=t.rsi, name="RSI", line=dict(color="#ab47bc"), row=2, col=1)
    fig.add_hline(y=70, line=dict(color="#ef5350", dash="dot", width=1), row=2, col=1); fig.add_hline(y=30, line=dict(color="#4caf50", dash="dot", width=1), row=2, col=1)
    fig.add_scatter(x=ix, y=t.macd, name="MACD", line=dict(color="#42a5f5"), row=3, col=1); fig.add_scatter(x=ix, y=t.msig, name="Sinyal", line=dict(color="#ffb300"), row=3, col=1)
    fig.update_layout(height=760, xaxis_rangeslider_visible=False, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"), dragmode=False)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])], range=[ix[0], end])
    return fig, a
