import numpy as np, pandas as pd
import engine as E

def _piv(d, w=4):
    hi = d.high.values; lo = d.low.values; H = []; L = []
    for i in range(w, len(d) - w):
        if hi[i] == hi[i-w:i+w+1].max(): H.append((i, float(hi[i])))
        if lo[i] == lo[i-w:i+w+1].min(): L.append((i, float(lo[i])))
    return H, L

def _mk(name, yon, durum, conf, hedef, iptal, acik, seviye=np.nan):
    return dict(Formasyon=name, Yon=yon, Durum=durum, Guven=int(min(conf, 95)), Hedef=round(float(hedef), 2) if pd.notna(hedef) else np.nan,
                Iptal=round(float(iptal), 2) if pd.notna(iptal) else np.nan, Aciklama=acik, Seviye=round(float(seviye), 2) if pd.notna(seviye) else np.nan)

def detect(df):
    d = df.tail(140).copy(); n = len(d)
    if n < 90: return []
    c = float(d.close.iloc[-1]); vr = float(d.volume.iloc[-1] / d.volma.iloc[-1]) if d.volma.iloc[-1] else 1.0
    up = c > d.ema50.iloc[-1]; out = []; H, L = _piv(d)
    def bonus(bull, brk):
        b = 0
        if brk and vr > 1.2: b += 10
        if (bull and up) or ((not bull) and not up): b += 10
        return b
    for kind in ("dip", "tepe"):
        P = L if kind == "dip" else H; P = [p for p in P if p[0] >= n - 80]
        best = None
        for a in range(len(P) - 1):
            for b in range(a + 1, len(P)):
                (i, x), (j, y) = P[a], P[b]
                if not 10 <= j - i <= 70 or abs(x - y) / min(x, y) > 0.04 or j < n - 45: continue
                seg = d.iloc[i:j + 1]
                if kind == "dip":
                    nk = float(seg.high.max()); dep = nk / min(x, y) - 1
                    if dep < 0.06: continue
                    dur = "Kırılım" if c > nk else "Kırılıma yakın" if c >= nk * 0.97 else "Oluşuyor"
                    cand = (dur, nk, min(x, y), dep)
                else:
                    nk = float(seg.low.min()); dep = max(x, y) / nk - 1
                    if dep < 0.06: continue
                    dur = "Kırılım" if c < nk else "Kırılıma yakın" if c <= nk * 1.03 else "Oluşuyor"
                    cand = (dur, nk, max(x, y), dep)
                if best is None or j > best[0]: best = (j,) + cand
        if best:
            _, dur, nk, ex, dep = best; brk = dur == "Kırılım"
            if kind == "dip": out.append(_mk("Çift dip (W)", "Yükseliş", dur, 45 + min(dep * 100, 15) + (15 if brk else 8 if dur != "Oluşuyor" else 0) + bonus(True, brk), nk + (nk - ex), ex * 0.99, f"İki dip {ex:.2f} civarında; boyun çizgisi {nk:.2f}. Hedef, formasyon yüksekliğinin kırılımdan sonra tekrarı.", nk))
            else: out.append(_mk("Çift tepe (M)", "Düşüş", dur, 45 + min(dep * 100, 15) + (15 if brk else 8 if dur != "Oluşuyor" else 0) + bonus(False, brk), nk - (ex - nk), ex * 1.01, f"İki tepe {ex:.2f} civarında; boyun çizgisi {nk:.2f}. Çizginin altına kapanış düşüş sinyali.", nk))
    for kind in ("obo", "tobo"):
        P = H if kind == "obo" else L; P = [p for p in P if p[0] >= n - 100]
        if len(P) >= 3:
            (i1, a), (i2, b), (i3, e) = P[-3:]
            if kind == "obo" and b > a * 1.03 and b > e * 1.03 and abs(a - e) / ((a + e) / 2) < 0.07:
                nk = (d.low.iloc[i1:i2 + 1].min() + d.low.iloc[i2:i3 + 1].min()) / 2; dur = "Kırılım" if c < nk else "Kırılıma yakın" if c <= nk * 1.03 else "Oluşuyor"
                out.append(_mk("Omuz-baş-omuz (OBO)", "Düşüş", dur, 50 + (15 if dur == "Kırılım" else 5) + bonus(False, dur == "Kırılım"), nk - (b - nk), b * 1.01, f"Baş {b:.2f}, omuzlar {a:.2f}/{e:.2f}, boyun çizgisi {nk:.2f}.", nk))
            if kind == "tobo" and b < a * 0.97 and b < e * 0.97 and abs(a - e) / ((a + e) / 2) < 0.07:
                nk = (d.high.iloc[i1:i2 + 1].max() + d.high.iloc[i2:i3 + 1].max()) / 2; dur = "Kırılım" if c > nk else "Kırılıma yakın" if c >= nk * 0.97 else "Oluşuyor"
                out.append(_mk("Ters OBO", "Yükseliş", dur, 50 + (15 if dur == "Kırılım" else 5) + bonus(True, dur == "Kırılım"), nk + (nk - b), b * 0.99, f"Baş {b:.2f}, omuzlar {a:.2f}/{e:.2f}, boyun çizgisi {nk:.2f}.", nk))
    Hs = [p for p in H if p[0] >= n - 70]; Ls = [p for p in L if p[0] >= n - 70]
    if len(Hs) >= 2 and len(Ls) >= 2:
        sh = np.polyfit([p[0] for p in Hs], [p[1] for p in Hs], 1)[0] / c; sl = np.polyfit([p[0] for p in Ls], [p[1] for p in Ls], 1)[0] / c
        hl = np.polyval(np.polyfit([p[0] for p in Hs], [p[1] for p in Hs], 1), n - 1); ll = np.polyval(np.polyfit([p[0] for p in Ls], [p[1] for p in Ls], 1), n - 1)
        hgt = max(p[1] for p in Hs) - min(p[1] for p in Ls); T = 0.0006
        if abs(sh) < T and sl > T:
            dur = "Kırılım" if c > hl else "Kırılıma yakın" if c >= hl * 0.97 else "Oluşuyor"
            out.append(_mk("Yükselen üçgen", "Yükseliş", dur, 50 + (15 if dur == "Kırılım" else 8 if dur != "Oluşuyor" else 0) + bonus(True, dur == "Kırılım"), hl + hgt, ll * 0.99, f"Yatay direnç {hl:.2f}, yükselen dipler.", hl))
        elif abs(sl) < T and sh < -T:
            dur = "Kırılım" if c < ll else "Kırılıma yakın" if c <= ll * 1.03 else "Oluşuyor"
            out.append(_mk("Alçalan üçgen", "Düşüş", dur, 50 + (15 if dur == "Kırılım" else 8 if dur != "Oluşuyor" else 0) + bonus(False, dur == "Kırılım"), ll - hgt, hl * 1.01, f"Yatay destek {ll:.2f}, alçalan tepeler.", ll))
        elif sh < -T and sl > T:
            out.append(_mk("Simetrik üçgen (sıkışma)", "Nötr", "Oluşuyor", 45 + (10 if abs(hl - ll) / c < 0.06 else 0), np.nan, np.nan, f"Tepeler alçalıyor, dipler yükseliyor; {ll:.2f} - {hl:.2f} arası daralıyor. Yön kırılımla belli olur.", np.nan))
    seg = d.tail(110)
    il = int(np.argmax(seg.high.values[:80])); left = float(seg.high.values[il]); ib = il + int(np.argmin(seg.low.values[il:-8])); bot = float(seg.low.values[ib])
    dep = left / bot - 1; span = len(seg) - il
    if 0.12 <= dep <= 0.5 and 0.25 <= (ib - il) / span <= 0.75 and ib < len(seg) - 12:
        after = seg.high.values[ib:]; rim = float(after.max()); ir = ib + int(after.argmax()); hd = rim / float(seg.low.values[ir:].min()) - 1
        if 0.93 * left <= rim <= 1.04 * left and 0.02 <= hd <= 0.13 and len(seg) - ir <= 25 and c >= left * 0.9:
            dur = "Kırılım" if c > rim else "Kırılıma yakın" if c >= rim * 0.97 else "Oluşuyor"
            out.append(_mk("Fincan-kulp", "Yükseliş", dur, 50 + (15 if dur == "Kırılım" else 8 if dur != "Oluşuyor" else 0) + bonus(True, dur == "Kırılım"), rim + (left - bot), float(seg.low.values[ir:].min()) * 0.99, f"Fincan tabanı {bot:.2f}, kenar {left:.2f}, kulp geri çekilmesi %{hd*100:.0f}.", rim))
    cl = d.close.values
    for fl in range(4, 14):
        for pl in range(4, 16):
            e = n - fl - 1; s0 = e - pl
            if s0 < 0: continue
            pole = cl[e] / cl[s0] - 1; fr = d.iloc[n - fl:]; rng = (fr.high.max() - fr.low.min()) / cl[e]; drift = cl[-1] / cl[e] - 1
            if pole >= 0.15 and rng < 0.10 and -0.08 <= drift <= 0.01 and c >= fr.high.max() * 0.96:
                out.append(_mk("Boğa bayrağı", "Yükseliş", "Kırılıma yakın" if c < fr.high.max() else "Kırılım", 55 + bonus(True, c >= fr.high.max()), fr.high.max() + (cl[e] - cl[s0]), fr.low.min() * 0.99, f"%{pole*100:.0f} sert yükseliş sonrası dar konsolidasyon.", float(fr.high.max()))); break
            if pole <= -0.15 and rng < 0.10 and -0.01 <= drift <= 0.08 and c <= fr.low.min() * 1.04:
                out.append(_mk("Ayı bayrağı", "Düşüş", "Kırılıma yakın" if c > fr.low.min() else "Kırılım", 55 + bonus(False, c <= fr.low.min()), fr.low.min() - (cl[s0] - cl[e]), fr.high.max() * 1.01, f"%{abs(pole)*100:.0f} sert düşüş sonrası dar konsolidasyon.", float(fr.low.min()))); break
        else: continue
        break
    hh = float(d.high.iloc[-61:-1].max()); ll2 = float(d.low.iloc[-61:-1].min())
    if c > hh: out.append(_mk("60 gün direnç kırılımı", "Yükseliş", "Kırılım", 55 + bonus(True, True), c + (hh - ll2) * 0.5, hh * 0.98, f"Son 60 günün zirvesi {hh:.2f} aşıldı; hacim oranı {vr:.1f}.", hh))
    elif c >= hh * 0.98: out.append(_mk("60 gün direnç kırılımı", "Yükseliş", "Kırılıma yakın", 45 + bonus(True, False), np.nan, hh * 0.96, f"Fiyat 60 günlük zirveye ({hh:.2f}) %2'den yakın.", hh))
    if c < ll2: out.append(_mk("60 gün destek kırılımı", "Düşüş", "Kırılım", 55 + bonus(False, True), c - (hh - ll2) * 0.5, ll2 * 1.02, f"Son 60 günün dibi {ll2:.2f} kırıldı; hacim oranı {vr:.1f}.", ll2))
    x = d.tail(6)
    if (x.ema50 > x.ema200).iloc[-1] and not (x.ema50 > x.ema200).iloc[0]: out.append(_mk("Altın kesişim (EMA50/200)", "Yükseliş", "Kırılım", 55 + bonus(True, False), np.nan, np.nan, "EMA 50, EMA 200'ü son 5 günde yukarı kesti.", np.nan))
    if (x.ema50 < x.ema200).iloc[-1] and not (x.ema50 < x.ema200).iloc[0]: out.append(_mk("Ölüm kesişimi (EMA50/200)", "Düşüş", "Kırılım", 55 + bonus(False, False), np.nan, np.nan, "EMA 50, EMA 200'ü son 5 günde aşağı kesti.", np.nan))
    if d.bw.iloc[-1] <= d.bw.tail(120).quantile(0.2): out.append(_mk("Bollinger sıkışması", "Nötr", "Oluşuyor", 45, np.nan, np.nan, "Bant genişliği son 120 günün en dar %20'sinde; güçlü hareket öncesi sessizlik olabilir.", np.nan))
    if len(L) >= 2 and L[-1][0] >= n - 25 and 8 <= L[-1][0] - L[-2][0] <= 40 and L[-1][1] < L[-2][1] and d.rsi.iloc[L[-1][0]] > d.rsi.iloc[L[-2][0]] + 3:
        out.append(_mk("Pozitif uyumsuzluk (RSI)", "Yükseliş", "Oluşuyor", 50 + bonus(True, False), np.nan, L[-1][1] * 0.99, "Fiyat daha düşük dip yaptı ama RSI daha yüksek dip yaptı; satış baskısı zayıflıyor olabilir.", np.nan))
    if len(H) >= 2 and H[-1][0] >= n - 25 and 8 <= H[-1][0] - H[-2][0] <= 40 and H[-1][1] > H[-2][1] and d.rsi.iloc[H[-1][0]] < d.rsi.iloc[H[-2][0]] - 3:
        out.append(_mk("Negatif uyumsuzluk (RSI)", "Düşüş", "Oluşuyor", 50 + bonus(False, False), np.nan, H[-1][1] * 1.01, "Fiyat daha yüksek tepe yaptı ama RSI daha düşük tepe yaptı; yükseliş gücü azalıyor olabilir.", np.nan))
    return out

