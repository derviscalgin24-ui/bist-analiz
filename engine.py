import sqlite3, json, os, time, urllib.request, urllib.parse
import numpy as np, pandas as pd, yfinance as yf

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "bist.db")
CFG = os.path.join(BASE, "ayarlar.json")
CORE = """AKBNK ARCLK ASELS BIMAS EKGYO ENKAI EREGL FROTO GARAN GUBRF HEKTS ISCTR KCHOL KONTR KRDMD MGROS
ODAS OYAKC PETKM PGSUS SAHOL SASA SISE TAVHL TCELL THYAO TOASO TTKOM TUPRS YKBNK VESTL DOHOL AKSEN ALARK
CIMSA TKFEN ULKER AEFES CCOLA SOKM MAVI ISMEN HALKB VAKBN TSKB ENJSA AGHOL BRSAN CANTE""".split()
from semboller import ALL_SYMBOLS
SYMBOLS = sorted(set(ALL_SYMBOLS) | set(CORE))
SEKTOR = {**dict.fromkeys("AKBNK GARAN ISCTR YKBNK HALKB VAKBN TSKB".split(), "Banka"), "ISMEN": "Aracı Kurum",
 **dict.fromkeys("KCHOL SAHOL DOHOL AGHOL".split(), "Holding"), **dict.fromkeys("ARCLK VESTL".split(), "Dayanıklı Tüketim"),
 **dict.fromkeys("FROTO TOASO".split(), "Otomotiv"), "ASELS": "Savunma", **dict.fromkeys("AKSEN ODAS ENJSA ALARK CANTE".split(), "Enerji"),
 "TUPRS": "Petrol", **dict.fromkeys("EREGL KRDMD BRSAN".split(), "Demir Çelik"), **dict.fromkeys("PETKM SASA GUBRF HEKTS".split(), "Kimya"),
 **dict.fromkeys("BIMAS MGROS SOKM MAVI".split(), "Perakende"), **dict.fromkeys("ULKER AEFES CCOLA".split(), "Gıda-İçecek"),
 **dict.fromkeys("THYAO PGSUS TAVHL".split(), "Ulaştırma"), **dict.fromkeys("TCELL TTKOM".split(), "İletişim"),
 "EKGYO": "GYO", **dict.fromkeys("OYAKC CIMSA".split(), "Çimento"), **dict.fromkeys("ENKAI TKFEN".split(), "İnşaat"), "KONTR": "Teknoloji", "SISE": "Cam"}

