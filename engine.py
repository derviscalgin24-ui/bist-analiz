import sqlite3, json, os, time, urllib.request, urllib.parse
import numpy as np, pandas as pd, yfinance as yf

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bist.db")
CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ayarlar.json")
SYMBOLS = """AKBNK ARCLK ASELS BIMAS EKGYO ENKAI EREGL FROTO GARAN GUBRF HEKTS ISCTR KCHOL KONTR KRDMD MGROS
ODAS OYAKC PETKM PGSUS SAHOL SASA SISE TAVHL TCELL THYAO TOASO TTKOM TUPRS YKBNK VESTL DOHOL AKSEN ALARK
CIMSA TKFEN ULKER AEFES CCOLA SOKM MAVI ISMEN HALKB VAKBN TSKB ENJSA AGHOL BRSAN CANTE""".split()

def db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS prices(symbol TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL, PRIMARY KEY(symbol,date));
    CREATE TABLE IF NOT EXISTS fund(symbol TEXT PRIMARY KEY, name TEXT, sector TEXT, roe REAL, margin REAL, de REAL, growth REAL, updated REAL);
    CREATE TABLE IF NOT EXISTS portfolio(id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, qty REAL, cost REAL);
    CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, kind TEXT, value REAL, active INTEGER DEFAULT 1, last_sent TEXT);
    """)
    return c

def load_cfg():
    try: return json.load(open(CFG, encoding="utf-8"))
    except Exception: return {"telegram_token": "", "telegram_chat_id": ""}

def save_cfg(c): json.dump(c, open(CFG, "w", encoding="utf-8"))

def telegram(msg):
    c = load_cfg()
    if not c.get("telegram_token") or not c.get("telegram_chat_id"): return False
    try:
        u = f"https://api.telegram.org/bot{c['telegram_token']}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": c["telegram_chat_id"], "text": msg}).encode()
        urllib.request.urlopen(u, data, timeout=15); return True
    except Exception: return False

def update_prices(symbols=SYMBOLS, progress=None):
    con = db(); ok = 0
    for i, s in enumerate(symbols):
        try:
            h = yf.Ticker(s + ".IS").history(period="2y", auto_adjust=True)
            if len(h):
                rows = [(s, str(ix.date()), r.Open, r.High, r.Low, r.Close, r.Volume) for ix, r in h.iterrows()]
                con.executemany("INSERT OR REPLACE INTO prices VALUES(?,?,?,?,?,?,?)", rows); ok += 1
        except Exception: pass
        if progress: progress((i + 1) / len(symbols), s)
    con.commit(); con.close(); return ok

def update_fund(symbols=SYMBOLS, force=False, progress=None):
    con = db(); now = time.time()
    for i, s in enumerate(symbols):
        r = con.execute("SELECT updated FROM fund WHERE symbol=?", (s,)).fetchone()
        if r and not force and now - r[0] < 7 * 86400: continue
        try:
            inf = yf.Ticker(s + ".IS").info
            con.execute("INSERT OR REPLACE INTO fund VALUES(?,?,?,?,?,?,?,?)", (s, inf.get("shortName", s), inf.get("sector", "Diger"),
                inf.get("returnOnEquity"), inf.get("profitMargins"), inf.get("debtToEquity"), inf.get("revenueGrowth"), now))
        except Exception: pass
        if progress: progress((i + 1) / len(symbols), s)
    con.commit(); con.close()

def prices(symbol):
    con = db()
    df = pd.read_sql("SELECT * FROM prices WHERE symbol=? ORDER BY date", con, params=(symbol,), parse_dates=["date"])
    con.close(); return df.set_index("date")

def ema(s, n): return s.ewm(span=n, adjust=False).mean()
def rsi(c, n=14):
    d = c.diff(); g = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean(); l = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + g / l.replace(0, np.nan))
def atr(df, n=14):
    tr = pd.concat([df.high - df.low, (df.high - df.close.shift()).abs(), (df.low - df.close.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()
def adx(df, n=14):
    up = df.high.diff(); dn = -df.low.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(df, n)
    pdi = 100 * pd.Series(pdm, index=df.index).ewm(alpha=1/n, adjust=False).mean() / a
    mdi = 100 * pd.Series(mdm, index=df.index).ewm(alpha=1/n, adjust=False).mean() / a
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1/n, adjust=False).mean(), pdi, mdi

def indicators(df):
    df = df.copy(); c = df.close
    df["ema20"], df["ema50"], df["ema200"] = ema(c, 20), ema(c, 50), ema(c, 200)
    df["rsi"] = rsi(c); m = ema(c, 12) - ema(c, 26); df["macd"] = m; df["mhist"] = m - ema(m, 9)
    df["atr"] = atr(df); df["adx"], df["pdi"], df["mdi"] = adx(df)
    ma = c.rolling(20).mean(); sd = c.rolling(20).std(); df["bb_up"], df["bb_lo"] = ma + 2*sd, ma - 2*sd
    df["volma"] = df.volume.rolling(20).mean(); return df

def fund_points(f):
    if f is None: return 15.0, False
    def sc(v, lo, hi, mx, inv=False):
        if v is None or (isinstance(v, float) and np.isnan(v)): return mx / 2
        x = (v - lo) / (hi - lo); x = 1 - x if inv else x
        return float(np.clip(x, 0, 1)) * mx
    p = sc(f["roe"], 0, 0.30, 8) + sc(f["margin"], 0, 0.20, 7) + sc(f["de"], 0, 200, 7, inv=True) + sc(f["growth"], 0, 0.60, 8)
    return p, True

def score_symbol(s, f=None):
    df = prices(s)
    if len(df) < 120: return None
    d = indicators(df); x = d.iloc[-1]; p = d.iloc[-2]; c = x.close
    t = (6 if c > x.ema50 else 0) + (5 if x.ema20 > x.ema50 else 0) + (6 if x.ema50 > x.ema200 else 0) + (3 if c > x.ema200 else 0) + (5 if x.adx > 20 and x.pdi > x.mdi else 0)
    m = (8 if 50 <= x.rsi <= 70 else 4 if 40 <= x.rsi < 50 else 3 if x.rsi > 70 else 0) + (6 if x.mhist > 0 else 0) + (3 if x.mhist > p.mhist else 0) + (3 if x.volume > x.volma and c > p.close else 0)
    hi60 = d.high.tail(60).max(); l1 = d.low.tail(20).min(); l0 = d.low.iloc[-40:-20].min(); h1 = d.high.tail(20).max(); h0 = d.high.iloc[-40:-20].max()
    st = (6 if c >= hi60 * 0.95 else 0) + (5 if l1 > l0 else 0) + (4 if h1 > h0 else 0)
    lv = (5 if x.atr / c < 0.04 else 0) + (5 if x.volma * c > 5e7 else 0)
    fp, has = fund_points(f)
    total = t + m + st + lv + fp
    if x.rsi > 75 and c > x.bb_up: sig = "Asiri isinmis"
    elif total >= 70 and t >= 15 and c > x.ema50: sig = "Guclu aday"
    elif total >= 55: sig = "Izle"
    elif total < 40 or c < x.ema200: sig = "Riskli"
    else: sig = "Notr"
    return dict(Sembol=s, Fiyat=round(c, 2), Gunluk=round((c / p.close - 1) * 100, 2), Skor=round(total, 1), Trend=t, Momentum=m, Yapi=st, Likidite=lv,
                Temel=round(fp, 1), TemelVeri=has, RSI=round(x.rsi, 1), ADX=round(x.adx, 1), Sinyal=sig, Tarih=str(d.index[-1].date()))

def all_scores():
    con = db(); fd = pd.read_sql("SELECT * FROM fund", con).set_index("symbol"); con.close(); rows = []
    for s in SYMBOLS:
        f = fd.loc[s] if s in fd.index else None
        r = score_symbol(s, f)
        if r:
            r["Sektor"] = f["sector"] if f is not None and f["sector"] else "Diger"
            r["Ad"] = f["name"] if f is not None else s; rows.append(r)
    df = pd.DataFrame(rows)
    if len(df):
        g = df.groupby("Sektor")["Skor"]
        df["SektorOrt"] = g.transform("mean").round(1)
        sd = g.transform("std").replace(0, np.nan)
        df["SektorZ"] = ((df.Skor - df.SektorOrt) / sd).fillna(0).round(2)
    return df

def check_alerts(scores):
    con = db(); al = pd.read_sql("SELECT * FROM alerts WHERE active=1", con); out = []
    for _, a in al.iterrows():
        r = scores[scores.Sembol == a.symbol]
        if r.empty: continue
        r = r.iloc[0]
        v = {"Fiyat": r.Fiyat, "Skor": r.Skor, "RSI": r.RSI}[a.kind.split()[0]]
        hit = v > a.value if a.kind.endswith("ustu") else v < a.value
        if hit:
            msg = f"{a.symbol}: {a.kind} {a.value} (su an {v})"; out.append(msg)
            if a.last_sent != r.Tarih:
                telegram("BIST alarm - " + msg); con.execute("UPDATE alerts SET last_sent=? WHERE id=?", (r.Tarih, a.id))
    con.commit(); con.close(); return out