def scan_all(symbols=None):
    rows = []
    for s in (symbols or E.SYMBOLS):
        try:
            df = E.prices(s)
            if len(df) < 150: continue
            d = E.indicators(df)
            if d.close.iloc[-1] != d.close.iloc[-1]: continue
            for p in detect(d): p["Sembol"] = s; p["Fiyat"] = round(float(d.close.iloc[-1]), 2); rows.append(p)
        except Exception: continue
    return pd.DataFrame(rows, columns=["Sembol", "Fiyat", "Formasyon", "Yon", "Durum", "Guven", "Hedef", "Iptal", "Seviye", "Aciklama"])

def summary(PT):
    if PT is None or PT.empty: return pd.DataFrame(columns=["Sembol", "PatPuan", "FormasyonSay"])
    w = PT.Durum.map({"Kırılım": 1.0, "Kırılıma yakın": 0.7, "Oluşuyor": 0.35}).fillna(0.3)
    sg = PT.Yon.map({"Yükseliş": 1, "Düşüş": -1, "Nötr": 0})
    net = ((PT.Guven / 100) * w * sg * 30).groupby(PT.Sembol).sum()
    return pd.DataFrame({"Sembol": net.index, "PatPuan": (50 + net.clip(-50, 50)).round(1).values, "FormasyonSay": PT.groupby("Sembol").size().reindex(net.index).values})
