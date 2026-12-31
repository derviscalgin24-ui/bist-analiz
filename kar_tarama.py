import json, time
import numpy as np, pandas as pd
import yfinance as yf
import engine as E

_ADLAR = ["Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operations"]


def _init():
    con = E.db()
    con.execute("CREATE TABLE IF NOT EXISTS kar(symbol TEXT PRIMARY KEY, j TEXT, updated REAL)")
    con.commit()
    return con


def _seri(t):
    q = t.quarterly_income_stmt
    if q is None or getattr(q, "empty", True):
        return None
    for n in _ADLAR:
        if n in q.index:
            s = pd.to_numeric(q.loc[n], errors="coerce").dropna()
            if len(s):
                return s.sort_index(ascending=False)
    return None


def update(symbols=None, progress=None):
    symbols = symbols or list(E.SYMBOLS)
    con = _init()
    for i, s in enumerate(symbols):
        try:
            sr = _seri(yf.Ticker(s + ".IS"))
            if sr is not None:
                j = {"tarih": [str(pd.Timestamp(x).date()) for x in sr.index[:6]], "net": [float(x) for x in sr.values[:6]]}
                con.execute("INSERT OR REPLACE INTO kar VALUES(?,?,?)", (s, json.dumps(j), time.time()))
                con.commit()
        except Exception:
            pass
        if progress:
            progress((i + 1) / len(symbols), s)
    con.close()


def load_all():
    con = _init()
    rows = con.execute("SELECT symbol, j, updated FROM kar").fetchall()
    con.close()
    out = []
    for s, j, u in rows:
        try:
            d = json.loads(j)
            tr, nt = d["tarih"], d["net"]
            if not nt:
                continue
            t0 = pd.Timestamp(tr[0])
            yoy = np.nan; yoy_t = None
            for k_, t_ in enumerate(tr):
                gun = (t0 - pd.Timestamp(t_)).days
                if 330 <= gun <= 400:
                    yoy = nt[k_]; yoy_t = t_
            out.append(dict(Sembol=s, Donem=tr[0], Q0=nt[0], Q1=nt[1] if len(nt) > 1 else np.nan,
                            OncekiDonem=tr[1] if len(tr) > 1 else None, Yoy=yoy, Guncelleme=u))
        except Exception:
            continue
    return pd.DataFrame(out)
