import numpy as np, pandas as pd

try:
    import borsapy as bp
except Exception:
    bp = None

MAP = {
    "Total Assets": ["toplam varlıklar", "toplam aktifler", "toplam aktif"],
    "Current Assets": ["dönen varlıklar"],
    "Current Liabilities": ["kısa vadeli yükümlülükler"],
    "Retained Earnings": ["geçmiş yıllar kar", "geçmiş yıllar zarar", "birikmiş kar"],
    "Stockholders Equity": ["ana ortaklığa ait özkaynaklar", "özkaynaklar"],
    "Total Liabilities Net Minority Interest": ["toplam yükümlülükler", "toplam borçlar"],
    "Long Term Debt": ["uzun vadeli finansal borç", "uzun vadeli borçlanmalar"],
    "Total Debt": ["toplam finansal borç"],
    "Cash And Cash Equivalents": ["nakit ve nakit benzerleri"],
    "Accounts Receivable": ["ticari alacaklar"],
    "Net PPE": ["maddi duran varlıklar"],
    "Total Revenue": ["satış gelirleri", "hasılat", "net faiz geliri", "faiz gelirleri"],
    "Gross Profit": ["brüt kar", "ticari faaliyetlerden brüt kar"],
    "Operating Income": ["esas faaliyet karı", "faaliyet karı"],
    "EBIT": ["faaliyet karı"],
    "Pretax Income": ["vergi öncesi kar", "sürdürülen faaliyetler vergi öncesi"],
    "Tax Provision": ["vergi gideri", "dönem vergi"],
    "Interest Expense": ["finansman giderleri", "faiz giderleri", "(esas faaliyet dışı) finansal giderler"],
    "Net Income": ["net dönem karı", "net dönem kârı", "net dönem k", "dönem net k", "ana ortaklık payları"],
    "Selling General And Administration": ["genel yönetim giderleri"],
    "Operating Cash Flow": ["işletme faaliyetlerinden", "faaliyetlerden elde edilen nakit"],
    "Capital Expenditure": ["maddi duran varlık alımları", "maddi ve maddi olmayan duran varlık alım"],
    "Depreciation And Amortization": ["amortisman"],
    "Free Cash Flow": ["serbest nakit akım"],
}

def _lc(s): return str(s).strip().replace("İ", "i").replace("I", "ı").lower()

def _orient(df):
    if df is None or not hasattr(df, "shape") or df.empty: return None
    d = df.copy()
    if not all(isinstance(i, str) for i in d.index[: min(5, len(d.index))]) and all(isinstance(c, str) for c in d.columns[: min(5, len(d.columns))]):
        d = d.T
    try: d = d[sorted(d.columns, key=lambda c: str(c), reverse=True)]
    except Exception: pass
    return d

def _normalize(df):
    d = _orient(df)
    if d is None: return None
    labels = {i: _lc(i) for i in d.index}; rows = {}
    for eng, pats in MAP.items():
        for p in pats:
            hit = next((i for i, l in labels.items() if l.startswith(p)), None) or next((i for i, l in labels.items() if p in l), None)
            if hit is not None:
                v = d.loc[hit]
                if isinstance(v, pd.DataFrame): v = v.iloc[0]
                rows[eng] = pd.to_numeric(v, errors="coerce").values; break
    pos = [n for n, i in enumerate(d.index) if _lc(i) == "finansal borçlar"]
    if pos and "Total Debt" not in rows:
        vs = [pd.to_numeric(d.iloc[n], errors="coerce").fillna(0).values for n in pos]
        rows["Total Debt"] = np.sum(vs, axis=0)
        if len(pos) >= 2: rows["Long Term Debt"] = pd.to_numeric(d.iloc[pos[-1]], errors="coerce").values
    if not rows: return None
    return pd.DataFrame(rows, index=d.columns).T

def _stmt(t, name, group):
    fn = getattr(t, "get_" + name)
    try: return fn(financial_group=group) if group else fn()
    except Exception: return None

def _both(t, name):
    d = _stmt(t, name, None)
    if d is None or getattr(d, "empty", True): d = _stmt(t, name, "UFRS")
    return d

def fetch(sym):
    if bp is None: return None
    t = bp.Ticker(sym)
    out = dict(bs=_normalize(_both(t, "balance_sheet")), fin=_normalize(_both(t, "income_stmt")), cf=_normalize(_both(t, "cashflow")), info={})
    try: out["info"] = dict(t.info or {})
    except Exception: pass
    return out

def analyst(sym):
    if bp is None: return {}
    t = bp.Ticker(sym); res = {}
    for k in ["analyst_price_targets", "recommendations_summary", "major_holders"]:
        try:
            v = getattr(t, k)
            res[k] = v.to_dict() if hasattr(v, "to_dict") else v
        except Exception as ex: res[k] = f"hata: {type(ex).__name__}"
    return res

def raw_labels(sym):
    t = bp.Ticker(sym); out = {}
    for k in ["balance_sheet", "income_stmt", "cashflow"]:
        try:
            d = _both(t, k)
            if d is None: raise ValueError("veri yok (XI_29 ve UFRS denendi)")
            ix = list(map(str, d.index)); keys = ("kar", "kâr", "özkaynak", "toplam", "faiz", "hasılat", "satış", "amortisman", "işletme", "nakit", "borç", "finansal", "gider", "yükümlülük", "kiralama", "vergi")
            out[k] = (d.shape, [x for x in ix if any(w in _lc(x) for w in keys)][:90], list(map(str, d.columns[:4])), "ilk satır: " + ix[0])
        except Exception as ex: out[k] = f"hata: {type(ex).__name__}: {str(ex)[:120]}"
    return out
