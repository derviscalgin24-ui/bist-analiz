import streamlit as st, pandas as pd, plotly.graph_objects as go
import engine as E

st.set_page_config(page_title="BIST Analiz Merkezi", layout="wide", page_icon="📈")
st.title("📈 BIST Analiz Merkezi")
st.caption("Gecikmeli gun sonu verisi (Yahoo Finance). Yatirim tavsiyesi degildir; skor olasilik/aday daraltma aracidir.")
E.db().close()
CFG = {"staticPlot": True, "displayModeBar": False}

with st.sidebar:
    st.header("Veri")
    if st.button("🔄 Verileri guncelle (2-5 dk)"):
        bar = st.progress(0.0, "Fiyatlar")
        n = E.update_prices(progress=lambda p, s: bar.progress(p, f"Fiyat: {s}"))
        E.update_fund(progress=lambda p, s: bar.progress(p, f"Temel: {s}"))
        st.cache_data.clear(); st.success(f"{n} hisse guncellendi")
    with st.expander("Telegram bildirimi (istege bagli)"):
        c = E.load_cfg()
        tk = st.text_input("Bot token", c.get("telegram_token", ""), type="password")
        ci = st.text_input("Chat ID", c.get("telegram_chat_id", ""))
        if st.button("Kaydet"): E.save_cfg({"telegram_token": tk, "telegram_chat_id": ci}); st.success("Kaydedildi")

@st.cache_data(ttl=3600)
def get_scores(): return E.all_scores()
S = get_scores()
if S.empty:
    st.warning("Henuz veri yok. Soldaki menuden 'Verileri guncelle' butonuna bas (ilk seferde birkac dakika surer)."); st.stop()

tabs = st.tabs(["🔎 Tarama", "📊 Hisse Detay", "⚖️ Karsilastirma", "🏭 Sektor", "💼 Portfoy", "🔔 Alarm"])

with tabs[0]:
    st.subheader(f"Veri tarihi: {S.Tarih.max()}")
    f = st.multiselect("Sinyal filtresi", sorted(S.Sinyal.unique()), default=["Guclu aday", "Izle"])
    view = S[S.Sinyal.isin(f)] if f else S
    st.dataframe(view.sort_values("Skor", ascending=False)[["Sembol", "Ad", "Sektor", "Fiyat", "Gunluk", "Skor", "Sinyal", "Trend", "Momentum", "Yapi", "Likidite", "Temel", "RSI", "ADX", "SektorZ"]], use_container_width=True, hide_index=True)
    if not S.TemelVeri.all(): st.info("Bazi hisselerde temel veri bulunamadi; temel puan notr (15/30) alindi.")

with tabs[1]:
    s = st.selectbox("Hisse", S.Sembol, key="d"); r = S[S.Sembol == s].iloc[0]
    a, b, c3, d4 = st.columns(4); a.metric("Fiyat", r.Fiyat, f"{r.Gunluk}%"); b.metric("Saglik skoru", r.Skor); c3.metric("Sinyal", r.Sinyal); d4.metric("Sektore gore z", r.SektorZ)
    d = E.indicators(E.prices(s)).tail(180)
    fig = go.Figure(go.Candlestick(x=d.index, open=d.open, high=d.high, low=d.low, close=d.close, name="Fiyat"))
    for k in ["ema20", "ema50", "ema200"]: fig.add_scatter(x=d.index, y=d[k], name=k.upper(), mode="lines")
    fig.update_layout(height=520, xaxis_rangeslider_visible=False, margin=dict(l=0, r=0, t=10, b=0)); st.plotly_chart(fig.update_layout(dragmode=False), use_container_width=True, config=CFG)
    st.bar_chart(pd.Series({"Trend/25": r.Trend, "Momentum/20": r.Momentum, "Yapi/15": r.Yapi, "Likidite/10": r.Likidite, "Temel/30": r.Temel}))
    atr = d.atr.iloc[-1]; st.write(f"**Risk referansi:** ATR={atr:.2f}. 2xATR stop seviyesi: {r.Fiyat - 2*atr:.2f} | Hedef (2R): {r.Fiyat + 4*atr:.2f}")