def db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS prices(symbol TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL, PRIMARY KEY(symbol,date));
    CREATE TABLE IF NOT EXISTS fund(symbol TEXT PRIMARY KEY, name TEXT, sector TEXT, roe REAL, margin REAL, de REAL, growth REAL, updated REAL);
    CREATE TABLE IF NOT EXISTS portfolio(id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, qty REAL, cost REAL);
    CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, kind TEXT, value REAL, active INTEGER DEFAULT 1, last_sent TEXT);
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v REAL);
    """)
    return c

def last_update():
    con = db(); r = con.execute("SELECT v FROM meta WHERE k='px'").fetchone(); con.close(); return r[0] if r else 0
def mark_update():
    con = db(); con.execute("INSERT OR REPLACE INTO meta VALUES('px',?)", (time.time(),)); con.commit(); con.close()
def needs_update(hours=3):
    con = db(); n = con.execute("SELECT COUNT(DISTINCT symbol) FROM prices").fetchone()[0]; con.close()
    return n < 0.9 * len(SYMBOLS) or time.time() - last_update() > hours * 3600

def load_cfg():
    try: return json.load(open(CFG, encoding="utf-8"))
    except Exception: return {"telegram_token": "", "telegram_chat_id": ""}
def save_cfg(c): json.dump(c, open(CFG, "w", encoding="utf-8"))
def telegram(msg):
    c = load_cfg()
    if not c.get("telegram_token") or not c.get("telegram_chat_id"): return False
    try:
        data = urllib.parse.urlencode({"chat_id": c["telegram_chat_id"], "text": msg}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{c['telegram_token']}/sendMessage", data, timeout=15); return True
    except Exception: return False

YF_SEKTOR = {"Financial Services": "Finans", "Industrials": "Sanayi", "Basic Materials": "Hammadde", "Consumer Cyclical": "Tüketim",
 "Consumer Defensive": "Gıda-Perakende", "Energy": "Enerji", "Utilities": "Enerji", "Real Estate": "GYO", "Technology": "Teknoloji",
 "Communication Services": "İletişim", "Healthcare": "Sağlık"}
def yf_sector(inf):
    ind = (inf.get("industry") or "").lower(); sec = inf.get("sector") or ""
    if "bank" in ind: return "Banka"
    if "capital markets" in ind or "brokerage" in ind: return "Aracı Kurum"
    if "insurance" in ind: return "Sigorta"
    return YF_SEKTOR.get(sec, "Diğer")

def sector_of(s):
    if s in SEKTOR: return SEKTOR[s]
    con = db(); r = con.execute("SELECT sector FROM fund WHERE symbol=?", (s,)).fetchone(); con.close()
    return r[0] if r and r[0] else "Diğer"

def fund_set(n=100):
    con = db()
    try:
        rows = con.execute("""SELECT symbol FROM (SELECT symbol, AVG(close*volume) v FROM (SELECT symbol, close, volume,
            ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY date DESC) rn FROM prices) WHERE rn<=20 GROUP BY symbol) ORDER BY v DESC LIMIT ?""", (n,)).fetchall()
    except Exception: rows = []
    con.close(); return sorted(set(r[0] for r in rows) | set(CORE))

def _save(con, h, s):
    h = h.dropna(subset=["Close"])
    if not len(h): return 0
    rows = [(s, str(ix.date()), float(r.Open), float(r.High), float(r.Low), float(r.Close), float(r.Volume) if pd.notna(r.Volume) else 0.0) for ix, r in h.iterrows()]
    con.executemany("INSERT OR REPLACE INTO prices VALUES(?,?,?,?,?,?,?)", rows); return 1

def update_prices(symbols=None, progress=None, chunk=40):
    symbols = symbols or SYMBOLS; con = db(); ok = 0
    have = dict(con.execute("SELECT symbol, COUNT(*) FROM prices GROUP BY symbol").fetchall())
    groups = [("2y", [s for s in symbols if have.get(s, 0) < 200]), ("1mo", [s for s in symbols if have.get(s, 0) >= 200])]
    total = len(symbols); done = 0
    for per, lst in groups:
        for k in range(0, len(lst), chunk):
            part = lst[k:k + chunk]
            try:
                df = yf.download([s + ".IS" for s in part], period=per, auto_adjust=True, group_by="ticker", threads=True, progress=False)
                for s in part:
                    try:
                        h = df[s + ".IS"] if isinstance(df.columns, pd.MultiIndex) else df
                        ok += _save(con, h, s)
                    except Exception: pass
                con.commit()
            except Exception: pass
            done += len(part)
            if progress: progress(min(done / total, 1.0), f"{done}/{total}")
    con.close()
    if ok: mark_update()
    return ok

def update_fund(symbols=None, force=False, progress=None):
    symbols = symbols or fund_set(); con = db(); now = time.time()
    for i, s in enumerate(symbols):
        r = con.execute("SELECT updated FROM fund WHERE symbol=?", (s,)).fetchone()
        if r and not force and now - r[0] < 7 * 86400: continue
        try:
            inf = yf.Ticker(s + ".IS").info
            con.execute("INSERT OR REPLACE INTO fund VALUES(?,?,?,?,?,?,?,?)", (s, inf.get("shortName", s), SEKTOR.get(s) or yf_sector(inf),
                inf.get("returnOnEquity"), inf.get("profitMargins"), inf.get("debtToEquity"), inf.get("revenueGrowth"), now)); con.commit()
        except Exception: pass
        if progress: progress((i + 1) / len(symbols), s)
    con.commit(); con.close()

def prices(symbol):
    con = db()
    df = pd.read_sql("SELECT * FROM prices WHERE symbol=? ORDER BY date", con, params=(symbol,), parse_dates=["date"])
    con.close(); return df.set_index("date")

def get_fund(s):
    con = db(); df = pd.read_sql("SELECT * FROM fund WHERE symbol=?", con, params=(s,)); con.close()
    return df.iloc[0] if len(df) else None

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
    df["rsi"] = rsi(c); m = ema(c, 12) - ema(c, 26); df["macd"] = m; df["msig"] = ema(m, 9); df["mhist"] = m - df["msig"]
    df["atr"] = atr(df); df["adx"], df["pdi"], df["mdi"] = adx(df)
    ma = c.rolling(20).mean(); sd = c.rolling(20).std(); df["bb_mid"] = ma; df["bb_up"], df["bb_lo"] = ma + 2*sd, ma - 2*sd
    df["bw"] = (df.bb_up - df.bb_lo) / ma; df["volma"] = df.volume.rolling(20).mean(); return df

def levels(d):
    d = d.tail(250); w = 5; hi = d.high.values; lo = d.low.values; pts = []
    for i in range(w, len(d) - w):
        if hi[i] == hi[i-w:i+w+1].max(): pts.append(hi[i])
        if lo[i] == lo[i-w:i+w+1].min(): pts.append(lo[i])
    cl = []
    for p in sorted(pts):
        if cl and abs(p / np.mean(cl[-1]) - 1) < 0.015: cl[-1].append(p)
        else: cl.append([p])
    return [(float(np.mean(c)), len(c)) for c in cl]

def sr(d):
    c = d.close.iloc[-1]; lv = levels(d)
    sup = sorted([l for l in lv if l[0] < c], key=lambda x: -x[0])[:3]
    res = sorted([l for l in lv if l[0] >= c], key=lambda x: x[0])[:3]
    return sup, res

def signals(d):
    c = d.close; up = lambda a, b: (a > b) & (a.shift() <= b.shift()); dn = lambda a, b: (a < b) & (a.shift() >= b.shift())
    buy = up(d.ema20, d.ema50) | (up(d.macd, d.msig) & (c > d.ema50)) | ((d.rsi > 30) & (d.rsi.shift() <= 30))
    sell = dn(d.ema20, d.ema50) | (dn(d.macd, d.msig) & (c < d.ema50)) | ((d.rsi < 70) & (d.rsi.shift() >= 70))
    return buy.fillna(False), sell.fillna(False)

def votes(d):
    x = d.iloc[-1]; c = x.close; v = []
    v.append(("EMA dizilimi", "AL" if x.ema20 > x.ema50 > x.ema200 else "SAT" if x.ema20 < x.ema50 < x.ema200 else "NÖTR"))
    v.append(("Fiyat / EMA50", "AL" if c > x.ema50 else "SAT"))
    v.append(("MACD", "AL" if x.macd > x.msig and x.mhist > 0 else "SAT" if x.macd < x.msig else "NÖTR"))
    v.append(("RSI", "SAT" if x.rsi > 75 else "AL" if 50 <= x.rsi <= 70 else "AL" if x.rsi < 30 else "SAT" if x.rsi < 40 else "NÖTR"))
    v.append(("Bollinger", "SAT" if c > x.bb_up else "AL" if c < x.bb_lo else "AL" if c > x.bb_mid else "SAT"))
    v.append(("ADX / DI", ("AL" if x.pdi > x.mdi else "SAT") if x.adx > 20 else "NÖTR"))
    v.append(("Hacim", "AL" if x.volume > x.volma and c > d.close.iloc[-2] else "SAT" if x.volume > x.volma and c < d.close.iloc[-2] else "NÖTR"))
    return v

def fund_points(f):
    if f is None: return 15.0, False
    def sc(v, lo, hi, mx, inv=False):
        if v is None or (isinstance(v, float) and np.isnan(v)): return mx / 2
        x = (v - lo) / (hi - lo); x = 1 - x if inv else x
        return float(np.clip(x, 0, 1)) * mx
    return sc(f["roe"], 0, 0.30, 8) + sc(f["margin"], 0, 0.20, 7) + sc(f["de"], 0, 200, 7, inv=True) + sc(f["growth"], 0, 0.60, 8), True

def score_symbol(s, f=None):
    df = prices(s)
    if len(df) < 120: return None
    d = indicators(df); x = d.iloc[-1]; p = d.iloc[-2]; c = x.close
    t = (6 if c > x.ema50 else 0) + (5 if x.ema20 > x.ema50 else 0) + (6 if x.ema50 > x.ema200 else 0) + (3 if c > x.ema200 else 0) + (5 if x.adx > 20 and x.pdi > x.mdi else 0)
    m = (8 if 50 <= x.rsi <= 70 else 4 if 40 <= x.rsi < 50 else 3 if x.rsi > 70 else 0) + (6 if x.mhist > 0 else 0) + (3 if x.mhist > p.mhist else 0) + (3 if x.volume > x.volma and c > p.close else 0)
    hi60 = d.high.tail(60).max(); l1 = d.low.tail(20).min(); l0 = d.low.iloc[-40:-20].min(); h1 = d.high.tail(20).max(); h0 = d.high.iloc[-40:-20].max()
    st = (6 if c >= hi60 * 0.95 else 0) + (5 if l1 > l0 else 0) + (4 if h1 > h0 else 0)
    lv = (5 if x.atr / c < 0.04 else 0) + (5 if x.volma * c > 5e7 else 0)
    fp, has = fund_points(f); total = t + m + st + lv + fp
    if x.rsi > 75 and c > x.bb_up: sig = "Aşırı ısınmış"
    elif total >= 70 and t >= 15 and c > x.ema50: sig = "Güçlü aday"
    elif total >= 55: sig = "İzle"
    elif total < 40 or c < x.ema200: sig = "Riskli"
    else: sig = "Nötr"
    ret = lambda n: round((c / d.close.iloc[-1-n] - 1) * 100, 1) if len(d) > n else np.nan
    sup, res = sr(d); vt = votes(d)
    return dict(Sembol=s, Fiyat=round(c, 2), Gunluk=round((c / p.close - 1) * 100, 2), Skor=round(total, 1), Trend=t, Momentum=m, Yapi=st, Likidite=lv,
        Temel=round(fp, 1), TemelVeri=has, IslemHacmi=round(x.volma * c / 1e6, 1), RSI=round(x.rsi, 1), ADX=round(x.adx, 1), Sinyal=sig, Tarih=str(d.index[-1].date()),
        G1H=ret(5), G1A=ret(21), G3A=ret(63), G1Y=ret(250), Zirve52=round((c / d.high.tail(250).max() - 1) * 100, 1),
        HacimOran=round(x.volume / x.volma, 2) if x.volma else np.nan, ATRyuzde=round(x.atr / c * 100, 2),
        BBpoz=round((c - x.bb_lo) / (x.bb_up - x.bb_lo), 2) if x.bb_up != x.bb_lo else 0.5,
        EMA200ustu=bool(c > x.ema200), Destek=round(sup[0][0], 2) if sup else np.nan, Direnc=round(res[0][0], 2) if res else np.nan,
        OyAL=sum(1 for _, k in vt if k == "AL"), OySAT=sum(1 for _, k in vt if k == "SAT"))

def all_scores():
    con = db(); fd = pd.read_sql("SELECT * FROM fund", con).set_index("symbol"); con.close(); rows = []
    for s in SYMBOLS:
        f = fd.loc[s] if s in fd.index else None
        r = score_symbol(s, f)
        if r:
            r["Sektor"] = SEKTOR.get(s) or (f["sector"] if f is not None and f["sector"] else "Diğer"); r["Ad"] = f["name"] if f is not None and f["name"] else s
            for k, col in [("ROE", "roe"), ("Marj", "margin"), ("BorcOz", "de"), ("Buyume", "growth")]:
                r[k] = f[col] if f is not None else np.nan
            rows.append(r)
    df = pd.DataFrame(rows)
    if len(df):
        g = df.groupby("Sektor")["Skor"]; df["SektorOrt"] = g.transform("mean").round(1)
        sd = g.transform("std").replace(0, np.nan); df["SektorZ"] = ((df.Skor - df.SektorOrt) / sd).fillna(0).round(2)
        df["SektorG1A"] = df.groupby("Sektor")["G1A"].transform("mean").round(1)
    return df

def narrative(s, r, d, f=None):
    x = d.iloc[-1]; c = x.close; sup, res = sr(d); vt = votes(d); out = []
    z = r["SektorZ"]; rel = "sektör ortalamasının belirgin üzerinde" if z > 0.7 else "sektör ortalamasının üzerinde" if z > 0.2 else "sektör ortalamasının belirgin altında" if z < -0.7 else "sektör ortalamasının altında" if z < -0.2 else "sektör ortalamasına yakın"
    out.append(("Genel görünüm", f"{s} son kapanışta **{c:.2f} TL** (günlük %{r['Gunluk']:+.2f}). Sağlık skoru **{r['Skor']}/100** ve sistem sinyali **{r['Sinyal']}**. "
        f"{r['Sektor']} sektöründe ortalama skor {r['SektorOrt']}; {s} bu ortalamaya göre {rel} (z = {z:+.2f}). "
        f"Yedi göstergenin oylamasında {r['OyAL']} AL, {r['OySAT']} SAT eğilimi var."))
    if x.ema20 > x.ema50 > x.ema200: tr = "EMA 20 > 50 > 200 dizilimi tam yükseliş trendini gösteriyor."
    elif x.ema20 < x.ema50 < x.ema200: tr = "EMA 20 < 50 < 200 dizilimi tam düşüş trendini gösteriyor."
    else: tr = "Ortalamalar karışık dizilmiş; net bir trend yok, fiyat geçiş veya yatay evrede."
    pw = "güçlü" if x.adx > 30 else "orta" if x.adx > 20 else "zayıf"
    out.append(("Trend", f"{tr} Fiyat EMA 50'nin ({x.ema50:.2f}) {'üzerinde' if c > x.ema50 else 'altında'}, EMA 200'ün ({x.ema200:.2f}) {'üzerinde' if c > x.ema200 else 'altında'}. "
        f"ADX {x.adx:.1f} ile trend gücü {pw}; {'+DI baskın, alıcılar önde' if x.pdi > x.mdi else '-DI baskın, satıcılar önde'}. "
        f"Getiriler: 1 hafta %{r['G1H']}, 1 ay %{r['G1A']}, 3 ay %{r['G3A']}, 1 yıl %{r['G1Y']}. 52 hafta zirvesine uzaklık %{r['Zirve52']}."))
    rz = "aşırı alım bölgesinde, kısa vadeli geri çekilme riski yüksek" if x.rsi > 70 else "güçlü ama aşırı olmayan bölgede" if x.rsi >= 55 else "nötr bölgede" if x.rsi >= 45 else "zayıf bölgede" if x.rsi >= 30 else "aşırı satım bölgesinde, tepki alımı ihtimali var"
    out.append(("Momentum", f"RSI {x.rsi:.1f} ile {rz}. MACD {'sinyal çizgisinin üzerinde' if x.macd > x.msig else 'sinyal çizgisinin altında'}; histogram {'büyüyor' if x.mhist > d.mhist.iloc[-2] else 'küçülüyor'}, "
        f"bu da momentumun {'güçlendiğini' if x.mhist > d.mhist.iloc[-2] else 'zayıfladığını'} gösteriyor."))
    bw = d.bw.tail(120); sq = x.bw <= bw.quantile(0.2)
    out.append(("Volatilite ve Bollinger", f"Fiyat Bollinger bandı içinde %{r['BBpoz']*100:.0f} konumunda (0 = alt bant, 100 = üst bant). Günlük ATR fiyatın %{r['ATRyuzde']}'i kadar. "
        + ("Bant genişliği son 120 günün en dar %20'sinde: sıkışma var, güçlü bir yön hareketi yaklaşıyor olabilir. " if sq else "Bantlarda belirgin bir sıkışma yok. ")
        + ("Fiyat üst bandın dışında, yeni giriş için riskli." if c > x.bb_up else "Fiyat alt bandın dışında, tepki ihtimali var ama düşüş trendi sürüyor olabilir." if c < x.bb_lo else "")))
    S = "; ".join(f"{p:.2f} ({n} temas, %{(p/c-1)*100:+.1f})" for p, n in sup) or "yakın destek yok"
    R = "; ".join(f"{p:.2f} ({n} temas, %{(p/c-1)*100:+.1f})" for p, n in res) or "yakın direnç yok (zirve bölgesinde)"
    out.append(("Destek ve direnç", f"Yakın destekler: {S}. Yakın dirençler: {R}. Temas sayısı yüksek seviyeler daha güvenilir kabul edilir."))
    out.append(("Hacim ve likidite", f"Son hacim 20 günlük ortalamanın {r['HacimOran']} katı. {'Hareket hacimle destekleniyor.' if r['HacimOran'] > 1.2 else 'Hacim zayıf; hareketin kalıcılığı sorgulanmalı.' if r['HacimOran'] < 0.7 else 'Hacim normal seviyede.'}"))
    if r["TemelVeri"] and f is not None:
        fm = lambda v, p=True: "veri yok" if v is None or pd.isna(v) else (f"%{v*100:.1f}" if p else f"{v:.0f}")
        out.append(("Temel sağlık", f"Özsermaye kârlılığı {fm(f['roe'])}, net kâr marjı {fm(f['margin'])}, borç/özsermaye {fm(f['de'], False)}, gelir büyümesi {fm(f['growth'])}. Temel puan {r['Temel']}/30. "
            "Yüksek enflasyon döneminde nominal büyüme yanıltıcı olabilir; reel büyümeyi ayrıca değerlendir."))
    else: out.append(("Temel sağlık", "Bu hisse için temel veri alınamadı; temel puan nötr (15/30) kabul edildi. Skor ağırlıklı olarak teknik görünümü yansıtıyor."))
    up_t = res[0][0] if res else c + 2 * x.atr; dn_t = sup[0][0] if sup else c - 2 * x.atr
    out.append(("Senaryolar", f"**Yükseliş:** {up_t:.2f} üzerinde hacimli kapanış gelirse kırılım teyit olur; bir sonraki hedef {(res[1][0] if len(res) > 1 else c + 4*x.atr):.2f} civarı. "
        f"**Düşüş:** {dn_t:.2f} altında kapanış gelirse zayıflama hızlanabilir; bir sonraki destek {(sup[1][0] if len(sup) > 1 else c - 4*x.atr):.2f}. "
        f"ATR'ye göre referans stop {c - 2*x.atr:.2f}, 2R hedef {c + 4*x.atr:.2f}."))
    rk = []
    if x.rsi > 70: rk.append("RSI aşırı alım bölgesinde")
    if c < x.ema200: rk.append("fiyat uzun vadeli ortalamanın (EMA 200) altında")
    if r["HacimOran"] < 0.7: rk.append("hacim düşük")
    if r["ATRyuzde"] > 4: rk.append("günlük oynaklık yüksek")
    if r["Zirve52"] < -30: rk.append("52 hafta zirvesinden %30'dan fazla uzak")
    out.append(("Dikkat edilecekler", ("; ".join(rk).capitalize() + ".") if rk else "Öne çıkan bir risk işareti yok; yine de stop seviyesi belirlemeden pozisyon açma."))
    out.append(("Uyarı", "Bu yorum, kural tabanlı bir analiz motoru tarafından fiyat verisinden üretilmiştir; yapay zekâ modeli veya yatırım danışmanlığı değildir. Gecikmeli gün sonu veriyle çalışır."))
    return out

def check_alerts(scores):
    con = db(); al = pd.read_sql("SELECT * FROM alerts WHERE active=1", con); out = []
    for _, a in al.iterrows():
        r = scores[scores.Sembol == a.symbol]
        if r.empty: continue
        r = r.iloc[0]; v = {"Fiyat": r.Fiyat, "Skor": r.Skor, "RSI": r.RSI}[a.kind.split()[0]]
        hit = v > a.value if a.kind.endswith("ustu") else v < a.value
        if hit:
            msg = f"{a.symbol}: {a.kind} {a.value} (şu an {v})"; out.append(msg)
            if a.last_sent != r.Tarih:
                telegram("BIST alarm - " + msg); con.execute("UPDATE alerts SET last_sent=? WHERE id=?", (r.Tarih, a.id))
    con.commit(); con.close(); return out
