import json, time
import numpy as np, pandas as pd, yfinance as yf
import engine as E
import borsa as B

NA_SEKTOR = {"Banka", "Aracı Kurum", "Sigorta", "Finans"}

def _init():
    con = E.db(); con.execute("CREATE TABLE IF NOT EXISTS quality(symbol TEXT PRIMARY KEY, j TEXT, updated REAL)"); con.commit(); return con

def needs_update(days=7):
    con = _init(); r = con.execute("SELECT MIN(updated), COUNT(*) FROM quality").fetchone()
    old = con.execute("SELECT COUNT(*) FROM quality WHERE j NOT LIKE '%\"v\": 6%'").fetchone()[0]; con.close()
    return (not r[1]) or old > 0 or (time.time() - (r[0] or 0) > days * 86400)

def _g(df, names, i=0):
    if df is None or getattr(df, "empty", True) or i >= df.shape[1]: return np.nan
    for n in names:
        if n in df.index:
            v = df.loc[n].iloc[i]
            if pd.notna(v): return float(v)
    return np.nan

def _div(a, b): return a / b if (pd.notna(a) and pd.notna(b) and b != 0) else np.nan
def _nz(x, d=1.0): return d if pd.isna(x) or np.isinf(x) else x

def altman(bs, fin):
    ta = _g(bs, ["Total Assets"]); wc = _g(bs, ["Working Capital"])
    if pd.isna(wc): wc = _g(bs, ["Current Assets"]) - _g(bs, ["Current Liabilities"])
    re_ = _g(bs, ["Retained Earnings"]); ebit = _g(fin, ["EBIT", "Operating Income"])
    tl = _g(bs, ["Total Liabilities Net Minority Interest", "Total Liab"]); eq = _g(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"])
    x = [_div(wc, ta), _div(re_, ta), _div(ebit, ta), _div(eq, tl)]
    if any(pd.isna(v) for v in x): return np.nan, "Veri yok"
    z = 6.56 * x[0] + 3.26 * x[1] + 6.72 * x[2] + 1.05 * x[3]
    return round(z, 2), ("Güvenli" if z > 2.6 else "Gri bölge" if z > 1.1 else "Sıkıntı")

def piotroski(bs, fin, cf):
    if bs is None or bs.shape[1] < 2 or fin is None or fin.shape[1] < 2: return np.nan
    f = 0; n = 0
    def chk(c):
        nonlocal f, n
        if c is not None and not pd.isna(c): n += 1; f += int(bool(c))
    ni0, ni1 = _g(fin, ["Net Income"], 0), _g(fin, ["Net Income"], 1); ta0, ta1 = _g(bs, ["Total Assets"], 0), _g(bs, ["Total Assets"], 1)
    roa0, roa1 = _div(ni0, ta0), _div(ni1, ta1); cfo = _g(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], 0)
    chk(roa0 > 0 if pd.notna(roa0) else np.nan); chk(cfo > 0 if pd.notna(cfo) else np.nan)
    chk(roa0 > roa1 if pd.notna(roa0) and pd.notna(roa1) else np.nan); chk(cfo > ni0 if pd.notna(cfo) and pd.notna(ni0) else np.nan)
    l0, l1 = _div(_g(bs, ["Long Term Debt"], 0), ta0), _div(_g(bs, ["Long Term Debt"], 1), ta1)
    chk(l0 <= l1 if pd.notna(l0) and pd.notna(l1) else np.nan)
    c0 = _div(_g(bs, ["Current Assets"], 0), _g(bs, ["Current Liabilities"], 0)); c1 = _div(_g(bs, ["Current Assets"], 1), _g(bs, ["Current Liabilities"], 1))
    chk(c0 > c1 if pd.notna(c0) and pd.notna(c1) else np.nan)
    s0, s1 = _g(bs, ["Ordinary Shares Number", "Share Issued"], 0), _g(bs, ["Ordinary Shares Number", "Share Issued"], 1)
    chk(s0 <= s1 * 1.005 if pd.notna(s0) and pd.notna(s1) else np.nan)
    r0, r1 = _g(fin, ["Total Revenue"], 0), _g(fin, ["Total Revenue"], 1)
    gm0, gm1 = _div(_g(fin, ["Gross Profit"], 0), r0), _div(_g(fin, ["Gross Profit"], 1), r1)
    chk(gm0 > gm1 if pd.notna(gm0) and pd.notna(gm1) else np.nan)
    at0, at1 = _div(r0, ta0), _div(r1, ta1); chk(at0 > at1 if pd.notna(at0) and pd.notna(at1) else np.nan)
    return int(round(f * 9 / n)) if n >= 6 else np.nan

