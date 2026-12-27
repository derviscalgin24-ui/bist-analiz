import numpy as np, pandas as pd

FIN = {"Banka", "AracÄ± Kurum", "Sigorta", "Finans"}
DEF = dict(rf=36.0, erp=7.0, gt=18.0, mos=25.0)

def ok(x): return x is not None and not pd.isna(x) and np.isfinite(x)

def cost_of_equity(beta, p):
    b = beta if ok(beta) and 0.3 <= beta <= 2.5 else 1.0
    return p["rf"] / 100 + b * p["erp"] / 100

def dcf(cf0, g0, r, gt, years=5):
    if not ok(cf0) or cf0 <= 0 or r <= gt: return np.nan
    v = 0.0; cf = cf0
    for t in range(1, years + 1):
        g = g0 + (gt - g0) * (t - 1) / (years - 1); cf *= 1 + g; v += cf / (1 + r) ** t
    return v + cf * (1 + gt) / (r - gt) / (1 + r) ** years

def fair_pb(roe, g, r):
    if not ok(roe): return np.nan
    return float(np.clip((min(roe, 0.8) - g) / (r - g), 0.2, 5.0)) if r > g else np.nan

def one(row, p, med_fk, g_override=None):
    price = row["Fiyat"]; r = cost_of_equity(row.get("Beta"), p); gt = p["gt"] / 100
    eps, bv, sh = row.get("EPS"), row.get("BVPS"), row.get("Shares")
    fin = row.get("Sektor") in FIN; m = {}; note = []
    gs = [x for x in [row.get("Buyume"), row.get("KarBuyume")] if ok(x)]
    g0 = float(np.clip(np.mean(gs) if gs else 0.20, 0.05, 0.60)) if g_override is None else g_override
    if not fin:
        fcf = row.get("FCF"); cf0 = fcf / sh if ok(fcf) and ok(sh) and sh > 0 else np.nan
        if not ok(cf0) or cf0 <= 0:
            if ok(eps) and eps > 0: cf0 = eps * 0.5; note.append("Nakit akÄ±ÅŸÄ± negatif/yok: kÃ¢rÄ±n %50'si baz alÄ±ndÄ±")
        m["DCF"] = dcf(cf0, g0, r, gt)
    if ok(bv) and bv > 0: m["PD/DD (ROE)"] = bv * fair_pb(row.get("ROEraw"), gt, r)
    if ok(eps) and eps > 0 and ok(med_fk): m["SektÃ¶r F/K"] = eps * med_fk
    if ok(eps) and eps > 0 and ok(bv) and bv > 0: m["Graham"] = float(np.sqrt(22.5 * eps * bv))
    m = {k: float(np.clip(v, 0.1 * price, 4 * price)) for k, v in m.items() if ok(v)}
    w = ({"PD/DD (ROE)": .5, "SektÃ¶r F/K": .4, "Graham": .1} if fin else {"DCF": .35, "PD/DD (ROE)": .2, "SektÃ¶r F/K": .3, "Graham": .15})
    tw = sum(w[k] for k in m if k in w)
    fv = sum(m[k] * w[k] for k in m if k in w) / tw if tw else np.nan
    vals = list(m.values()); disp = (np.std(vals) / np.mean(vals)) if len(vals) > 1 else np.nan
    conf = "Veri yok" if not m else "DÃ¼ÅŸÃ¼k" if len(m) == 1 else "YÃ¼ksek" if len(m) >= 3 and disp < 0.5 else "Orta"
    mos = float(np.clip(1 - price / fv, -1, 1)) if ok(fv) else np.nan
    et = "Veri yok" if not ok(fv) else "Ucuz" if mos * 100 >= p["mos"] else "Makul" if mos >= -0.15 else "PahalÄ±"
    return dict(MakulDeger=round(fv, 2) if ok(fv) else np.nan, Hedef12A=round(fv * (1 + r), 2) if ok(fv) else np.nan,
        GuvenlikMarji=round(mos * 100, 1) if ok(mos) else np.nan, DegerEtiket=et, DegerGuven=conf, KE=round(r * 100, 1), YontemSay=len(m),
        Yontemler=m, Notlar="; ".join(note), BuyumeVars=g0)

