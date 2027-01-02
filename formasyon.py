import numpy as np, pandas as pd

ONCELIK = {"Ters OBO": 1, "OBO": 2, "Çift dip": 3, "Çift tepe": 4, "Düşen takoz": 5, "Yükselen takoz": 6,
           "Üçlü dip": 7, "Üçlü tepe": 8, "Yuvarlak dip": 9, "Yuvarlak tepe": 10}
ADLAR = {1: "Ters OBO", 2: "OBO", 3: "Çift dip", 4: "Çift tepe", 5: "Düşen takoz", 6: "Yükselen takoz",
         7: "Üçlü dip", 8: "Üçlü tepe", 9: "Yuvarlak dip", 10: "Yuvarlak tepe"}


def _piv(d, w=4):
    hi, lo = d.high.values, d.low.values
    H, L = [], []
    for i in range(w, len(d) - w):
        if hi[i] == hi[i - w:i + w + 1].max():
            H.append((i, float(hi[i])))
        if lo[i] == lo[i - w:i + w + 1].min():
            L.append((i, float(lo[i])))
    return H, L


def _durum(c, neck, iptal, yon, tol=0.03):
    if yon == "Yükseliş":
        if not np.isnan(iptal) and c < iptal:
            return "Bozuldu"
        if c > neck * 1.005:
            return "Kırılım (teyitli)"
        if c >= neck * (1 - tol):
            return "Kırılıma yakın"
        return "Oluşuyor"
    if not np.isnan(iptal) and c > iptal:
        return "Bozuldu"
    if c < neck * 0.995:
        return "Kırılım (teyitli)"
    if c <= neck * (1 + tol):
        return "Kırılıma yakın"
    return "Oluşuyor"


def _p(ad, yon, durum, guven, neck, hedef, iptal, acik, noktalar=None, tf="Günlük"):
    return dict(Formasyon=ad, Yon=yon, Durum=durum, Guven=int(max(5, min(guven, 95))), Seviye=float(neck) if np.isfinite(neck) else np.nan,
                Hedef=float(hedef) if hedef is not None and np.isfinite(hedef) else np.nan,
                Iptal=float(iptal) if iptal is not None and np.isfinite(iptal) else np.nan,
                Aciklama=acik, Noktalar=noktalar or [], Oncelik=ONCELIK.get(ad.replace(" (W)", "").replace(" (M)", ""), 99), Zaman=tf)


def _bonus(c, d, vr, bull, brk):
    b = 0
    if brk and vr > 1.2:
        b += 8
    if brk:
        b += 4
    up = c > float(d.ema50.iloc[-1])
    if (bull and up) or ((not bull) and not up):
        b += 8
    return b