with tabs[2]:
    pick = st.multiselect("Hisseler (2-5)", S.Sembol, default=list(S.sort_values("Skor", ascending=False).Sembol[:2]))
    if pick:
        fig = go.Figure()
        for s in pick:
            d = E.prices(s).close.tail(250); fig.add_scatter(x=d.index, y=d / d.iloc[0] * 100, name=s)
        fig.update_layout(title="Son 1 yil (100 bazli)", height=420); st.plotly_chart(fig.update_layout(dragmode=False), use_container_width=True, config=CFG)
        st.dataframe(S[S.Sembol.isin(pick)].set_index("Sembol")[["Skor", "Trend", "Momentum", "Yapi", "Likidite", "Temel", "RSI", "SektorZ", "Sinyal"]].T, use_container_width=True)

with tabs[3]:
    g = S.groupby("Sektor").agg(Hisse=("Sembol", "count"), OrtSkor=("Skor", "mean"), OrtRSI=("RSI", "mean"), OrtGunluk=("Gunluk", "mean")).round(1).sort_values("OrtSkor", ascending=False)
    st.dataframe(g, use_container_width=True); st.bar_chart(g.OrtSkor)

with tabs[4]:
    con = E.db()
    with st.form("pf"):
        c1, c2, c3 = st.columns(3); sy = c1.selectbox("Hisse", S.Sembol, key="pf"); q = c2.number_input("Adet", 1.0, step=1.0); co = c3.number_input("Maliyet", 0.01, step=0.1)
        if st.form_submit_button("Ekle"): con.execute("INSERT INTO portfolio(symbol,qty,cost) VALUES(?,?,?)", (sy, q, co)); con.commit()
    p = pd.read_sql("SELECT * FROM portfolio", con)
    if len(p):
        p = p.merge(S[["Sembol", "Fiyat", "Skor", "Sinyal", "Sektor"]], left_on="symbol", right_on="Sembol")
        p["Deger"] = p.qty * p.Fiyat; p["KarZarar"] = p.qty * (p.Fiyat - p.cost); p["KZ%"] = (p.Fiyat / p.cost - 1) * 100; p["Agirlik%"] = p.Deger / p.Deger.sum() * 100
        st.dataframe(p[["id", "symbol", "qty", "cost", "Fiyat", "Deger", "KarZarar", "KZ%", "Agirlik%", "Skor", "Sinyal"]].round(2), hide_index=True, use_container_width=True)
        st.metric("Toplam deger", f"{p.Deger.sum():,.0f} TL", f"{p.KarZarar.sum():,.0f} TL")
        st.bar_chart(p.groupby("Sektor").Deger.sum())
        rid = st.number_input("Silinecek kayit id", 0, step=1)
        if st.button("Sil"): con.execute("DELETE FROM portfolio WHERE id=?", (rid,)); con.commit(); st.rerun()
    con.close()

with tabs[5]:
    con = E.db()
    with st.form("al"):
        c1, c2, c3 = st.columns(3); sy = c1.selectbox("Hisse", S.Sembol, key="al"); kd = c2.selectbox("Kosul", ["Fiyat ustu", "Fiyat alti", "Skor ustu", "Skor alti", "RSI ustu", "RSI alti"]); v = c3.number_input("Deger", 0.0)
        if st.form_submit_button("Alarm kur"): con.execute("INSERT INTO alerts(symbol,kind,value) VALUES(?,?,?)", (sy, kd, v)); con.commit()
    hits = E.check_alerts(S)
    for h in hits: st.warning("🔔 " + h)
    if not hits: st.success("Tetiklenen alarm yok")
    st.dataframe(pd.read_sql("SELECT id,symbol,kind,value FROM alerts WHERE active=1", con), hide_index=True)
    rid = st.number_input("Silinecek alarm id", 0, step=1, key="ra")
    if st.button("Alarmi sil"): con.execute("DELETE FROM alerts WHERE id=?", (rid,)); con.commit(); st.rerun()
    con.close()
