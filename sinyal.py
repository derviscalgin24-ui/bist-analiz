import numpy as np, pandas as pd

NEWC = ["ROIC", "ROA", "NetBorcFAVOK", "FaizKarsilama", "CariOran", "PEG", "FDFAVOK", "FDSatis", "PDSatis", "TemettuVerim", "PiyasaDeg", "BrutMarj", "FaalMarj", "NetMarj", "BorcOzkaynak", "HizliOran"]

def lin(x, lo, hi):
    x = pd.to_numeric(x, errors="coerce")
    return ((x - lo) / (hi - lo)).clip(0, 1) * 100

def wavg(parts):
    df = pd.DataFrame(parts); w = pd.Series({k: v[1] for k, v in parts.items()}) if False else None
    return df

def blend(items):
    num = 0; den = 0
    for s, w in items:
        s = pd.to_numeric(s, errors="coerce"); m = s.notna()
        num = num + s.fillna(0) * w * m; den = den + w * m
    return (num / den.replace(0, np.nan))

def motor(S):
    S = S.copy()
    for c in NEWC + ["FK", "PDDD", "ROEraw", "Buyume", "KarBuyume", "Piotroski", "GuvenlikMarji", "ATRyuzde", "RSI", "VeriGuveni", "IslemHacmi", "Skor"]:
        if c not in S: S[c] = np.nan
        S[c] = pd.to_numeric(S[c], errors="coerce")
    fk = S.FK.where(S.FK > 0); pdd = S.PDDD.where(S.PDDD > 0); peg = S.PEG.where(S.PEG > 0); fdf = S.FDFAVOK.where(S.FDFAVOK > 0)
    S["DegerPuan"] = blend([(100 - lin(fk, 6, 30), 1.0), (100 - lin(pdd, 1, 6), 1.0), (100 - lin(peg, 1, 3), 0.8), (100 - lin(fdf, 4, 15), 1.0), (lin(S.GuvenlikMarji, -30, 40), 1.5)])
    nk = S.Nakit.map({"Yeşil": 100, "Sarı": 50, "Kırmızı": 0})
    S["KalitePuan"] = blend([(lin(S.ROEraw * 100, 0, 30), 1.0), (lin(S.ROIC * 100, 0, 25), 1.0), (lin(S.ROA * 100, 0, 12), 0.7), (lin(S.Piotroski, 3, 8), 1.0), (lin(S.NetMarj * 100, 0, 20), 0.6)])
    S["BuyumePuan"] = blend([(lin(S.Buyume * 100, 10, 80), 1.0), (lin(S.KarBuyume * 100, 0, 100), 0.8)])
    S["RiskPuan"] = blend([(nk, 1.5), (100 - lin(S.NetBorcFAVOK, 1, 5), 1.0), (lin(S.FaizKarsilama, 1, 5), 0.8), (lin(S.CariOran, 0.8, 1.5), 0.6), (100 - lin(S.ATRyuzde, 2, 6), 1.0)])
    rs = S.RSI; ceza = pd.Series(0.0, index=S.index); ceza[rs > 75] = 8; ceza[rs > 85] = 15
    S["TeknikPuan"] = (S.Skor - ceza).clip(0, 100)
    S["SinyalPuan"] = blend([(S.TeknikPuan, 0.30), (S.DegerPuan, 0.25), (S.KalitePuan, 0.20), (S.BuyumePuan, 0.10), (S.RiskPuan, 0.15)]).round(1)
    S["DegerlemeEtiket"] = np.select([S.DegerPuan.isna(), S.DegerPuan >= 65, S.DegerPuan <= 35], ["Veri yok", "Ucuz", "Pahalı"], "Makul")
    sp, tp, vg = S.SinyalPuan, S.TeknikPuan, S.VeriGuveni.fillna(0); kirmizi = S.Nakit.eq("Kırmızı")
    cond = [sp.isna(),
            (sp >= 75) & (tp >= 60) & (vg >= 40) & ~kirmizi & (S.DegerlemeEtiket != "Pahalı"),
            (sp >= 62) & (tp >= 50) & (vg >= 35) & ~kirmizi,
            (sp < 38) | (kirmizi & (tp < 45)),
            (sp < 48) & (tp < 45)]
    S["MotorSinyal"] = np.select(cond, ["Veri yok", "GÜÇLÜ AL", "AL", "SAT", "AZALT"], "TUT")
    def why(r):
        pos, neg = [], []
        for n, c in [("Teknik", "TeknikPuan"), ("Değerleme", "DegerPuan"), ("Kalite", "KalitePuan"), ("Büyüme", "BuyumePuan"), ("Risk", "RiskPuan")]:
            v = r[c]
            if pd.notna(v): (pos if v >= 65 else neg if v <= 35 else []).append(f"{n} {v:.0f}")
        if r.Nakit == "Kırmızı": neg.append("nakit riski kırmızı")
        if pd.notna(r.RSI) and r.RSI > 75: neg.append(f"RSI {r.RSI:.0f} aşırı alım")
        return ("+ " + ", ".join(pos) if pos else "") + (" | − " + ", ".join(neg) if neg else "")
    S["Gerekce"] = S.apply(why, axis=1)
    return S