def beneish(bs, fin, cf):
    if bs is None or bs.shape[1] < 2 or fin is None or fin.shape[1] < 2: return np.nan, "Veri yok"
    R = lambda i: _g(fin, ["Total Revenue"], i); G = lambda i: _g(fin, ["Gross Profit"], i); TA = lambda i: _g(bs, ["Total Assets"], i)
    rec = lambda i: _g(bs, ["Accounts Receivable", "Receivables", "Gross Accounts Receivable"], i)
    ppe = lambda i: _g(bs, ["Net PPE", "Property Plant Equipment"], i); ca = lambda i: _g(bs, ["Current Assets"], i)
    dep = lambda i: _g(cf, ["Depreciation And Amortization", "Depreciation Amortization Depletion"], i)
    sga = lambda i: _g(fin, ["Selling General And Administration"], i); tl = lambda i: _g(bs, ["Total Liabilities Net Minority Interest"], i)
    dsri = _div(_div(rec(0), R(0)), _div(rec(1), R(1))); gmi = _div(_div(G(1), R(1)), _div(G(0), R(0)))
    aq = lambda i: 1 - _div(ca(i) + ppe(i), TA(i)); aqi = _div(aq(0), aq(1)); sgi = _div(R(0), R(1))
    d = lambda i: _div(dep(i), dep(i) + ppe(i)); depi = _div(d(1), d(0)); sgai = _div(_div(sga(0), R(0)), _div(sga(1), R(1)))
    tata = _div(_g(fin, ["Net Income"], 0) - _g(cf, ["Operating Cash Flow"], 0), TA(0)); lvgi = _div(_div(tl(0), TA(0)), _div(tl(1), TA(1)))
    known = sum(pd.notna(v) for v in [dsri, gmi, aqi, sgi, depi, sgai, tata, lvgi])
    if known < 4: return np.nan, "Veri yok"
    m = (-4.84 + 0.92 * _nz(dsri) + 0.528 * _nz(gmi) + 0.404 * _nz(aqi) + 0.892 * _nz(sgi) + 0.115 * _nz(depi)
         - 0.172 * _nz(sgai) + 4.679 * _nz(tata, 0.0) - 0.327 * _nz(lvgi))
    return round(m, 2), ("Manipülasyon riski" if m > -1.78 else "Temiz")

def cash_risk(bs, fin, cf):
    cfo = _g(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], 0); ni = _g(fin, ["Net Income"], 0)
    fcf = _g(cf, ["Free Cash Flow"], 0)
    if pd.isna(fcf):
        cx = _g(cf, ["Capital Expenditure"], 0); fcf = cfo + cx if pd.notna(cfo) and pd.notna(cx) else np.nan
    d0, d1 = _g(bs, ["Total Debt"], 0), _g(bs, ["Total Debt"], 1)
    dg = _div(d0, d1) - 1 if pd.notna(_div(d0, d1)) else np.nan
    if pd.isna(cfo): return "Veri yok", "İşletme nakit akışı verisi alınamadı.", cfo, fcf, dg
    up = pd.notna(dg) and dg > 0.10; why = []
    if cfo < 0: why.append(f"İşletme nakit akışı negatif ({cfo/1e6:,.0f} milyon)")
    if pd.notna(fcf) and fcf < 0: why.append(f"Serbest nakit akışı negatif ({fcf/1e6:,.0f} milyon)")
    if up: why.append(f"Toplam borç yıllık %{dg*100:.0f} artmış")
    if pd.notna(ni) and ni > 0 and cfo < 0.5 * ni: why.append("Kâr var ama nakda dönüşmüyor (nakit/kâr < %50)")
    if cfo < 0 and up: lvl = "Kırmızı"
    elif cfo < 0 or (pd.notna(fcf) and fcf < 0 and up) or (pd.notna(ni) and ni > 0 and cfo < 0.5 * ni): lvl = "Sarı"
    else: lvl = "Yeşil"
    if lvl == "Yeşil": why = ["İşletme nakit akışı pozitif ve borç artışı sınırlı."]
    return lvl, "; ".join(why) + ".", cfo, fcf, dg