def compute_all(S, p=DEF):
    fk = S[(S.FK > 0) & (S.FK < 80)]; allmed = fk.FK.median() if len(fk) else np.nan
    sm = fk.groupby("Sektor").FK.agg(["median", "count"]); out = []
    for _, r in S.iterrows():
        mf = sm.loc[r.Sektor, "median"] if r.Sektor in sm.index and sm.loc[r.Sektor, "count"] >= 4 else allmed
        out.append(one(r, p, mf))
    V = pd.DataFrame(out); V["Sembol"] = S.Sembol.values; return V

def sensitivity(row, p, med_fk=np.nan):
    rs = [p["rf"] / 100 + x for x in (0.0, 0.03, 0.06, 0.09)]; gs = [(p["gt"] + d) / 100 for d in (-4, -2, 0, 2)]
    price = row["Fiyat"]; rows = []
    for g in gs:
        line = []
        for r in rs:
            q = dict(p); q["gt"] = g * 100; q2 = dict(q); beta = 1.0
            rr = r; row2 = dict(row); row2["Beta"] = 1.0
            q2["rf"] = (rr * 100) - q2["erp"] * 1.0
            line.append(one(row2, q2, med_fk)["MakulDeger"])
        rows.append(line)
    return pd.DataFrame(rows, index=[f"g=%{g*100:.0f}" for g in gs], columns=[f"r=%{r*100:.0f}" for r in rs])

def decide(S, PS):
    S = S.copy(); S = S.merge(PS, on="Sembol", how="left"); S["PatPuan"] = S["PatPuan"].fillna(50)
    kq = S.Kalite.map({"YÃ¼ksek kalite": 100, "Orta kalite": 60, "ZayÄ±f kalite": 20}); nk = S.Nakit.map({"YeÅŸil": 100, "SarÄ±": 50, "KÄ±rmÄ±zÄ±": 0})
    dv = (50 + S.GuvenlikMarji.clip(-40, 40) * 1.25)
    parts = pd.DataFrame({"t": S.Skor, "q": kq, "n": nk, "d": dv, "p": S.PatPuan})
    w = pd.Series({"t": .35, "q": .20, "n": .15, "d": .20, "p": .10}); have = parts.notna()
    score = (parts.fillna(0) * w).sum(axis=1) / (have * w).sum(axis=1)
    S["VeriGuveni"] = ((have * w).sum(axis=1) * 100).round(0)
    cap = pd.Series(100.0, index=S.index); cap[S.Nakit == "KÄ±rmÄ±zÄ±"] = 55; cap[(S.Kalite == "ZayÄ±f kalite")] = np.minimum(cap[(S.Kalite == "ZayÄ±f kalite")], 60); cap[S.Sinyal.isin(["Riskli"])] = np.minimum(cap[S.Sinyal.isin(["Riskli"])], 50)
    S["KararPuan"] = np.minimum(score, cap).round(1)
    S["Karar"] = pd.cut(S.KararPuan, [-1, 45, 58, 70, 101], labels=["ZayÄ±f / kaÃ§Ä±n", "NÃ¶tr", "Ä°zlemeye deÄŸer", "GÃ¼Ã§lÃ¼ aday"]).astype(str)
    return S

def decision_text(r):
    t = []
    t.append(f"Teknik skor {r.Skor}/100 ({r.Sinyal}).")
    t.append(f"Kalite: {r.Kalite}; nakit riski: {r.Nakit}.")
    if ok(r.GuvenlikMarji): t.append(f"Makul deÄŸer {r.MakulDeger} TL, gÃ¼venlik marjÄ± %{r.GuvenlikMarji} ({r.DegerEtiket}, gÃ¼ven: {r.DegerGuven}).")
    else: t.append("DeÄŸerleme iÃ§in yeterli veri yok.")
    t.append(f"Formasyon puanÄ± {r.PatPuan:.0f}/100 (50 nÃ¶tr). Veri gÃ¼veni %{r.VeriGuveni:.0f}.")
    if r.Nakit == "KÄ±rmÄ±zÄ±": t.append("Nakit riski kÄ±rmÄ±zÄ± olduÄŸu iÃ§in karar puanÄ± en Ã§ok 55 ile sÄ±nÄ±rlandÄ±.")
    return " ".join(t)