def detect(d, tf="Günlük"):
    if d is None or len(d) < 80:
        return []
    dd = d.tail(160).copy(); n = len(dd); c = float(dd.close.iloc[-1])
    vr = float(dd.volume.iloc[-1] / dd.volma.iloc[-1]) if "volma" in dd.columns and dd.volma.iloc[-1] else 1.0
    idx = dd.index
    H, L = _piv(dd)
    out = []

    def dt(i):
        return idx[i]

    for kind, P in (("tepe", H), ("dip", L)):
        P = [p for p in P if p[0] >= n - 110]
        if len(P) < 2:
            continue

        # Çift dip / tepe
        a, b = P[-2], P[-1]
        if 10 <= b[0] - a[0] <= 90 and abs(a[1] - b[1]) / min(a[1], b[1]) <= 0.045 and b[0] >= n - 55:
            seg = dd.iloc[a[0]:b[0] + 1]
            if kind == "dip":
                neck = float(seg.high.max()); dep = neck / min(a[1], b[1]) - 1
                if dep >= 0.05:
                    dur = _durum(c, neck, min(a[1], b[1]) * 0.985, "Yükseliş")
                    out.append(_p("Çift dip", "Yükseliş", dur, 52 + min(dep * 90, 14) + _bonus(c, dd, vr, True, dur.startswith("Kırılım")),
                                  neck, neck + (neck - min(a[1], b[1])), min(a[1], b[1]) * 0.985,
                                  f"İki dip {a[1]:.2f} ve {b[1]:.2f}; boyun {neck:.2f}. Boyun üstü kapanış teyit, altı bozulma.",
                                  [(dt(a[0]), a[1]), (dt(b[0]), b[1]), (dt(b[0]), neck)], tf))
            else:
                neck = float(seg.low.min()); dep = max(a[1], b[1]) / neck - 1
                if dep >= 0.05:
                    dur = _durum(c, neck, max(a[1], b[1]) * 1.015, "Düşüş")
                    out.append(_p("Çift tepe", "Düşüş", dur, 52 + min(dep * 90, 14) + _bonus(c, dd, vr, False, dur.startswith("Kırılım")),
                                  neck, neck - (max(a[1], b[1]) - neck), max(a[1], b[1]) * 1.015,
                                  f"İki tepe {a[1]:.2f} ve {b[1]:.2f}; boyun {neck:.2f}. Boyun altı kapanış teyit, üstü bozulma.",
                                  [(dt(a[0]), a[1]), (dt(b[0]), b[1]), (dt(b[0]), neck)], tf))

        # Üçlü dip / tepe
        if len(P) >= 3:
            x, y, z = P[-3], P[-2], P[-1]
            if 8 <= y[0] - x[0] <= 60 and 8 <= z[0] - y[0] <= 60 and z[0] >= n - 45:
                mx, mn = max(x[1], y[1], z[1]), min(x[1], y[1], z[1])
                if (mx - mn) / mn <= 0.05:
                    seg = dd.iloc[x[0]:z[0] + 1]
                    if kind == "dip":
                        neck = float(seg.high.max()); dur = _durum(c, neck, mn * 0.985, "Yükseliş")
                        out.append(_p("Üçlü dip", "Yükseliş", dur, 54 + _bonus(c, dd, vr, True, dur.startswith("Kırılım")), neck, neck + (neck - mn), mn * 0.985,
                                      f"Üç dip {mn:.2f}-{mx:.2f} bandında; boyun {neck:.2f}.", [(dt(x[0]), x[1]), (dt(y[0]), y[1]), (dt(z[0]), z[1]), (dt(z[0]), neck)], tf))
                    else:
                        neck = float(seg.low.min()); dur = _durum(c, neck, mx * 1.015, "Düşüş")
                        out.append(_p("Üçlü tepe", "Düşüş", dur, 54 + _bonus(c, dd, vr, False, dur.startswith("Kırılım")), neck, neck - (mx - neck), mx * 1.015,
                                      f"Üç tepe {mn:.2f}-{mx:.2f} bandında; boyun {neck:.2f}.", [(dt(x[0]), x[1]), (dt(y[0]), y[1]), (dt(z[0]), z[1]), (dt(z[0]), neck)], tf))

    # OBO / Ters OBO
    for kind, P in (("obo", H), ("tobo", L)):
        P = [p for p in P if p[0] >= n - 130]
        if len(P) < 3:
            continue
        (i1, a), (i2, b), (i3, e) = P[-3], P[-2], P[-1]
        if not (8 <= i2 - i1 <= 60 and 8 <= i3 - i2 <= 60 and i3 >= n - 50):
            continue
        if kind == "obo" and b > a * 1.03 and b > e * 1.03 and abs(a - e) / ((a + e) / 2) < 0.08:
            seg1, seg2 = dd.iloc[i1:i2 + 1], dd.iloc[i2:i3 + 1]
            neck = (float(seg1.low.min()) + float(seg2.low.min())) / 2
            dur = _durum(c, neck, b * 1.01, "Düşüş")
            out.append(_p("OBO", "Düşüş", dur, 58 + _bonus(c, dd, vr, False, dur.startswith("Kırılım")), neck, neck - (b - neck), b * 1.01,
                          f"Sol omuz {a:.2f}, baş {b:.2f}, sağ omuz {e:.2f}; boyun {neck:.2f}. Boyun altı kapanış teyit.",
                          [(dt(i1), a), (dt(i2), b), (dt(i3), e), (dt(i3), neck)], tf))
        if kind == "tobo" and b < a * 0.97 and b < e * 0.97 and abs(a - e) / ((a + e) / 2) < 0.08:
            seg1, seg2 = dd.iloc[i1:i2 + 1], dd.iloc[i2:i3 + 1]
            neck = (float(seg1.high.max()) + float(seg2.high.max())) / 2
            dur = _durum(c, neck, b * 0.99, "Yükseliş")
            out.append(_p("Ters OBO", "Yükseliş", dur, 58 + _bonus(c, dd, vr, True, dur.startswith("Kırılım")), neck, neck + (neck - b), b * 0.99,
                          f"Sol omuz {a:.2f}, baş {b:.2f}, sağ omuz {e:.2f}; boyun {neck:.2f}. Boyun üstü kapanış teyit.",
                          [(dt(i1), a), (dt(i2), b), (dt(i3), e), (dt(i3), neck)], tf))

    # Takozlar
    Hr = [p for p in H if p[0] >= n - 80]; Lr = [p for p in L if p[0] >= n - 80]
    if len(Hr) >= 2 and len(Lr) >= 2:
        sh = np.polyfit([p[0] for p in Hr], [p[1] for p in Hr], 1)[0] / c
        sl = np.polyfit([p[0] for p in Lr], [p[1] for p in Lr], 1)[0] / c
        hi_now = float(np.polyval(np.polyfit([p[0] for p in Hr], [p[1] for p in Hr], 1), n - 1))
        lo_now = float(np.polyval(np.polyfit([p[0] for p in Lr], [p[1] for p in Lr], 1), n - 1))
        hgt = max(p[1] for p in Hr) - min(p[1] for p in Lr)
        T = 0.0006
        if sh < -T and sl < -T and sl > sh:
            dur = _durum(c, hi_now, min(lo_now, min(p[1] for p in Lr)) * 0.985, "Yükseliş")
            out.append(_p("Düşen takoz", "Yükseliş", dur, 56 + _bonus(c, dd, vr, True, dur.startswith("Kırılım")), hi_now, hi_now + hgt, min(p[1] for p in Lr) * 0.985,
                          f"Tepeler ve dipler birlikte düşüyor, aralık daralıyor; üst çizgi {hi_now:.2f}, alt {lo_now:.2f}. Yukarı kırılım yükseliş, aşağı kırılım bozulma.",
                          [(dt(p[0]), p[1]) for p in Hr[-3:]] + [(dt(p[0]), p[1]) for p in Lr[-3:]], tf))
        elif sh > T and sl > T and sh < sl:
            dur = _durum(c, lo_now, max(hi_now, max(p[1] for p in Hr)) * 1.015, "Düşüş")
            out.append(_p("Yükselen takoz", "Düşüş", dur, 56 + _bonus(c, dd, vr, False, dur.startswith("Kırılım")), lo_now, lo_now - hgt, max(p[1] for p in Hr) * 1.015,
                          f"Tepeler ve dipler birlikte yükseliyor, aralık daralıyor; üst çizgi {hi_now:.2f}, alt {lo_now:.2f}. Aşağı kırılım düşüş, yukarı kırılım bozulma.",
                          [(dt(p[0]), p[1]) for p in Hr[-3:]] + [(dt(p[0]), p[1]) for p in Lr[-3:]], tf))

    # Yuvarlak dip / tepe
    w = dd.tail(min(120, n))
    if len(w) >= 60:
        seg = w.close.values; m = len(seg) // 2
        left, mid, right = seg[:m // 2].mean(), seg[m - 5:m + 5].min() if seg[m] < seg[0] else seg[m - 5:m + 5].max(), seg[-m // 2:].mean()
        if mid < left * 0.94 and mid < right * 0.94 and abs(left - right) / left < 0.12:
            neck = float(max(left, right) * 1.01); dur = _durum(c, neck, mid * 0.98, "Yükseliş")
            out.append(_p("Yuvarlak dip", "Yükseliş", dur, 50 + _bonus(c, dd, vr, True, dur.startswith("Kırılım")), neck, neck + (neck - mid), mid * 0.98,
                          f"Fiyat uzun sürede yay biçiminde dip yapıp toparlanıyor; boyun {neck:.2f}.", [], tf))
        if mid > left * 1.06 and mid > right * 1.06 and abs(left - right) / left < 0.12:
            neck = float(min(left, right) * 0.99); dur = _durum(c, neck, mid * 1.02, "Düşüş")
            out.append(_p("Yuvarlak tepe", "Düşüş", dur, 50 + _bonus(c, dd, vr, False, dur.startswith("Kırılım")), neck, neck - (mid - neck), mid * 1.02,
                          f"Fiyat yay biçiminde tepe yapıp zayıflıyor; boyun {neck:.2f}.", [], tf))
    out.sort(key=lambda x: (x["Durum"] != "Kırılım (teyitli)", x["Oncelik"], -x["Guven"]))
    return out[:6]


def teyitler(d):
    if d is None or len(d) < 60:
        return []
    dd = d.tail(160); c = float(dd.close.iloc[-1]); out = []

    def ek(ad, yon, acik):
        out.append((ad, "🟢 Yükseliş" if yon > 0 else "🔴 Düşüş" if yon < 0 else "⚪ Nötr", acik))

    e50, e200 = float(dd.ema50.iloc[-1]), float(dd.ema200.iloc[-1])
    if c > e50 > e200:
        ek("EMA dizilimi", 1, "Fiyat EMA50 üstünde, EMA50 EMA200 üstünde; trend yukarı.")
    elif c < e50 < e200:
        ek("EMA dizilimi", -1, "Fiyat EMA50 altında, EMA50 EMA200 altında; trend aşağı.")
    else:
        ek("EMA dizilimi", 0, "EMA'lar karışık; trend yönü belirsiz.")
    mac = dd.macd
    sig = dd.msig if "msig" in dd.columns else dd.macd_sig
    if len(mac) > 3 and mac.iloc[-1] > sig.iloc[-1] and mac.iloc[-2] <= sig.iloc[-2]:
        ek("MACD kesişimi", 1, "MACD sinyal çizgisini yukarı kesti.")
    elif len(mac) > 3 and mac.iloc[-1] < sig.iloc[-1] and mac.iloc[-2] >= sig.iloc[-2]:
        ek("MACD kesişimi", -1, "MACD sinyal çizgisini aşağı kesti.")
    vr = float(dd.volume.iloc[-1] / dd.volma.iloc[-1]) if "volma" in dd.columns and dd.volma.iloc[-1] else 1.0
    ek("Hacim", 1 if vr >= 1.5 else 0, f"Hacim ortalamanın {vr:.2f} katı." + (" Hacim patlaması var." if vr >= 1.5 else ""))
    hh = float(dd.high.iloc[-61:-1].max()); ll = float(dd.low.iloc[-61:-1].min())
    if c > hh:
        ek("Destek/direnç", 1, f"60 günlük direnç {hh:.2f} kırıldı.")
    elif c < ll:
        ek("Destek/direnç", -1, f"60 günlük destek {ll:.2f} kırıldı.")
    else:
        ek("Destek/direnç", 0, f"Fiyat {ll:.2f} - {hh:.2f} aralığında.")
    r = dd.rsi
    if len(r) > 20:
        if r.iloc[-1] > 70:
            ek("RSI", -1, f"RSI {r.iloc[-1]:.0f}; aşırı alım, düzeltme riski.")
        elif r.iloc[-1] < 30:
            ek("RSI", 1, f"RSI {r.iloc[-1]:.0f}; aşırı satım, tepki gelebilir.")
        else:
            ek("RSI", 0, f"RSI {r.iloc[-1]:.0f}; normal aralıkta.")
    return out


def etiket(p, c):
    if p["Durum"] == "Bozuldu":
        return "🔴 Bozuldu"
    if p["Durum"] == "Kırılım (teyitli)":
        return "🟢 Teyitli kırılım" if p["Yon"] == "Yükseliş" else "🔴 Teyitli kırılım"
    return "🟡 Kırılıma yakın" if p["Durum"] == "Kırılıma yakın" else "⚪ Oluşuyor"