def label(sector, az, pf, bm):
    if sector in NA_SEKTOR: return "Uygulanamaz (finansal)"
    if az == "Veri yok" and pd.isna(pf) and bm == "Veri yok": return "Veri yok"
    pts = (2 if az == "Güvenli" else 1 if az == "Gri bölge" else 0 if az == "Sıkıntı" else 1) \
        + (2 if pd.notna(pf) and pf >= 7 else 1 if pd.notna(pf) and pf >= 4 else 0 if pd.notna(pf) else 1) \
        + (2 if bm == "Temiz" else 0 if bm == "Manipülasyon riski" else 1)
    return "Yüksek kalite" if pts >= 5 else "Orta kalite" if pts >= 3 else "Zayıf kalite"

def compute(sector, bs, fin, cf, info, fx=None):
    az, abz = altman(bs, fin); pf = piotroski(bs, fin, cf); bm, bb = beneish(bs, fin, cf); nr, nw, cfo, fcf, dg = cash_risk(bs, fin, cf)
    if sector in NA_SEKTOR:
        az, abz, bm, bb = np.nan, "Uygulanamaz", np.nan, "Uygulanamaz"; nr, nw = "Uygulanamaz", "Finansal şirketlerde nakit akışı analizi anlamlı değil."
    def gr(keys):
        a0, a1 = np.nan, np.nan
        for n_ in keys:
            if fin is not None and n_ in fin.index:
                vv = pd.to_numeric(fin.loc[n_], errors="coerce").dropna().values
                if len(vv) >= 2: a0, a1 = float(vv[0]), float(vv[1]); break
        return (a0 / a1 - 1) if pd.notna(a0) and pd.notna(a1) and a1 > 0 else np.nan
    bgr = gr(["Total Revenue"]); bgr = info.get("revenueGrowth") if pd.isna(bgr) else bgr
    kgr = gr(["Net Income"]); kgr = info.get("earningsGrowth") if pd.isna(kgr) else kgr
    ebit = _g(fin, ["EBIT", "Operating Income"]); pre = _g(fin, ["Pretax Income"]); tax = _g(fin, ["Tax Provision"])
    tr = float(np.clip(tax / pre, 0, 0.3)) if pd.notna(tax) and pd.notna(pre) and pre > 0 else 0.2
    eq = _g(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"]); debt = _g(bs, ["Total Debt"]); cash = _g(bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"])
    ic = eq + (0 if pd.isna(debt) else debt) - (0 if pd.isna(cash) else cash) if pd.notna(eq) else np.nan
    roic = ebit * (1 - tr) / ic if pd.notna(ebit) and pd.notna(ic) and ic > 0 else np.nan
    ebitda = _g(fin, ["EBITDA", "Normalized EBITDA"]); ndebt = (0 if pd.isna(debt) else debt) - (0 if pd.isna(cash) else cash) if pd.notna(debt) else np.nan
    ndeb = _div(ndebt, ebitda) if pd.notna(ebitda) and ebitda > 0 else np.nan
    intx = _g(fin, ["Interest Expense"]); faizk = _div(ebit, abs(intx)) if pd.notna(intx) and intx != 0 else np.nan
    roa = _div(_g(fin, ["Net Income"]), _g(bs, ["Total Assets"])); cur = _div(_g(bs, ["Current Assets"]), _g(bs, ["Current Liabilities"]))
    peg = info.get("trailingPegRatio") if info.get("trailingPegRatio") is not None else info.get("pegRatio")
    extra = dict(ROIC=roic, ROA=roa, NetBorcFAVOK=ndeb, FaizKarsilama=faizk, CariOran=cur, PEG=peg, FDFAVOK=info.get("enterpriseToEbitda"), FDSatis=info.get("enterpriseToRevenue"),
        PDSatis=info.get("priceToSalesTrailing12Months"), TemettuVerim=info.get("dividendYield"), PiyasaDeg=info.get("marketCap"), BrutMarj=info.get("grossMargins"),
        FaalMarj=info.get("operatingMargins"), NetMarj=info.get("profitMargins"), BorcOzkaynak=info.get("debtToEquity"), HizliOran=info.get("quickRatio"))
    ccy = str(info.get("financialCurrency") or "TRY").upper(); mult = 1.0
    if ccy != "TRY":
        mult = (fx or {}).get(ccy, np.nan)
        for kx in ["FDFAVOK", "FDSatis", "PDSatis", "PEG"]: extra[kx] = np.nan
    sc = lambda v: v * mult if v is not None and pd.notna(v) else v
    ni_, eq_, sh_ = _g(fin, ["Net Income"], 0), _g(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"], 0), info.get("sharesOutstanding")
    ok_sh = sh_ is not None and pd.notna(sh_) and sh_ > 0 and pd.notna(mult)
    eps_ = ni_ * mult / sh_ if ok_sh and pd.notna(ni_) else sc(info.get("trailingEps"))
    bvps_ = eq_ * mult / sh_ if ok_sh and pd.notna(eq_) else sc(info.get("bookValue"))
    cfo, fcf = sc(cfo), sc(fcf)
    return dict(**extra, ParaBirimi=ccy, Altman=az, AltmanBolge=abz, Piotroski=pf, Beneish=bm, BeneishDurum=bb, Nakit=nr, NakitNeden=nw, CFO=cfo, FCF=fcf, BorcDeg=dg,
        Kalite=label(sector, abz, pf, bb), v=6, EPS=eps_, BVPS=bvps_, Shares=info.get("sharesOutstanding"), Beta=info.get("beta"), ROEraw=info.get("returnOnEquity"), Payout=info.get("payoutRatio"), FK=info.get("trailingPE"), PDDD=info.get("priceToBook"), Buyume=bgr, KarBuyume=kgr)


def _bp_ready(b):
    if not b or b.get("bs") is None or b.get("fin") is None: return None
    bs, fin, cf = b["bs"].copy(), b["fin"].copy(), (b["cf"].copy() if b.get("cf") is not None else None)
    ta, rev = _g(bs, ["Total Assets"]), _g(fin, ["Total Revenue"])
    if pd.isna(ta) or pd.isna(rev): return None
    if "Total Liabilities Net Minority Interest" not in bs.index and "Stockholders Equity" in bs.index:
        bs.loc["Total Liabilities Net Minority Interest"] = bs.loc["Total Assets"] - bs.loc["Stockholders Equity"]
    if "EBITDA" not in fin.index and cf is not None and "EBIT" in fin.index and "Depreciation And Amortization" in cf.index:
        fin.loc["EBITDA"] = fin.loc["EBIT"] + cf.loc["Depreciation And Amortization"].abs()
    return bs, fin, cf

def _bp_extras(res, bs, fin, info):
    eq_, pc_, yd_ = _g(bs, ["Stockholders Equity"]), _g(bs, ["Paid In Capital"]), _g(bs, ["Revaluation Fund"])
    res["Ozkaynak"], res["OdenmisSermaye"], res["YDF"] = (None if pd.isna(x) else x for x in (eq_, pc_, yd_))
    if pd.notna(pc_) and pc_ > 0:
        if pd.notna(yd_): res["YDFOran"] = yd_ / pc_ * 100
        if pd.notna(eq_): res["BedelsizPot"] = (eq_ - pc_) / pc_ * 100
    mc = info.get("marketCap"); debt, cash = _g(bs, ["Total Debt"]), _g(bs, ["Cash And Cash Equivalents"])
    rev, ebitda = _g(fin, ["Total Revenue"]), _g(fin, ["EBITDA"])
    if mc and pd.notna(mc):
        if pd.notna(rev) and rev > 0:
            res["PDSatis"] = mc / rev
            if pd.notna(debt): res["FDSatis"] = (mc + debt - (0 if pd.isna(cash) else cash)) / rev
        if pd.notna(ebitda) and ebitda > 0 and pd.notna(debt): res["FDFAVOK"] = (mc + debt - (0 if pd.isna(cash) else cash)) / ebitda
    return res

def update_quality(symbols=None, progress=None):
    symbols = symbols or E.fund_set(); con = _init(); fx = {}
    for c_ in ["USD", "EUR"]:
        try: fx[c_] = float(yf.Ticker(c_ + "TRY=X").history(period="5d")["Close"].dropna().iloc[-1])
        except Exception: pass
    for i, s in enumerate(symbols):
        try:
            t = yf.Ticker(s + ".IS"); info = {}
            try: info = t.info or {}
            except Exception: pass
            kay = "Yahoo"; bpk = None
            try: bpk = B.fetch(s)
            except Exception: bpk = None
            rd = _bp_ready(bpk)
            if rd is not None:
                bs, fin, cf = rd; kay = "borsapy"
                info = {**{k_: v_ for k_, v_ in (bpk.get("info") or {}).items() if v_ is not None}, **{k_: v_ for k_, v_ in info.items() if v_ is not None}}
                info["financialCurrency"] = "TRY"
                if cf is None: cf = t.cashflow
            else:
                bs, fin, cf = t.balance_sheet, t.financials, t.cashflow
            res = compute(E.sector_of(s), bs, fin, cf, info, fx); res["Kaynak"] = kay
            if kay == "borsapy": res = _bp_extras(res, bs, fin, info)
            con.execute("INSERT OR REPLACE INTO quality VALUES(?,?,?)", (s, json.dumps(res, default=lambda o: None), time.time())); con.commit()
        except Exception: pass
        if progress: progress((i + 1) / len(symbols), s)
    con.close()

def load_all():
    con = _init(); rows = con.execute("SELECT symbol,j FROM quality").fetchall(); con.close()
    out = []
    for s, j in rows:
        d = json.loads(j); d["Sembol"] = s; out.append(d)
    df = pd.DataFrame(out)
    for c in ["Altman", "Piotroski", "Beneish", "CFO", "FCF", "BorcDeg", "FK", "PDDD", "Buyume", "KarBuyume", "EPS", "BVPS", "Shares", "Beta", "ROEraw", "Payout", "ROIC", "ROA", "NetBorcFAVOK", "FaizKarsilama", "CariOran", "PEG", "FDFAVOK", "FDSatis", "PDSatis", "TemettuVerim", "PiyasaDeg", "BrutMarj", "FaalMarj", "NetMarj", "BorcOzkaynak", "HizliOran", "Ozkaynak", "OdenmisSermaye", "YDF", "YDFOran", "BedelsizPot"]:
        if c in df: df[c] = pd.to_numeric(df[c], errors="coerce")
    return df

def why_score(r, d):
    x = d.iloc[-1]; p = d.iloc[-2]; c = x.close; rows = []
    A = lambda ad, pt, mx, ok: rows.append((ad, pt if ok else 0, mx))
    A("Fiyat EMA 50 üstünde", 6, 6, c > x.ema50); A("EMA 20 > EMA 50", 5, 5, x.ema20 > x.ema50); A("EMA 50 > EMA 200", 6, 6, x.ema50 > x.ema200)
    A("Fiyat EMA 200 üstünde", 3, 3, c > x.ema200); A("ADX > 20 ve +DI baskın", 5, 5, x.adx > 20 and x.pdi > x.mdi)
    rp = 8 if 50 <= x.rsi <= 70 else 4 if 40 <= x.rsi < 50 else 3 if x.rsi > 70 else 0
    rows.append((f"RSI {x.rsi:.0f} (50-70 ideal)", rp, 8)); A("MACD histogramı pozitif", 6, 6, x.mhist > 0); A("Histogram yükseliyor", 3, 3, x.mhist > p.mhist)
    A("Hacimli yükseliş günü", 3, 3, x.volume > x.volma and c > p.close)
    hi60 = d.high.tail(60).max(); A("60 günlük zirveye %5 içinde", 6, 6, c >= hi60 * 0.95)
    A("Dipler yükseliyor", 5, 5, d.low.tail(20).min() > d.low.iloc[-40:-20].min()); A("Tepeler yükseliyor", 4, 4, d.high.tail(20).max() > d.high.iloc[-40:-20].max())
    A("Günlük oynaklık düşük (ATR < %4)", 5, 5, x.atr / c < 0.04); A("İşlem hacmi yeterli", 5, 5, x.volma * c > 5e7)
    rows.append(("Temel puan (ROE, marj, borç, büyüme)", r["Temel"], 30))
    kaz = [f"{a} (+{p:g})" for a, p, m in rows if p >= m * 0.99 and m > 0]; kay = [f"{a} (0/{m:g})" for a, p, m in rows if p == 0]
    kis = [f"{a} ({p:g}/{m:g})" for a, p, m in rows if 0 < p < m * 0.99]
    return rows, kaz, kis, kay

def quality_text(s, q):
    if q is None: return "Bu hisse için kalite verisi henüz yüklenmedi (soldaki menüden kalite verisini güncelle)."
    f = lambda v, n=2: "yok" if pd.isna(v) else f"{v:.{n}f}"
    t = f"**Kalite etiketi: {q['Kalite']}.** Altman Z'' = {f(q['Altman'])} ({q['AltmanBolge']}), Piotroski F = {f(q['Piotroski'],0)}/9, Beneish M = {f(q['Beneish'])} ({q['BeneishDurum']}). "
    t += f"Nakit riski: **{q['Nakit']}** — {q['NakitNeden']} "
    if pd.notna(q.get("FK")): t += f"Değerleme: F/K {f(q['FK'],1)}, PD/DD {f(q.get('PDDD'),2)}. "
    t += "Not: Enflasyon muhasebesi (TMS 29) nedeniyle bilanço oranları yanıltıcı olabilir; bankalar ve aracı kurumlar için Altman ve Beneish uygulanmaz."
    return t
