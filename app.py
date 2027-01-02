import streamlit as st, pandas as pd, numpy as np, plotly.graph_objects as go
from plotly.subplots import make_subplots
import engine as E
import yfinance as yf
import kalite as K
import sinyal as SG
import borsa as B
import importlib.util, glob, os
def _load_val():
    try:
        import valuation as m; return m
    except ImportError:
        pass
    marker = "def compute" + "_all"
    for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "*.py")):
        if os.path.basename(f) == "app.py": continue
        if marker in open(f, encoding="utf-8").read():
            spec = importlib.util.spec_from_file_location("valuation_mod", f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
    raise ImportError("Değerleme modülü bulunamadı")
VAL = _load_val()
import patterns as PTN
import kap_veri as KAPV
import radar as RD

st.set_page_config(page_title="BIST Analiz Merkezi", layout="wide", page_icon="📈")
import kilit as _KL
_KL.kur()

st.title("📈 BIST Analiz Merkezi")
st.caption("Gecikmeli gün sonu verisi (Yahoo Finance). Yatırım tavsiyesi değildir; skorlar aday daraltma aracıdır.")
import os as _os, gzip as _gz, shutil as _sh
_GZ = _os.path.join(E.BASE, "bist.db.gz")
if _os.path.exists(_GZ) and (not _os.path.exists(E.DB) or _os.path.getmtime(_GZ) > _os.path.getmtime(E.DB)):
    with _gz.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o: _sh.copyfileobj(_f, _o)
E.db().close()

if "auto" not in st.session_state:
    st.session_state.auto = True
    if E.needs_update(3) and not _os.path.exists(_GZ):
        bar = st.progress(0.0, "Veriler güncelleniyor. İlk açılış 10-15 dk sürebilir, ekranı açık tut...")
        E.update_prices(progress=lambda p, s: bar.progress(p, f"Fiyat: {s}"))
        E.update_fund(progress=lambda p, s: bar.progress(p, f"Temel: {s}"))
        bar.empty(); st.cache_data.clear()

if "qauto" not in st.session_state:
    st.session_state.qauto = True
    if False and K.needs_update(7):
        bar = st.progress(0.0, "Kalite ve nakit verileri alınıyor (3-6 dk)...")
        K.update_quality(progress=lambda p, s: bar.progress(p, f"Bilanço: {s}")); bar.empty(); st.cache_data.clear()

with st.sidebar:
    st.header("Veri")
    lu = E.last_update()
    st.caption("Son güncelleme: " + (pd.Timestamp(lu, unit="s", tz="UTC").tz_convert("Europe/Istanbul").strftime("%d.%m.%Y %H:%M") if lu else "yok"))
    st.caption("Veri hafta içi her gün 19:00'da otomatik güncellenir.")
    if st.button("🔄 Şimdi güncelle"):
        bar = st.progress(0.0, "Fiyatlar")
        n = E.update_prices(progress=lambda p, s: bar.progress(p, f"Fiyat: {s}"))
        E.update_fund(progress=lambda p, s: bar.progress(p, f"Temel: {s}"))
        st.cache_data.clear(); st.success(f"{n} hisse güncellendi")
    if st.button("🧬 Kalite verisini güncelle"):
        bar = st.progress(0.0, "Bilançolar")
        K.update_quality(progress=lambda p, s: bar.progress(p, f"Bilanço: {s}")); st.cache_data.clear(); st.success("Kalite verisi güncellendi")
    with st.expander("Telegram bildirimi (isteğe bağlı)"):
        c = E.load_cfg(); tk = st.text_input("Bot token", c.get("telegram_token", ""), type="password"); ci = st.text_input("Chat ID", c.get("telegram_chat_id", ""))
        if st.button("Kaydet"): E.save_cfg({"telegram_token": tk, "telegram_chat_id": ci}); st.success("Kaydedildi")
    touch = st.checkbox("Grafikte dokunarak yakınlaştırma", value=False)
    with st.expander("💰 Değerleme varsayımları"):
        st.caption("Aralık 2026: 10 yıllık tahvil ~%35-38, politika faizi %36, 24 ay sonrası enflasyon beklentisi ~%18 (TCMB anketi).")
        VP = dict(rf=st.number_input("Risksiz faiz % (10Y tahvil)", 5.0, 80.0, 36.0, 0.5), erp=st.number_input("Hisse risk primi %", 1.0, 20.0, 7.0, 0.5),
                  gt=st.number_input("Uzun vade nominal büyüme %", 5.0, 40.0, 18.0, 0.5), mos=st.number_input("İstenen güvenlik marjı %", 0.0, 60.0, 25.0, 5.0))

CFG = {"displayModeBar": False, "scrollZoom": False} if touch else {"staticPlot": True, "displayModeBar": False}

@st.cache_data(ttl=1800)
def get_scores(): return E.all_scores()
S = get_scores()
if S is None or S.empty or "Sektor" not in S.columns:
    st.warning("Veri tabanı boş görünüyor (son güncelleme: yok). Soldaki \"🔄 Şimdi güncelle\" düğmesine bas; ilk güncelleme 10-15 dakika sürebilir. Depoda bist.db.gz dosyası varsa Reboot app sonrası otomatik yüklenir.")
    st.stop()
if len(S) and "IslemHacmi" not in S.columns:
    st.cache_data.clear(); S = E.all_scores()
    if "IslemHacmi" not in S.columns:
        S["IslemHacmi"] = 1e9; st.warning("engine.py dosyası eski sürüm görünüyor. Güncel engine.py'yi GitHub'a yükle.")
@st.cache_data(ttl=1800)
def get_quality(): return K.load_all()
Q = get_quality()
QC = ["Kalite", "Kaynak", "Altman", "AltmanBolge", "Piotroski", "Beneish", "BeneishDurum", "Nakit", "NakitNeden", "CFO", "FCF", "BorcDeg", "FK", "PDDD", "Buyume", "KarBuyume", "EPS", "BVPS", "Shares", "Beta", "ROEraw", "Payout"] + SG.NEWC
if len(Q):
    S = S.drop(columns=[c for c in QC if c in S.columns])
    S = S.merge(Q[["Sembol"] + [c for c in QC if c in Q]], on="Sembol", how="left")
for c in QC:
    if c not in S: S[c] = np.nan
for c in ["Kalite", "Nakit"]: S[c] = S[c].fillna("Veri yok")
for c in ["EPS", "BVPS", "Shares", "Beta", "ROEraw", "Payout"]:
    if c not in S: S[c] = np.nan
@st.cache_data(ttl=1800)
def get_patterns(): return PTN.scan_all()
PT = get_patterns(); PS = PTN.summary(PT)
V = VAL.compute_all(S, VP)
S = S.merge(V.drop(columns=["Yontemler", "Notlar", "BuyumeVars"]), on="Sembol", how="left"); S = VAL.decide(S, PS)
for c in ["KararPuan", "VeriGuveni", "PatPuan", "IslemHacmi", "GuvenlikMarji"]:
    S[c] = pd.to_numeric(S[c], errors="coerce")
S["KararPuan"] = S["KararPuan"].fillna(S["Skor"])
S["VeriGuveni"] = S["VeriGuveni"].fillna(35.0)
S["Karar"] = np.select([S.KararPuan >= 70, S.KararPuan >= 58, S.KararPuan >= 45], ["Güçlü aday", "İzlemeye değer", "Nötr"], "Zayıf / kaçın")
for c_ in ["EPS", "BVPS", "Fiyat"]:
    if c_ in S: S[c_] = pd.to_numeric(S[c_], errors="coerce")
if "EPS" in S: S["FK"] = np.where(S.EPS > 0, S.Fiyat / S.EPS, np.nan)
if "BVPS" in S: S["PDDD"] = np.where(S.BVPS > 0, S.Fiyat / S.BVPS, np.nan)
S = SG.motor(S)
if S.empty:
    st.warning("Henüz veri yok. Soldaki menüden 'Şimdi güncelle'ye bas."); st.stop()

tabs = st.tabs(["🔎 Tarama", "📊 Hisse Analizi", "⚖️ Karşılaştırma", "🏭 Sektör", "💼 Portföy", "🔔 Alarm", "🧬 Kalite Matrisi", "💎 Fırsat Listesi", "🧭 Gelişmiş Tarayıcı", "📐 Formasyonlar", "💰 Makul Değer", "🧠 Karar Motoru", "⭐ Takip", "🎯 Sinyal Motoru", "🛰️ Teknik Radar"])

with tabs[0]:
    st.subheader(f"Veri tarihi: {S.Tarih.max()} · {len(S)} hisse")
    a1, a2, a3, a4 = st.columns(4)
    a1.metric("EMA200 üstü hisse", f"%{S.EMA200ustu.mean()*100:.0f}")
    a2.metric("Ortalama RSI", f"{S.RSI.mean():.0f}"); a3.metric("Güçlü aday sayısı", int((S.Karar == "Güçlü aday").sum())); a4.metric("Ortalama günlük değişim", f"%{S.Gunluk.mean():.2f}")
    with st.expander("🎛️ Filtreler", expanded=True):
        a, b = st.columns(2)
        sg = a.multiselect("Sinyal", ["Güçlü aday", "İzle", "Nötr", "Riskli", "Aşırı ısınmış"], default=[])
        sk = b.multiselect("Sektör", sorted(S.Sektor.unique()), default=[])
        skor = st.slider("Skor aralığı", 0, 100, (0, 100)); rs = st.slider("RSI aralığı", 0, 100, (0, 100))
        c1, c2, c3 = st.columns(3)
        e200 = c1.checkbox("Fiyat EMA200 üstünde"); hac = c2.checkbox("Hacim ortalamanın üstünde"); zr = c3.checkbox("52h zirveye %10 içinde")
        mh = st.slider("En az günlük işlem hacmi (milyon TL)", 0, 500, 5)
        g1 = st.slider("1 aylık getiri (%)", -50, 100, (-50, 100)); oy = st.slider("En az AL oyu (7 göstergeden)", 0, 7, 0)
        order = st.selectbox("Sırala", ["Skor", "Gunluk", "G1A", "G3A", "RSI", "SektorZ", "HacimOran", "OyAL"])
    v = S[(S.Skor.between(*skor)) & (S.RSI.between(*rs)) & (S.G1A.fillna(0).between(*g1)) & (S.OyAL >= oy) & (S.IslemHacmi.fillna(0) >= mh)]
    if sg: v = v[v.Sinyal.isin(sg)]
    if sk: v = v[v.Sektor.isin(sk)]
    if e200: v = v[v.EMA200ustu]
    if hac: v = v[v.HacimOran > 1]
    if zr: v = v[v.Zirve52 >= -10]
    st.write(f"**{len(v)}** hisse listeleniyor")
    cols = ["Sembol", "Sektor", "Fiyat", "Gunluk", "Skor", "Sinyal", "OyAL", "OySAT", "RSI", "G1H", "G1A", "G3A", "Zirve52", "HacimOran", "Destek", "Direnc", "SektorZ"]
    st.dataframe(v.sort_values(order, ascending=False)[cols], use_container_width=True, hide_index=True)

with tabs[1]:
    s = st.selectbox("Hisse", S.Sembol, key="d"); r = S[S.Sembol == s].iloc[0]; f = E.get_fund(s)
    a, b, c3, d4, e5 = st.columns(5); a.metric("Fiyat", r.Fiyat, f"{r.Gunluk}%"); b.metric("Skor", r.Skor); c3.metric("Sinyal", r.Sinyal)
    d4.metric("Sektör z", r.SektorZ); e5.metric("AL/SAT oyu", f"{r.OyAL}/{r.OySAT}")
    if r.Kalite == "Veri yok" and st.button("🧬 Bu hissenin temel ve bilanço verisini çek"):
        with st.spinner("Veri alınıyor..."):
            E.update_fund([s], force=True); K.update_quality([s])
        st.cache_data.clear(); st.rerun()
    import grafik as GR
    o1, o2 = st.columns([1, 2])
    per = o1.selectbox("Dönem", ["3 ay", "6 ay", "1 yıl", "2 yıl"], index=1)
    ind = o2.multiselect("Göstergeler", GR.SECENEKLER, default=GR.VARSAYILAN)
    full = E.indicators(E.prices(s)); n = {"3 ay": 63, "6 ay": 126, "1 yıl": 250, "2 yıl": 500}[per]
    try:
        st.plotly_chart(GR.ciz_hisse(full, s, n, ind), use_container_width=True, config=GR.config(touch))
        st.caption("Bollinger: mavi bant 20 günlük ortalamanın ±2 standart sapmasıdır; fiyat üst banda yakınsa aşırı alım, alt banda yakınsa aşırı satım göstergesi olabilir. "
                   "Fibonacci: seçili dönemin en düşük ve en yüksek noktasına göre otomatik çizilir; sarı alan 0,382-0,618 düzeltme bölgesidir.")
        try:
            GR.panel(s)
        except Exception as ex_:
            st.caption(f"Sinyal özeti hazırlanamadı: {ex_}")
    except Exception as ex:
        st.caption(f"Grafik çizilemedi: {ex}")
    st.markdown("#### Gösterge oylaması")
    st.dataframe(pd.DataFrame(E.votes(full), columns=["Gösterge", "Eğilim"]), hide_index=True, use_container_width=True)
    st.markdown("#### Detaylı analiz yorumu")
    st.markdown("#### 📝 AI Analiz Raporu")
    nar = E.narrative(s, r.to_dict(), full, f)
    for h, t in nar[:-1]: st.markdown(f"**{h}**  \n{t}")
    st.markdown(f"**Kalite ve nakit riski**  \n{K.quality_text(s, r)}")
    if r.Nakit == "Kırmızı": st.error(f"🔴 Nakit riski: {r.NakitNeden}")
    elif r.Nakit == "Sarı": st.warning(f"🟡 Nakit riski: {r.NakitNeden}")
    elif r.Nakit == "Yeşil": st.success("🟢 Nakit akışı temiz.")
    st.caption(nar[-1][1])
    rows, kaz, kis, kay = K.why_score(r, full)
    st.markdown(f"#### ❓ Neden bu skor? ({r.Skor}/100)")
    st.markdown("**Puan kazandıran:** " + ("; ".join(kaz) or "yok")); st.markdown("**Kısmen puan alan:** " + ("; ".join(kis) or "yok")); st.markdown("**Puan alamayan:** " + ("; ".join(kay) or "yok"))
    st.bar_chart(pd.Series({"Trend/25": r.Trend, "Momentum/20": r.Momentum, "Yapı/15": r.Yapi, "Likidite/10": r.Likidite, "Temel/30": r.Temel}))

with tabs[2]:
    pick = st.multiselect("Hisseler (2-5)", S.Sembol, default=list(S.sort_values("Skor", ascending=False).Sembol[:2]), max_selections=5)
    if pick:
        fig = go.Figure()
        for s in pick:
            d = E.prices(s).close.tail(250); fig.add_scatter(x=d.index, y=d / d.iloc[0] * 100, name=s)
        fig.update_layout(title="Son 1 yıl (100 bazlı)", height=420, dragmode=False); st.plotly_chart(fig, use_container_width=True, config=CFG)
        st.dataframe(S[S.Sembol.isin(pick)].set_index("Sembol")[["Sektor", "Skor", "Trend", "Momentum", "Yapi", "Likidite", "Temel", "RSI", "G1A", "G3A", "G1Y", "Zirve52", "SektorZ", "Sinyal"]].T, use_container_width=True)

with tabs[3]:
    g = S.groupby("Sektor").agg(Hisse=("Sembol", "count"), OrtSkor=("Skor", "mean"), OrtRSI=("RSI", "mean"), G1H=("G1H", "mean"), G1A=("G1A", "mean"), G3A=("G3A", "mean"), GucluAday=("Sinyal", lambda x: (x == "Güçlü aday").sum())).round(1).sort_values("OrtSkor", ascending=False)
    st.dataframe(g, use_container_width=True); st.bar_chart(g.OrtSkor)
    sec = st.selectbox("Sektör detayı", g.index); q = S[S.Sektor == sec]
    st.dataframe(q.sort_values("Skor", ascending=False)[["Sembol", "Fiyat", "Gunluk", "Skor", "Sinyal", "RSI", "G1A", "SektorZ"]], hide_index=True, use_container_width=True)
    st.write(f"**{sec}** ortalama skor {q.Skor.mean():.1f}; en güçlü: {q.sort_values('Skor').Sembol.iloc[-1]}, en zayıf: {q.sort_values('Skor').Sembol.iloc[0]}.")

with tabs[4]:
    con = E.db()
    with st.form("pf"):
        c1, c2, c3 = st.columns(3); sy = c1.selectbox("Hisse", S.Sembol, key="pf"); q = c2.number_input("Adet", 1.0, step=1.0); co = c3.number_input("Maliyet", 0.01, step=0.1)
        if st.form_submit_button("Ekle"): con.execute("INSERT INTO portfolio(symbol,qty,cost) VALUES(?,?,?)", (sy, q, co)); con.commit()
    p = pd.read_sql("SELECT * FROM portfolio", con)
    if len(p):
        p = p.merge(S[["Sembol", "Fiyat", "Skor", "Sinyal", "Sektor", "Destek"]], left_on="symbol", right_on="Sembol")
        p["Deger"] = p.qty * p.Fiyat; p["KarZarar"] = p.qty * (p.Fiyat - p.cost); p["KZ%"] = (p.Fiyat / p.cost - 1) * 100; p["Agirlik%"] = p.Deger / p.Deger.sum() * 100
        st.dataframe(p[["id", "symbol", "qty", "cost", "Fiyat", "Deger", "KarZarar", "KZ%", "Agirlik%", "Skor", "Sinyal", "Destek"]].round(2), hide_index=True, use_container_width=True)
        a, b, c3 = st.columns(3); a.metric("Toplam değer", f"{p.Deger.sum():,.0f} TL", f"{p.KarZarar.sum():,.0f} TL"); b.metric("Ağırlıklı skor", f"{(p.Skor * p.Deger).sum() / p.Deger.sum():.1f}")
        c3.metric("En büyük pozisyon", f"%{p['Agirlik%'].max():.0f}")
        for _, x in p[p.Sinyal.isin(["Riskli", "Aşırı ısınmış"])].iterrows(): st.warning(f"{x.symbol}: sinyal '{x.Sinyal}'. Yakın destek: {x.Destek}")
        st.bar_chart(p.groupby("Sektor").Deger.sum())
        rid = st.number_input("Silinecek kayıt id", 0, step=1)
        if st.button("Sil"): con.execute("DELETE FROM portfolio WHERE id=?", (rid,)); con.commit(); st.rerun()
    con.close()

with tabs[5]:
    con = E.db()
    with st.form("al"):
        c1, c2, c3 = st.columns(3); sy = c1.selectbox("Hisse", S.Sembol, key="al"); kd = c2.selectbox("Koşul", ["Fiyat ustu", "Fiyat alti", "Skor ustu", "Skor alti", "RSI ustu", "RSI alti"]); v = c3.number_input("Değer", 0.0)
        if st.form_submit_button("Alarm kur"): con.execute("INSERT INTO alerts(symbol,kind,value) VALUES(?,?,?)", (sy, kd, v)); con.commit()
    hits = E.check_alerts(S)
    for h in hits: st.warning("🔔 " + h)
    if not hits: st.success("Tetiklenen alarm yok")
    st.dataframe(pd.read_sql("SELECT id,symbol,kind,value FROM alerts WHERE active=1", con), hide_index=True)
    rid = st.number_input("Silinecek alarm id", 0, step=1, key="ra")
    if st.button("Alarmı sil"): con.execute("DELETE FROM alerts WHERE id=?", (rid,)); con.commit(); st.rerun()
    con.close()

with tabs[6]:
    st.subheader("Kalite Matrisi: Altman + Piotroski + Beneish")
    st.caption("Altman Z'' iflas riski, Piotroski F (0-9) mali güç, Beneish M manipülasyon riski. Bankalar ve aracı kurumlar için uygulanmaz.")
    kf = st.multiselect("Kalite etiketi", ["Yüksek kalite", "Orta kalite", "Zayıf kalite", "Uygulanamaz (finansal)", "Veri yok"], default=[])
    m = S if not kf else S[S.Kalite.isin(kf)]
    st.dataframe(m.sort_values("Piotroski", ascending=False)[["Sembol", "Sektor", "Kalite", "Altman", "AltmanBolge", "Piotroski", "Beneish", "BeneishDurum", "Nakit", "Skor"]], hide_index=True, use_container_width=True)
    st.caption("Veri yok görünüyorsa sol menüden 'Kalite verisini güncelle'ye bas; Yahoo bazı şirketlerin bilançosunu vermeyebilir.")

with tabs[7]:
    st.subheader("Fırsat Listesi: ucuz + güçlü büyüme + temiz nakit")
    c1, c2, c3 = st.columns(3)
    fkmax = c1.slider("En yüksek F/K", 1, 40, 12); bmin = c2.slider("En düşük gelir büyümesi (%)", 0, 150, 30); pdmax = c3.slider("En yüksek PD/DD", 0.5, 10.0, 3.0)
    nkf = st.multiselect("Nakit riski", ["Yeşil", "Sarı", "Kırmızı", "Veri yok", "Uygulanamaz"], default=["Yeşil", "Sarı", "Uygulanamaz"], key="nkf")
    st.caption(f"Veri durumu · F/K olan: {int(S.FK.notna().sum())} · PD/DD olan: {int(S.PDDD.notna().sum())} · büyüme verisi olan: {int(S.Buyume.notna().sum())} · nakit: " + ", ".join(f"{k}: {v}" for k, v in S.Nakit.value_counts().items()))
    if st.button("🔄 Kalite ve büyüme verisini şimdi güncelle (birkaç dk sürer)"):
        bar_ = st.progress(0.0, "Başlıyor...")
        K.update_quality(progress=lambda p, s: bar_.progress(p, f"Bilanço: {s}")); bar_.empty(); st.cache_data.clear(); st.success("Güncellendi, sayfa yenileniyor"); st.rerun()
    if st.button("🔧 Büyüme testi (THYAO, ASELS, EREGL)"):
        for s_ in ["THYAO", "ASELS", "EREGL"]:
            try:
                t_ = yf.Ticker(s_ + ".IS"); f_ = t_.financials
                st.write(s_, "gelir tablosu:", getattr(f_, "shape", None), "· sonuç:", {k: (None if v is None or (isinstance(v, float) and v != v) else round(float(v), 3)) for k, v in K.compute(E.sector_of(s_), t_.balance_sheet, f_, t_.cashflow, t_.info or {}).items() if k in ("Buyume", "KarBuyume", "FK", "PDDD")})
            except Exception as ex_: st.error(f"{s_}: {type(ex_).__name__}: {str(ex_)[:200]}")
    o = S[(S.FK > 0) & (S.FK <= fkmax) & (S.PDDD <= pdmax) & ((S.Buyume * 100 >= bmin) | ((bmin == 0) & S.Buyume.isna())) & (S.Nakit.isin(nkf))]
    st.write(f"**{len(o)}** hisse filtreyi geçti")
    if len(o): st.dataframe(o.sort_values("Skor", ascending=False)[["Sembol", "Sektor", "Fiyat", "Skor", "Sinyal", "FK", "PDDD", "Buyume", "Kalite", "Nakit"]], hide_index=True, use_container_width=True)
    else: st.info("Filtreyi geçen hisse yok. F/K sınırını artır veya büyüme eşiğini düşür.")
    st.caption("Türkiye'de enflasyon yüksek olduğundan nominal büyüme tek başına güçlü sayılmaz; eşiği buna göre ayarla.")

with tabs[8]:
    st.subheader("Gelişmiş Tarayıcı")
    a1, a2 = st.columns(2)
    sk2 = a1.multiselect("Sektör", sorted(S.Sektor.unique()), key="sk2"); nk = a2.multiselect("Nakit riski", ["Yeşil", "Sarı", "Kırmızı", "Veri yok", "Uygulanamaz"], default=["Yeşil", "Uygulanamaz"])
    sc2 = st.slider("Minimum skor", 0, 100, 55, key="sc2"); kq = st.multiselect("Kalite", ["Yüksek kalite", "Orta kalite", "Zayıf kalite"], key="kq")
    t = S[(S.Skor >= sc2)]
    if sk2: t = t[t.Sektor.isin(sk2)]
    if nk: t = t[t.Nakit.isin(nk)]
    if kq: t = t[t.Kalite.isin(kq)]
    st.write(f"**{len(t)}** sonuç")
    st.dataframe(t.sort_values("Skor", ascending=False)[["Sembol", "Sektor", "Fiyat", "Skor", "Sinyal", "Kalite", "Nakit", "RSI", "G1A", "SektorZ"]], hide_index=True, use_container_width=True)

with tabs[9]:
    st.subheader("Formasyon Tarayıcı")
    st.caption("Kural tabanlı geometrik tespit: yaklaşıktır, kesin değildir. Hedef ve iptal seviyeleri referanstır.")
    c1, c2, c3 = st.columns(3)
    fm = c1.multiselect("Formasyon", sorted(PT.Formasyon.unique()) if len(PT) else []); yn = c2.multiselect("Yön", ["Yükseliş", "Düşüş", "Nötr"], default=["Yükseliş"])
    du = c3.multiselect("Durum", ["Kırılım", "Kırılıma yakın", "Oluşuyor"], default=["Kırılım", "Kırılıma yakın"])
    g1, g2 = st.columns(2); mg = g1.slider("En az güven", 0, 95, 55); mh2 = g2.slider("En az işlem hacmi (milyon TL)", 0, 500, 5, key="mh2")
    T = PT.merge(S[["Sembol", "Sektor", "Skor", "Sinyal", "IslemHacmi", "Karar"]], on="Sembol", how="left") if len(PT) else PT
    if len(T):
        if fm: T = T[T.Formasyon.isin(fm)]
        if yn: T = T[T.Yon.isin(yn)]
        if du: T = T[T.Durum.isin(du)]
        T = T[(T.Guven >= mg) & (T.IslemHacmi.fillna(0) >= mh2)].sort_values("Guven", ascending=False)
        st.write(f"**{len(T)}** formasyon")
        st.dataframe(T[["Sembol", "Sektor", "Formasyon", "Yon", "Durum", "Guven", "Fiyat", "Seviye", "Hedef", "Iptal", "Skor", "Karar"]], hide_index=True, use_container_width=True)
        st.dataframe(PT.groupby(["Formasyon", "Yon"]).size().rename("Adet").reset_index().sort_values("Adet", ascending=False), hide_index=True, use_container_width=True)
    else: st.info("Formasyon bulunamadı veya veri yok.")

with tabs[10]:
    st.subheader("Makul Değer Listesi")
    st.caption("DCF, PD/DD-ROE, sektör F/K ve Graham yöntemlerinin ağırlıklı ortalaması. Varsayımlar sol menüde. Enflasyon muhasebesi sonuçları bozabilir.")
    st.caption(f"Değerleme hesaplanan: {int((S.DegerEtiket != 'Veri yok').sum())} / {len(S)} hisse · EPS verisi olan: {int(S.EPS.notna().sum())} · kalite verisi olan: {int((S.Kalite != 'Veri yok').sum())}")
    if st.button("🔧 Yahoo bağlantı testi (AKBNK)"):
        try:
            t = yf.Ticker("AKBNK.IS"); inf = t.info or {}
            st.write(f"info alan sayısı: {len(inf)} · EPS: {inf.get('trailingEps')} · defter değeri: {inf.get('bookValue')} · sektör: {inf.get('sector')}")
            st.write(f"bilanço tablosu boyutu: {getattr(t.balance_sheet, 'shape', None)} · nakit akışı: {getattr(t.cashflow, 'shape', None)}")
        except Exception as ex: st.error(f"Hata: {type(ex).__name__}: {str(ex)[:300]}")
    d1, d2 = st.columns(2); et = d1.multiselect("Değer etiketi", ["Ucuz", "Makul", "Pahalı", "Veri yok"], default=["Ucuz"]); gv = d2.multiselect("Güven", ["Yüksek", "Orta", "Düşük"], default=["Yüksek", "Orta"])
    ms = st.slider("En az işlem hacmi (milyon TL)", 0, 500, 10, key="mh3")
    m = S[S.DegerEtiket.isin(et) & S.DegerGuven.isin(gv) & (S.IslemHacmi.fillna(0) >= ms)].sort_values("GuvenlikMarji", ascending=False)
    st.write(f"**{len(m)}** hisse")
    st.dataframe(m[["Sembol", "Sektor", "Fiyat", "MakulDeger", "Hedef12A", "GuvenlikMarji", "DegerEtiket", "DegerGuven", "YontemSay", "Kalite", "Nakit", "Skor"]], hide_index=True, use_container_width=True)

with tabs[11]:
    st.subheader("Karar Motoru")
    st.caption("Karar puanı = teknik skor %35 + kalite %20 + değerleme %20 + nakit riski %15 + formasyon %10. Verisi olmayan bileşen hesaba katılmaz; 'Veri güveni' ne kadarının gerçek veriye dayandığını gösterir.")
    st.caption(f"Toplam {len(S)} hisse · karar puanı dağılımı: " + ", ".join(f"{k}: {v}" for k, v in S.Karar.value_counts().items()) + f" · en yüksek puan {S.KararPuan.max():.1f}")
    e1, e2 = st.columns(2); kr = e1.multiselect("Karar", ["Güçlü aday", "İzlemeye değer", "Nötr", "Zayıf / kaçın"], default=["Güçlü aday"]); vg = e2.slider("En az veri güveni %", 0, 100, 60)
    mk = st.slider("En az işlem hacmi (milyon TL)", 0, 500, 10, key="mh4")
    K2 = S[S.Karar.isin(kr) & (S.VeriGuveni >= vg) & (S.IslemHacmi.fillna(0) >= mk)].sort_values("KararPuan", ascending=False)
    st.write(f"**{len(K2)}** hisse")
    st.dataframe(K2[["Sembol", "Sektor", "Fiyat", "KararPuan", "Karar", "VeriGuveni", "Skor", "Kalite", "Nakit", "GuvenlikMarji", "PatPuan"]], hide_index=True, use_container_width=True)

with tabs[12]:
    st.subheader("Takip listesi")
    con = E.db(); con.execute("CREATE TABLE IF NOT EXISTS watch(symbol TEXT PRIMARY KEY)")
    cur = [x[0] for x in con.execute("SELECT symbol FROM watch").fetchall()]
    sel = st.multiselect("Takip ettiğin hisseler", list(S.Sembol), default=[x for x in cur if x in set(S.Sembol)])
    if st.button("Kaydet", key="wsave"):
        con.execute("DELETE FROM watch"); con.executemany("INSERT INTO watch VALUES(?)", [(x,) for x in sel]); con.commit(); st.success("Kaydedildi")
    con.close()
    if sel: st.dataframe(S[S.Sembol.isin(sel)][["Sembol", "Fiyat", "Gunluk", "Skor", "Sinyal", "Karar", "KararPuan", "MakulDeger", "GuvenlikMarji", "RSI", "Destek", "Direnc"]], hide_index=True, use_container_width=True)

with tabs[13]:
    st.subheader("Sinyal Motoru: AL / TUT / SAT + ucuz / pahalı")
    st.caption("Puan = teknik %30 + değerleme %25 + kalite %20 + büyüme %10 + risk %15. Verisi olmayan bileşen hesaba katılmaz. Aday daraltma aracıdır, yatırım tavsiyesi değildir.")
    g1, g2 = st.columns(2)
    sg = g1.multiselect("Sinyal", ["GÜÇLÜ AL", "AL", "TUT", "AZALT", "SAT", "Veri yok"], default=["GÜÇLÜ AL", "AL"], key="sg")
    dg_ = g2.multiselect("Değerleme", ["Ucuz", "Makul", "Pahalı", "Veri yok"], default=["Ucuz", "Makul", "Pahalı", "Veri yok"], key="dg_")
    g3, g4, g5 = st.columns(3)
    vgm = g3.slider("En az veri güveni %", 0, 100, 0, key="vgm"); hm = g4.slider("En az işlem hacmi (milyon TL)", 0, 500, 0, key="hm"); sec_ = g5.multiselect("Sektör", sorted(S.Sektor.unique()), key="sec_")
    X = S[S.MotorSinyal.isin(sg) & S.DegerlemeEtiket.isin(dg_) & (S.VeriGuveni.fillna(0) >= vgm) & (S.IslemHacmi.fillna(0) >= hm)]
    if sec_: X = X[X.Sektor.isin(sec_)]
    st.write(f"**{len(X)}** hisse · tüm hisselerde dağılım: " + ", ".join(f"{k}: {v}" for k, v in S.MotorSinyal.value_counts().items()))
    cols = ["Sembol", "Sektor", "Fiyat", "MotorSinyal", "SinyalPuan", "DegerlemeEtiket", "TeknikPuan", "DegerPuan", "KalitePuan", "BuyumePuan", "RiskPuan", "VeriGuveni", "Gerekce"]
    if len(X): st.dataframe(X.sort_values("SinyalPuan", ascending=False)[cols], hide_index=True, use_container_width=True)
    st.markdown("#### Hisse kartı: tüm çarpan ve göstergeler")
    pick = st.selectbox("Hisse", list(S.Sembol), key="skart")
    r = S[S.Sembol == pick].iloc[0]
    def fm(v, n=2, pct=False):
        try:
            if v is None or pd.isna(v): return "—"
            return f"%{v*100:.{n}f}" if pct else f"{v:,.{n}f}"
        except Exception: return str(v)
    st.markdown(f"**{pick}** · sinyal **{r.MotorSinyal}** · puan {fm(r.SinyalPuan,1)} · değerleme **{r.DegerlemeEtiket}** · makul değer {fm(r.get('MakulDeger'))} (güvenlik marjı %{fm(r.get('GuvenlikMarji'),1)})")
    st.caption(r.Gerekce)
    def num(v):
        try:
            return None if v is None or pd.isna(v) else float(v)
        except Exception:
            return None

    def satir(lab, val, durum, aciklama):
        renk = {"iyi": "#16a34a", "kotu": "#dc2626", "orta": "#d97706", "bilgi": "#6b7280"}[durum]
        ikon = {"iyi": "🟢 Olumlu", "kotu": "🔴 Olumsuz", "orta": "🟡 Orta", "bilgi": "⚪ Bilgi"}[durum]
        st.markdown(f"**{lab}:** {val} — <span style='color:{renk};font-weight:600'>{ikon}</span> · {aciklama}", unsafe_allow_html=True)

    def derece(v, iyi, kotu, ters=False):
        if v is None:
            return "bilgi"
        if ters:
            return "iyi" if v <= iyi else ("kotu" if v >= kotu else "orta")
        return "iyi" if v >= iyi else ("kotu" if v <= kotu else "orta")

    st.markdown("#### Sade özet: bu hisse nasıl?")
    st.caption("Her satırda veri, renkli yorum ve neden yazıyor. Eşikler sektöre göre değişebilir; banka ve holdinglerde bazı oranlar farklı okunur.")

    st.markdown("**Şirket pahalı mı, ucuz mu?**")
    fk = num(r.FK)
    satir("F/K (fiyat / kâr)", fm(fk, 1), "iyi" if fk is not None and 0 < fk < 10 else ("kotu" if fk is not None and (fk <= 0 or fk > 20) else "orta"),
          "Kazançının kaç katı fiyatlandığı. 10'un altı ucuz sayılır; 0 veya negatifse şirket zarar ediyor demektir." if fk is not None and fk > 0 else "Şirket zararda ya da veri yok; F/K bu durumda anlamlı değil.")
    pddd = num(r.PDDD)
    satir("PD/DD (piyasa / defter değeri)", fm(pddd), "iyi" if pddd is not None and 0 < pddd < 1 else ("kotu" if pddd is not None and pddd > 3 else "orta"),
          "Şirketin özkaynağına göre fiyatı. 1'in altı defter değerinin altında, yani iskontolu işlem görüyor.")
    fds = num(r.FDSatis)
    satir("FD/Satış (borç dahil satış çarpanı)", fm(fds), "bilgi" if fds is not None and fds < 0 else ("iyi" if fds is not None and fds < 1 else "orta"),
          "Satışlarının kaç katı. Negatif çıkması veri veya bilanço yapısı kaynaklı olabilir, tek başına yorumlamayın.")
    tmp = num(r.TemettuVerim)
    satir("Temettü verimi", fm(tmp, 1, True) if tmp is not None else "—", "iyi" if tmp is not None and tmp >= 0.03 else ("orta" if tmp is not None and tmp > 0 else "bilgi"),
          "Kârın ne kadarını nakit olarak dağıttığı. Yüksek verim düzenli gelir demek; sıfırsa kâr dağıtılmıyor.")

    st.markdown("**Şirket kâr ediyor mu?**")
    roe = num(r.ROEraw)
    satir("ROE (özkaynak kârlılığı)", fm(roe, 1, True), derece(roe, 15, 0), "Özkaynağın yıllık getirisi. %15 üstü güçlü, negatifse zarar var.")
    nm = num(r.NetMarj)
    satir("Net marj", fm(nm, 1, True), derece(nm, 5, 0), "Her 100 TL satıştan kalan net kâr. Negatifse satışlar zararla yapılıyor.")
    gb = num(r.Buyume)
    satir("Gelir büyümesi", fm(gb, 1, True), derece(gb, 10, 0), "Satışların yıllık değişimi. Negatifse küçülüyor.")
    kb = num(r.KarBuyume)
    satir("Kâr büyümesi", fm(kb, 1, True), derece(kb, 20, 0), "Kârın yıllık değişimi. Çok yüksek çıkarsa geçen yılın düşük kârından kaynaklanan baz etkisi olabilir.")

    st.markdown("**Borcu ödeyebilir mi?**")
    nd = num(r.NetBorcFAVOK)
    satir("Net borç / FAVÖK", fm(nd, 1), "iyi" if nd is not None and nd < 2 else ("kotu" if nd is not None and nd > 4 else "orta"),
          "Borcu kaç yıllık kârla kapatabildiği. 2'nin altı rahat, 4'ün üstü riskli.")
    co = num(r.CariOran)
    satir("Cari oran", fm(co), derece(co, 1.5, 1.0), "Kısa vadeli borcun dönen varlıkla karşılanması. 1'in altı ödeme sıkışıklığı riski.")
    st.markdown(f"**Nakit riski:** {r.Nakit} — " + ("<span style='color:#16a34a;font-weight:600'>🟢 Olumlu</span> · Kısa vadede nakit sıkıntısı sinyali yok." if str(r.Nakit).lower().startswith("yeşil") else "<span style='color:#dc2626;font-weight:600'>🔴 Olumsuz</span> · Nakit tarafında dikkat gerekiyor."), unsafe_allow_html=True)
    pio = num(r.Piotroski)
    satir("Piotroski", fm(pio, 0), "iyi" if pio is not None and pio >= 7 else ("kotu" if pio is not None and pio <= 3 else "orta"), "0-9 arası finansal sağlık puanı. 7 üstü güçlü.")
    alt = num(r.Altman)
    satir("Altman (iflas riski)", fm(alt), "iyi" if alt is not None and alt > 2.6 else ("kotu" if alt is not None and alt < 1.8 else "orta"), "2.6 üstü güvenli bölge, 1.8 altı iflas riski yüksek.")

    st.markdown("**Grafik ve piyasa davranışı**")
    rsi = num(r.RSI)
    satir("RSI", fm(rsi, 0), "kotu" if rsi is not None and rsi > 70 else ("orta" if rsi is not None else "bilgi"), "70 üstü aşırı alım, düzeltme riski. 30 altı aşırı satım, tepki gelebilir.")
    atr = num(r.ATRyuzde)
    satir("Günlük oynaklık (ATR %)", fm(atr), "kotu" if atr is not None and atr > 5 else "orta", "Günlük ortalama fiyat salınımı. %5 üstü sert hareket demek, zarar kes geniş tutulmalı.")
    hc = num(r.IslemHacmi)
    satir("İşlem hacmi (mn TL)", fm(hc, 0), "iyi" if hc is not None and hc >= 20 else ("kotu" if hc is not None and hc < 5 else "orta"), "Günlük alım satım tutarı. Çok düşükse alıp satmak zorlaşır.")
    sk = num(r.Skor)
    satir("Teknik skor", fm(sk, 0), derece(sk, 60, 40), "Trend, momentum ve hacmin bileşik puanı. 60 üstü güçlü teknik görünüm.")
    st.caption(r.Gerekce)

    card = [
        ("Değerleme", [("F/K", fm(r.FK, 1)), ("PD/DD", fm(r.PDDD)), ("PEG", fm(r.PEG)), ("FD/FAVÖK", fm(r.FDFAVOK, 1)), ("FD/Satış", fm(r.FDSatis)), ("PD/Satış", fm(r.PDSatis)), ("Temettü verimi", fm(r.TemettuVerim)), ("HBK (EPS)", fm(r.EPS)), ("Defter değeri/hisse", fm(r.BVPS)), ("Piyasa değeri (mn TL)", fm(r.PiyasaDeg / 1e6 if pd.notna(r.PiyasaDeg) else np.nan, 0))]),
        ("Kârlılık ve büyüme", [("ROE", fm(r.ROEraw, 1, True)), ("ROA", fm(r.ROA, 1, True)), ("ROIC", fm(r.ROIC, 1, True)), ("Brüt marj", fm(r.BrutMarj, 1, True)), ("Faaliyet marjı", fm(r.FaalMarj, 1, True)), ("Net marj", fm(r.NetMarj, 1, True)), ("Gelir büyümesi", fm(r.Buyume, 1, True)), ("Kâr büyümesi", fm(r.KarBuyume, 1, True))]),
        ("Borç ve nakit", [("Net borç/FAVÖK", fm(r.NetBorcFAVOK, 1)), ("Faiz karşılama", fm(r.FaizKarsilama, 1)), ("Cari oran", fm(r.CariOran)), ("Hızlı oran", fm(r.HizliOran)), ("Borç/özkaynak", fm(r.BorcOzkaynak, 0)), ("Nakit riski", str(r.Nakit)), ("Altman", fm(r.Altman)), ("Piotroski", fm(r.Piotroski, 0)), ("Beneish", fm(r.Beneish))]),
        ("Teknik", [("Skor", fm(r.Skor, 0)), ("RSI", fm(r.RSI, 0)), ("ADX", fm(r.ADX, 0)), ("ATR %", fm(r.ATRyuzde)), ("Hacim oranı", fm(r.get("HacimOran"))), ("Beta", fm(r.Beta)), ("İşlem hacmi (mn TL)", fm(r.IslemHacmi, 0)), ("Sistem sinyali", str(r.Sinyal))]),
    ]
    with st.expander("Tüm çarpan ve göstergeler (ayrıntılı tablo)"):
        for ttl, items in card:
            st.markdown(f"**{ttl}**"); cs = st.columns(4)
            for n_, (lab, val) in enumerate(items): cs[n_ % 4].metric(lab, val)
    ok_, rk_, stop_ = SG.thesis(r)
    st.markdown("**Hisse tezi (kurallara dayalı)**")
    st.markdown("İlgi çekici yönler: " + ("; ".join(ok_) if ok_ else "belirgin yok") + ".")
    st.markdown("Riskler: " + ("; ".join(rk_) if rk_ else "belirgin yok") + ".")
    if pd.notna(stop_): st.markdown(f"Geçersizlik: {stop_:.2f} TL altında kapanış (2 ATR) fikri zayıflatır.")
    st.caption(f"Veri kalitesi: %{fm(r.VeriKalite, 0)} (temel alanların doluluğu) · Bilanço kaynağı: {r.get('Kaynak', '—') if pd.notna(r.get('Kaynak', np.nan)) else '—'}")
    b1, b2 = st.columns(2)
    if b1.button("📣 Analist hedefi ve ortaklık yapısı", key="anl"):
        try:
            res_ = B.analyst(pick)
            tg = res_.get("analyst_price_targets") or {}
            if isinstance(tg, dict) and tg.get("mean"):
                cur = num(tg.get("current")) or num(r.Fiyat)
                ort, alt, ust, med_ = num(tg.get("mean")), num(tg.get("low")), num(tg.get("high")), num(tg.get("median"))
                fark = (ort / cur - 1) * 100 if cur and not np.isnan(ort) else np.nan
                st.markdown("**Analist hedefleri**")
                cc = st.columns(4)
                cc[0].metric("Ortalama hedef", f"{ort:,.2f} ₺" if not np.isnan(ort) else "-")
                cc[1].metric("En düşük", f"{alt:,.2f} ₺" if not np.isnan(alt) else "-")
                cc[2].metric("En yüksek", f"{ust:,.2f} ₺" if not np.isnan(ust) else "-")
                cc[3].metric("Analist sayısı", f"{int(num(tg.get('numberOfAnalysts')) or 0)}")
                if not np.isnan(fark):
                    rk_ = "iyi" if fark > 0 else "kotu"
                    lab = "yukarı potansiyel" if fark > 0 else "aşağı risk"
                    satir("Ortalama hedefe göre", f"%{fark:+.1f}", rk_, f"Fiyat {cur:,.2f} ₺; analistlerin ortalama hedefi {ort:,.2f} ₺. Bu, {lab} demek. Hedefler geçmişe bakar, garanti değildir.")
                st.caption("Bu hedefler aracı kurum analistlerinin görüşüdür; yatırım tavsiyesi değildir.")
            rs = res_.get("recommendations_summary") or {}
            if isinstance(rs, dict) and any(rs.get(k) for k in ["strongBuy", "buy", "hold", "sell", "strongSell"]):
                st.markdown("**Analist önerileri**")
                adl = [("strongBuy", "Güçlü al", "#16a34a"), ("buy", "Al", "#22c55e"), ("hold", "Tut", "#d97706"), ("sell", "Sat", "#f97316"), ("strongSell", "Güçlü sat", "#dc2626")]
                top = sum(int(rs.get(k) or 0) for k, _, _ in adl)
                h = []
                for k, ad_, rk2 in adl:
                    sn = int(rs.get(k) or 0)
                    if sn > 0:
                        h.append(f"<span style='background:{rk2};color:#fff;padding:3px 10px;border-radius:6px;margin-right:6px;font-weight:600'>{ad_}: {sn}</span>")
                st.markdown("".join(h) if h else "Öneri yok.", unsafe_allow_html=True)
                if top:
                    st.caption(f"Toplam {top} analist. Çoğunluk " + ("al yönünde." if int(rs.get('buy') or 0) + int(rs.get('strongBuy') or 0) > top / 2 else "temkinli."))
            mh = res_.get("major_holders") or {}
            st.markdown("**Ortaklık yapısı**")
            rows_ = []
            if isinstance(mh, dict) and "Percentage" in mh:
                rows_ = [(k_, num(v_)) for k_, v_ in mh["Percentage"].items()]
            elif isinstance(mh, dict):
                rows_ = [(k_, num(v_)) for k_, v_ in mh.items()]
            rows_ = [(k_, v_) for k_, v_ in rows_ if v_ is not None and not np.isnan(v_)]
            if rows_:
                if max(v_ for _, v_ in rows_) <= 1:
                    rows_ = [(k_, v_ * 100) for k_, v_ in rows_]
                rows_ = sorted(rows_, key=lambda x: -x[1])
                for k_, v_ in rows_:
                    st.markdown(f"<div style='display:flex;justify-content:space-between;background:#f3f4f6;border-radius:6px;padding:5px 10px;margin:3px 0'><span>{k_}</span><b>%{v_:.2f}</b></div>", unsafe_allow_html=True)
                if rows_[0][1] >= 50:
                    st.caption(f"Şirketin yarısından fazlası tek ortakta (%{rows_[0][1]:.1f}). Bu, kararların tek elde olduğu anlamına gelebilir; küçük yatırımcı için yönetim riski sayılır.")
                else:
                    st.caption("Ortaklık dağılmış görünüyor; tek bir ortak şirketi doğrudan kontrol etmiyor.")
            else:
                st.info("Ortaklık verisi kaynaktan gelmedi.")
        except Exception as ex_: st.error(f"{type(ex_).__name__}: {str(ex_)[:200]}")
    if b2.button("🔧 borsapy testi", key="bpt"):
        try:
            res_ = B.raw_labels(pick)
            if "hata" in res_:
                st.error(res_["hata"])
            with st.expander("Ham satır etiketleri", expanded=False):
                for k_, v_ in (res_.get("ham_gelir_satirlari") or {}).items():
                    st.markdown(f"**{k_}**")
                    st.dataframe(pd.DataFrame({"Dönem": res_.get("sutunlar", [])[:len(v_)], "Değer": v_}), hide_index=True, use_container_width=True)
            with st.expander("Eşleştirilen kalemler", expanded=True):
                e_ = res_.get("islenmis") or {}
                if e_:
                    st.dataframe(pd.DataFrame(e_, index=res_.get("islenmis_sutunlar") or []), use_container_width=True)
                else:
                    st.info("Gelir tablosu kalemleri eşleştirilemedi.")
            st.caption("Bu bölüm veri kaynağının ham etiketlerini gösterir; normal kullanımda bakman gerekmez.")
        except Exception as ex_: st.error(f"{type(ex_).__name__}: {str(ex_)[:200]}")

with tabs[14]:
    import re as _re
    st.subheader("Teknik Radar: tuzaklar, zarar kes, uyumsuzluk, mum formasyonu ve vade okuması")
    st.caption("Tüm evren kural tabanlı taranır. Ayı/boğa tuzakları, zarar kes uyarıları, fiyat-gösterge uyumsuzluğu, mum formasyonları, trend değişimi ve yakın/orta/uzak vade okuması içerir. Aday daraltma ve risk yönetimi aracıdır, yatırım tavsiyesi değildir.")
    @st.cache_data(ttl=1800, show_spinner="Evren taranıyor...")
    def get_radar(): return RD.scan(list(S.Sembol))
    @st.cache_data(ttl=1800, show_spinner="Geçmiş performans hesaplanıyor...")
    def get_gecmis(sym): return RD.gecmis(RD.E.indicators(RD.E.prices(sym)))
    R_ = get_radar()
    if R_.empty:
        st.info("Radar için yeterli fiyat verisi yok.")
    else:
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Ayı tuzağı (gerçekleşen)", int(R_.Tuzak.str.contains("Ayı tuzağı \\(", na=False).sum())); m2.metric("Boğa tuzağı (gerçekleşen)", int(R_.Tuzak.str.contains("Boğa tuzağı \\(", na=False).sum()))
        m3.metric("Tuzak riski uyarısı", int(R_.Tuzak.str.contains("riski", na=False).sum())); m4.metric("Boğa/ayı uyumsuzluğu", f"{int(R_.Uyumsuzluk.str.contains('Boğa', na=False).sum())} / {int(R_.Uyumsuzluk.str.contains('Ayı', na=False).sum())}")
        m5.metric("Trend değişimi işareti", int((R_.nOlay > 0).sum()))
        sub = st.tabs(["📋 Tarama", "🪤 Tuzaklar", "🛑 Zarar kes", "🔬 Derin tarama", "📈 Hisse detayı + yorum"])
        with sub[0]:
            f1, f2, f3 = st.columns(3)
            ry = f1.multiselect("Yön", ["Yukarı", "Aşağı", "Belirsiz"], default=["Yukarı", "Aşağı"], key="ry")
            rt = f2.multiselect("Tetikleyici", ["Uyumsuzluk", "Mum formasyonu", "Trend değişimi", "Tuzak"], default=[], key="rt")
            rh = f3.slider("En az işlem hacmi (milyon TL)", 0, 500, 10, key="rh")
            g1, g2 = st.columns(2)
            rp = g1.slider("En az |radar puanı|", 0, 100, 30, key="rp"); rte = g2.slider("En az teyit (aynı yöndeki grup)", 0, 5, 2, key="rte")
            X = R_[R_.Yon.isin(ry) & (R_.RadarPuan.abs() >= rp) & (R_.Teyit >= rte) & (R_.IslemHacmi.fillna(0) >= rh)]
            if "Uyumsuzluk" in rt: X = X[X.nDiv > 0]
            if "Mum formasyonu" in rt: X = X[X.nMum > 0]
            if "Trend değişimi" in rt: X = X[X.nOlay > 0]
            if "Tuzak" in rt: X = X[X.nTuzak > 0]
            st.write(f"**{len(X)}** hisse listeleniyor")
            cols_ = ["Sembol", "Fiyat", "RadarPuan", "Yon", "Sinyal", "Teyit", "Trend", "Tuzak", "Uyumsuzluk", "Mum", "TrendDegisimi", "Destek", "Direnc", "StopYapi", "StopATR", "Alt1H", "Ust1H", "Alt1A", "Ust1A"]
            st.dataframe(X.reindex(X.RadarPuan.abs().sort_values(ascending=False).index)[cols_], hide_index=True, use_container_width=True)
        with sub[1]:
            hm_ = R_[R_.IslemHacmi.fillna(0) >= st.slider("En az işlem hacmi (milyon TL)", 0, 500, 10, key="th")]
            tc_ = ["Sembol", "Fiyat", "Tuzak", "RadarPuan", "Yon", "Destek", "Direnc", "StopYapi", "RSI"]
            st.markdown("#### 🟢 Ayı tuzağı: sahte destek kırılımı, olası yukarı dönüş")
            bt_ = hm_[hm_.Tuzak.str.contains("Ayı tuzağı|Destek altı iğne", na=False)]
            st.caption("Fiyat desteğin altına inip geri döndüyse ya da destek yakınında satış hacmi kuruyorsa listelenir. 'Riski' olanlar henüz gerçekleşmemiş, önceden uyarıdır.")
            st.dataframe(bt_.sort_values("RadarPuan", ascending=False)[tc_], hide_index=True, use_container_width=True)
            st.markdown("#### 🔴 Boğa tuzağı: sahte direnç kırılımı, olası aşağı dönüş")
            ut_ = hm_[hm_.Tuzak.str.contains("Boğa tuzağı|Direnç üstü iğne", na=False)]
            st.caption("Fiyat direncin üstüne çıkıp geri döndüyse ya da kırılım hacimsizse listelenir. Bu hisselerde yeni alım yerine zarar kes disiplini öne çıkar.")
            st.dataframe(ut_.sort_values("RadarPuan")[tc_], hide_index=True, use_container_width=True)
        with sub[2]:
            st.markdown("#### Pozisyonlarım için zarar kes uyarıları")
            st.caption("Her satıra 'SEMBOL MALIYET' yaz (örnek: THYAO 285.50). Kalıcı olması için bu metni Streamlit Secrets bölümüne POZISYONLAR = \"THYAO 285.5\\nASELS 150\" olarak ekleyebilirsin; aksi halde uygulama yeniden başladığında silinir.")
            try: dflt_ = str(st.secrets.get("POZISYONLAR", ""))
            except Exception: dflt_ = ""
            try:
                con_ = RD.E.db(); pf_ = pd.read_sql("SELECT symbol, cost FROM portfolio", con_); con_.close()
                dflt_ = (dflt_ + "\n" if dflt_ else "") + "\n".join(f"{x.symbol} {x.cost}" for x in pf_.itertuples())
            except Exception: pass
            txt_ = st.text_area("Pozisyonlar", dflt_, height=120, key="poz")
            mz_ = st.slider("Maliyete göre en fazla kabul edilen zarar (%)", 3, 25, 8, key="mz") / 100
            pos_ = []
            for ln_ in txt_.splitlines():
                p_ = _re.split(r"[\s;]+", ln_.strip())
                if len(p_) >= 2:
                    try: pos_.append((p_[0].upper().replace(".IS", ""), float(p_[1].replace(",", "."))))
                    except Exception: pass
            if pos_:
                rows_ = [x for x in (RD.pozisyon_durum(s_, c_, mz_) for s_, c_ in pos_) if x]
                if rows_:
                    PZ_ = pd.DataFrame(rows_)
                    for x in rows_:
                        if x["Durum"].startswith("🔴"): st.error(f"{x['Sembol']}: ZARAR KES UYARISI. {x['Neden']}. Kapanış {x['Fiyat']}, yapı stopu {x['YapiStop']}.")
                        elif x["Durum"].startswith("🟡"): st.warning(f"{x['Sembol']}: Dikkat. {x['Neden']}.")
                    st.dataframe(PZ_, hide_index=True, use_container_width=True)
            else: st.info("Henüz pozisyon girmedin.")
            st.markdown("#### Evrende yapı stopu / destek kırılımı olanlar")
            ks_ = R_[R_.TrendDegisimi.str.contains("son dip", na=False) & (R_.IslemHacmi.fillna(0) >= 10)]
            st.caption("Son dip kırılmış hisseler: bu hisseleri tutuyorsan yapı bozulmuş demektir.")
            st.dataframe(ks_[["Sembol", "Fiyat", "RadarPuan", "TrendDegisimi", "StopYapi", "StopATR", "Destek"]], hide_index=True, use_container_width=True)
            st.caption("Stop seviyeleri risk yönetimi referanslarıdır; garanti değildir. Gap açılışlarında gerçekleşen çıkış fiyatı stoptan farklı olabilir.")
        with sub[3]:
            st.markdown("#### Derin tarama: üç vade + tuzak + hacim + göreceli güç")
            st.caption("Her hisse için yakın, orta ve uzak vade okuması, vade uyumu, hacim teyidi, sıkışma, getiri/risk ve göreceli güç hesaplanır. İlk çalıştırma birkaç dakika sürebilir; sonuç 30 dakika saklanır.")
            if st.button("🔬 Derin taramayı başlat", key="dt_go") or "dt_df" in st.session_state:
                if "dt_df" not in st.session_state or st.session_state.get("dt_run"):
                    bar_ = st.progress(0.0, "Derin tarama...")
                    st.session_state.dt_df = RD.derin_tarama(list(S.Sembol), R_, progress=lambda p, s: bar_.progress(p, f"Taranıyor: {s}")); bar_.empty(); st.session_state.dt_run = False
                DT_ = st.session_state.dt_df
                q1, q2, q3 = st.columns(3)
                hz_ = q1.multiselect("Vade uyumu", ["3/3 yukarı", "2/3 yukarı", "Karışık", "2/3 aşağı", "3/3 aşağı"], default=["3/3 yukarı"], key="dt_hz")
                hv_ = q2.slider("En az işlem hacmi (milyon TL)", 0, 500, 10, key="dt_h"); tz_ = q3.checkbox("Sadece tuzak/dönüş sinyali olanlar", key="dt_t")
                Y_ = DT_[DT_.Hizalama.isin(hz_) & (DT_.IslemHacmi.fillna(0) >= hv_)]
                if tz_: Y_ = Y_[Y_.Tuzak != ""]
                st.write(f"**{len(Y_)}** hisse")
                st.dataframe(Y_.sort_values("RadarPuan", ascending=False), hide_index=True, use_container_width=True)
                st.caption("Hacim 'Teyitli': son 20 günde fiyat yönü OBV ile aynı. Sıkışma: Bollinger bandı yıllık aralığın en dar %20'sinde. Göreceli güç: son 3 ay getirisinin evren içindeki yüzdelik sırası.")
                if st.button("Taramayı yenile", key="dt_re"): st.session_state.dt_run = True; st.rerun()
        with sub[4]:
            h1, h2 = st.columns([2, 1])
            rs_ = h1.selectbox("Hisse", list(S.Sembol), key="radar_s")
            fr_ = h2.radio("Grafik", ["Günlük (yakın vade)", "Haftalık (orta/uzak vade)"], key="radar_f")
            try:
                import grafik as GR
                ind_ = st.multiselect("Göstergeler ve sinyaller", GR.SECENEKLER, default=GR.RADAR_VARSAYILAN, key="radar_ind")
                st.plotly_chart(GR.temiz(rs_, 130, "W" if fr_.startswith("Haftalık") else "D", ind_), use_container_width=True, config=GR.config(touch))
                st.markdown(":green[▲ Yeşil]: yükseliş yönlü. :red[▼ Kırmızı]: düşüş yönlü. :blue[▲▼ Mavi]: genel trendin aksine dönüş uyarısı, teyit bekle. "
                            ":green[★ Yeşil yıldız]: ayı tuzağı (satış kırılımı sahte çıktı, yükseliş olasılığı). :orange[★ Sarı yıldız]: boğa tuzağı (alış kırılımı sahte çıktı, düşüş olasılığı). "
                            "Büyük üçgen ve renkli çizgi: trend başlangıcı. Küçük üçgen: trendle aynı yönde giriş (geri çekilme veya tepki sonrası). Noktalı çizgi: uyumsuzluğun izi. Model sinyalidir, yatırım tavsiyesi değildir.")
                try:
                    GR.panel(rs_)
                except Exception as ex_:
                    st.caption(f"Sinyal özeti hazırlanamadı: {ex_}")
                d_ = RD.E.indicators(RD.E.prices(rs_)); c0_ = float(d_.close.iloc[-1])
                uf_, ay_ = RD.ufuklar(d_); ek_ = RD.ekstra(d_, R_)
                for tp_ in ay_["traps"]:
                    (st.success if tp_["yon"] > 0 else st.error)(f"{tp_['tip']}: {tp_['ack']}")
                sp_ = ay_["stops"]; z1, z2, z3 = st.columns(3)
                z1.metric("Yapı stopu", f"{sp_['yapi']:.2f}"); z2.metric("2 ATR stopu", f"{sp_['atr']:.2f}"); z3.metric("İz süren stop", f"{sp_['trailing']:.2f}")
                def _sade(x):
                    m_ = {"Haftalık yapı: yüksek tepe + yüksek dip": "Tepeler ve dipler yükseliyor: haftalık trend yukarı",
                          "Haftalık yapı: düşük tepe + düşük dip": "Tepeler ve dipler alçalıyor: haftalık trend aşağı",
                          "Haftalık EMA10 < EMA30": "Kısa ortalama uzun ortalamanın altında: haftalık yön aşağı",
                          "Haftalık EMA10 > EMA30": "Kısa ortalama uzun ortalamanın üstünde: haftalık yön yukarı",
                          "Haftalık MACD histogramı pozitif, yükseliyor": "Momentum toparlanıyor (MACD pozitif ve artıyor)",
                          "Haftalık MACD histogramı negatif, yükseliyor": "Momentum zayıf ama toparlanıyor (MACD negatif, artıyor)",
                          "Haftalık MACD histogramı negatif, düşüyor": "Momentum zayıflıyor (MACD negatif ve azalıyor)",
                          "Uzun vadeli yapı: alçalan tepe ve dipler": "Uzun vadede tepeler ve dipler alçalıyor: düşüş trendi",
                          "Uzun vadeli yapı: yükselen tepe ve dipler": "Uzun vadede tepeler ve dipler yükseliyor: yükseliş trendi",
                          "Yatay / karışık": "Yön belirsiz, yatay seyir",
                          "Yatay / belirsiz": "Yön belirsiz, yatay seyir"}
                    if x in m_: return m_[x]
                    x = x.replace("Haftalık RSI", "RSI (haftalık)")
                    x = x.replace("(aşırı satım bölgesi)", ": aşırı satıldı, tepki gelebilir")
                    x = x.replace("(aşırı alım bölgesi)", ": aşırı alındı, düzeltme riski")
                    x = x.replace("26 haftalık aralığın", "Son 26 haftanın dibine yakın, aralığın")
                    x = x.replace("52 haftalık aralığın", "Son 52 haftanın dibine yakın, aralığın")
                    x = x.replace("52 haftalık zirveden", "Zirvesinden")
                    x = x.replace("12 aylık getiri", "Son 1 yıllık getiri")
                    x = x.replace("EMA200 eğimi son 1 ayda", "200 günlük ortalamanın son 1 aylık eğimi")
                    x = x.replace("Fiyat EMA200 altında", "Fiyat 200 günlük ortalamanın altında: uzun trend zayıf")
                    x = x.replace("Fiyat EMA200 üstünde", "Fiyat 200 günlük ortalamanın üstünde: uzun trend güçlü")
                    return x

                def _kart(h_):
                    yon = str(h_["yon"]); puan = h_["puan"]
                    if "Yükseliş" in yon:
                        ok, rk, arka, et = "⬆️", "#16a34a", "#f0fdf4", "Yükseliş"
                    elif "Düşüş" in yon:
                        ok, rk, arka, et = "⬇️", "#dc2626", "#fef2f2", "Düşüş"
                    else:
                        ok, rk, arka, et = "➡️", "#6b7280", "#f9fafb", "Yatay / belirsiz"
                    p_txt = "—" if pd.isna(puan) else f"{puan:+.0f} puan"
                    aciklama = ("Kısa vadede " if "Yakın" in h_["ad"] else "Orta vadede " if "Orta" in h_["ad"] else "Uzun vadede ")
                    up = h_["up"]; dn = h_["dn"]
                    cumle = aciklama + (et.lower() + ". ")
                    if up: cumle += f"{up[0]:.2f} üstünde kalıcılık yukarı yolu açar" + (f", sıradaki {up[1]:.2f}" if len(up) > 1 else "") + ". "
                    if dn: cumle += f"{dn[0]:.2f} altında kapanış aşağı baskıyı artırır" + (f", sıradaki {dn[1]:.2f}" if len(dn) > 1 else "") + "."
                    upc = " ".join(f"<span style='background:#dcfce7;color:#166534;padding:2px 8px;border-radius:6px;font-weight:600'>{p_:.2f}</span>" for p_ in up) or "—"
                    dnc = " ".join(f"<span style='background:#fee2e2;color:#991b1b;padding:2px 8px;border-radius:6px;font-weight:600'>{p_:.2f}</span>" for p_ in dn) or "—"
                    ned = "".join(f"<li style='margin:2px 0;color:#374151'>{_sade(x_)}</li>" for x_ in h_["neden"][:5])
                    st.markdown(f"""<div style='background:{arka};border:1px solid {rk}33;border-left:5px solid {rk};border-radius:10px;padding:12px 14px;margin-bottom:10px'>
<div style='display:flex;justify-content:space-between;align-items:center'>
<div><span style='font-size:1.05rem;font-weight:700'>{h_['ad']}</span><br><span style='color:#6b7280;font-size:0.8rem'>{h_['sure']}</span></div>
<div style='text-align:right'><span style='font-size:1.6rem'>{ok}</span><br><span style='color:{rk};font-weight:700'>{et}</span><br><span style='font-size:0.8rem;color:#6b7280'>{p_txt}</span></div></div>
<div style='margin:8px 0;font-size:0.9rem;color:#111827'>{cumle}</div>
<div style='font-size:0.82rem;margin:4px 0'>Yukarı seviyeler: {upc}</div>
<div style='font-size:0.82rem;margin:4px 0'>Aşağı seviyeler: {dnc}</div>
<ul style='margin:8px 0 0 18px;padding:0;font-size:0.82rem'>{ned}</ul></div>""", unsafe_allow_html=True)

                for h_ in uf_:
                    _kart(h_)
                st.markdown("#### 🧠 Analist yorumu (kural tabanlı)")
                for t_ in RD.analist_notu(rs_, uf_, ek_, c0_): st.markdown(t_)
                for t_ in RD.explain(rs_, ay_)[1:]: st.markdown(t_)
                with st.expander("📊 Bu hissede radar geçmişte nasıl çalıştı? (10 gün ileri getiri)"):
                    ge_ = get_gecmis(rs_)
                    if len(ge_): st.dataframe(ge_.rename(columns={"Gozlem": "Gözlem", "Ort_10G": "Ortalama %", "Medyan_10G": "Medyan %", "Pozitif_Orani": "Pozitif oranı %"}), hide_index=True, use_container_width=True)
                    st.caption("Gözlemler üst üste bindiği için gerçek bağımsız örnek sayısı daha azdır. Geçmiş performans geleceği garanti etmez.")
                st.markdown("#### 🤖 Yapay zeka yorumu (ücretsiz: Google Gemini)")
                try: gk_ = st.secrets.get("GEMINI_API_KEY"); ok_ = st.secrets.get("OPENAI_API_KEY")
                except Exception: gk_ = None; ok_ = None
                if not gk_ and not ok_:
                    st.info("Ücretsiz kurulum: aistudio.google.com adresinden Google hesabınla 'Get API key' ile anahtar al. Sonra Streamlit'te uygulamanın Settings → Secrets bölümüne şunu yaz: GEMINI_API_KEY = \"anahtarın\". Kaydedince bu düğme açılır.")
                if st.button("Yapay zeka ile derin yorum", key="radar_ai", disabled=not (gk_ or ok_)):
                    try:
                        with st.spinner("Yorum hazırlanıyor..."):
                            pk_ = RD.veri_paketi(rs_, uf_, ek_, c0_, get_gecmis(rs_), ay_, RD.evren_ozeti(R_))
                            if gk_: tx_, md_ = RD.gemini_yorum(pk_, gk_, st.secrets.get("GEMINI_MODEL")); st.caption(f"Model: {md_}")
                            else: tx_ = RD.llm_yorum(pk_, ok_, st.secrets.get("OPENAI_MODEL", "gpt-4o-mini"))
                            st.markdown(tx_)
                    except Exception as ex_: st.error(f"Yapay zeka yorumu alınamadı: {type(ex_).__name__}: {str(ex_)[:300]}")
            except Exception as ex_: st.error(f"Radar detayı oluşturulamadı: {type(ex_).__name__}: {str(ex_)[:200]}")
        st.caption("Bantlar son 60 günün oynaklığına göre yaklaşık %68 olasılıklı aralıklardır; yön tahmini ya da hedef fiyat değildir. Kural tabanlı puanlama hatalı sinyal üretebilir.")
