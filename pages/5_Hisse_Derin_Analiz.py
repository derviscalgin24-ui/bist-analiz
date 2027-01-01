import streamlit as st, pandas as pd, numpy as np, os, gzip, shutil
import plotly.graph_objects as go
import engine as E
import kalite as K
import sinyal as SG
import patterns as PTN
import radar as RD
import valuation as VAL

_GZ = os.path.join(E.BASE, "bist.db.gz")
if os.path.exists(_GZ) and (not os.path.exists(E.DB) or os.path.getmtime(_GZ) > os.path.getmtime(E.DB)):
    with gzip.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o:
        shutil.copyfileobj(_f, _o)
E.db().close()

st.set_page_config(page_title="Hisse Derin Analiz", layout="wide", page_icon="🔬")
import kilit as _KL
_KL.kur()
st.title("🔬 Hisse Derin Analiz Merkezi")
st.caption("Tek hissede tüm motorlar birlikte çalışır: puanlar, adil değer, çarpanlar, teknik, formasyon, haber/KAP ve yapay zeka. "
           "Kural tabanlı ve model çıktısıdır; yatırım tavsiyesi değildir.")

VP = dict(rf=36.0, erp=7.0, gt=18.0, mos=25.0)


@st.cache_data(ttl=1800, show_spinner="Motorlar çalışıyor...")
def evren():
    S = E.all_scores()
    if S is None or S.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    try:
        Q = K.load_all()
    except Exception:
        Q = pd.DataFrame()
    QC = ["Kalite", "Kaynak", "Altman", "AltmanBolge", "Piotroski", "Beneish", "BeneishDurum", "Nakit", "NakitNeden", "CFO", "FCF", "BorcDeg",
          "FK", "PDDD", "Buyume", "KarBuyume", "EPS", "BVPS", "Shares", "Beta", "ROEraw", "Payout"] + SG.NEWC
    if len(Q) and "Sembol" in Q:
        S = S.drop(columns=[c for c in QC if c in S.columns])
        S = S.merge(Q[["Sembol"] + [c for c in QC if c in Q]], on="Sembol", how="left")
    for c in QC:
        if c not in S:
            S[c] = np.nan
    for c in ["Kalite", "Nakit"]:
        S[c] = S[c].fillna("Veri yok")
    try:
        PT = PTN.scan_all(); PS = PTN.summary(PT)
    except Exception:
        PT = pd.DataFrame(); PS = pd.DataFrame(columns=["Sembol", "PatPuan", "FormasyonSay"])
    V = VAL.compute_all(S, VP)
    S = S.merge(V.drop(columns=["Yontemler", "Notlar", "BuyumeVars"]), on="Sembol", how="left")
    S = VAL.decide(S, PS)
    for c in ["KararPuan", "VeriGuveni", "PatPuan", "IslemHacmi", "GuvenlikMarji"]:
        S[c] = pd.to_numeric(S[c], errors="coerce")
    S["KararPuan"] = S["KararPuan"].fillna(S["Skor"])
    S["VeriGuveni"] = S["VeriGuveni"].fillna(35.0)
    S["Karar"] = np.select([S.KararPuan >= 70, S.KararPuan >= 58, S.KararPuan >= 45], ["Güçlü aday", "İzlemeye değer", "Nötr"], "Zayıf / kaçın")
    for c_ in ["EPS", "BVPS", "Fiyat"]:
        if c_ in S:
            S[c_] = pd.to_numeric(S[c_], errors="coerce")
    if "EPS" in S:
        S["FK"] = np.where(S.EPS > 0, S.Fiyat / S.EPS, np.nan)
    if "BVPS" in S:
        S["PDDD"] = np.where(S.BVPS > 0, S.Fiyat / S.BVPS, np.nan)
    S = SG.motor(S)
    return S, V, PT


S, V, PT = evren()
if S is None or S.empty:
    st.warning("Veri yok. Önce veri güncellemesi çalışmalı.")
    st.stop()

sem = sorted(S.Sembol)
if "derin_git" in st.session_state:
    _g = st.session_state.pop("derin_git")
    if _g in sem:
        st.session_state["derin_hisse"] = _g
sec = st.selectbox("Hisse seç (yazarak arayabilirsin)", sem, index=sem.index("THYAO") if "THYAO" in sem else 0, key="derin_hisse")
r = S[S.Sembol == sec].iloc[0]
vr = V[V.Sembol == sec].iloc[0] if len(V) else None
ptr = PT[PT.Sembol == sec] if len(PT) else pd.DataFrame()


def f(x, d=2, suf=""):
    return "-" if x is None or (isinstance(x, float) and np.isnan(x)) or pd.isna(x) else f"{x:,.{d}f}{suf}"


def num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else np.nan
    except Exception:
        return np.nan


ad = r.get("Ad", sec)
st.subheader(f"{sec} · {ad}")
st.caption(f"{r.Sektor} · veri tarihi {r.Tarih}")
h1, h2, h3, h4, h5 = st.columns(5)
h1.metric("Fiyat", f"{r.Fiyat:.2f} ₺", f"%{r.Gunluk:+.2f}")
h2.metric("Karar puanı", f"{r.KararPuan:.0f}/100", str(r.Karar), delta_color="off")
h3.metric("Sistem sinyali", str(r.MotorSinyal), str(r.Sinyal), delta_color="off")
h4.metric("Makul değer", f(num(r.get("MakulDeger"))) + " ₺", f"%{num(r.get('GuvenlikMarji')):.0f} güvenlik marjı" if pd.notna(r.get("GuvenlikMarji")) else None, delta_color="off")
h5.metric("Veri güveni", f"%{r.VeriGuveni:.0f}")

tabs = st.tabs(["🎯 Puanlar", "💎 Değerleme", "📊 Temel ve çarpanlar", "📈 Teknik ve formasyon", "📰 Haber / KAP", "🏦 Kurum ve analist", "🤖 Yapay zeka derin analiz"])

# ---------------- PUANLAR ----------------
with tabs[0]:
    ok_, rk_, stop_ = SG.thesis(r)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### ✅ Olumlu yönler")
        for t in ok_ or ["Belirgin olumlu yön yok"]:
            st.success(t)
    with c2:
        st.markdown("#### ⚠️ Uyarılar ve riskler")
        for t in rk_ or ["Belirgin risk işareti yok"]:
            st.warning(t)
        if r.Nakit == "Kırmızı":
            st.error(f"🔴 Nakit riski: {r.get('NakitNeden', '')}")
        elif r.Nakit == "Sarı":
            st.warning(f"🟡 Nakit riski: {r.get('NakitNeden', '')}")
        if "Risk" in str(r.BeneishDurum) or "Şüphe" in str(r.BeneishDurum):
            st.error(f"Muhasebe kalitesi uyarısı (Beneish): {r.BeneishDurum}")
    if pd.notna(stop_):
        st.info(f"Risk referansı (2×ATR altı): {stop_:.2f} ₺. Bu bir model referansıdır, emir değildir.")

    st.markdown("#### 📋 Puan çizelgesi (her satırda neden)")
    def yorum(p):
        return "Çok güçlü" if p >= 75 else "Güçlü" if p >= 60 else "Orta" if p >= 45 else "Zayıf" if p >= 30 else "Çok zayıf"
    nedenler = {
        "Teknik": f"RSI {f(num(r.RSI),0)}, ADX {f(num(r.ADX),0)}, fiyat EMA200 {'üstünde' if r.EMA200ustu else 'altında'}; 7 göstergede {r.OyAL} AL / {r.OySAT} SAT oyu.",
        "Değerleme": f"F/K {f(num(r.FK),1)}, PD/DD {f(num(r.PDDD),2)}, adil değere göre güvenlik marjı %{f(num(r.get('GuvenlikMarji')),0)}.",
        "Kalite": f"ROE %{f(num(r.ROEraw)*100,0)}, ROIC %{f(num(r.get('ROIC'))*100,0)}, Piotroski {f(num(r.Piotroski),0)}/9, kalite etiketi {r.Kalite}.",
        "Büyüme": f"Gelir büyümesi %{f(num(r.Buyume)*100,0)}, kâr büyümesi %{f(num(r.KarBuyume)*100,0)} (enflasyon etkisi içerir).",
        "Risk": f"Nakit riski {r.Nakit}, net borç/FAVÖK {f(num(r.get('NetBorcFAVOK')),1)}, ATR %{f(num(r.ATRyuzde),1)}.",
        "Bileşik sinyal": f"Beş motorun ağırlıklı birleşimi; motorlar arası fark büyükse puan düşer. Motor sinyali: {r.MotorSinyal}.",
        "Karar puanı": f"Teknik, kalite, nakit, değerleme ve formasyon birleşimi; veri güveni %{r.VeriGuveni:.0f}. Etiket: {r.Karar}.",
        "Formasyon": f"{int(r.get('FormasyonSay', 0)) if pd.notna(r.get('FormasyonSay', np.nan)) else 0} formasyon bulundu; 50 nötr, üstü yükseliş yönlü.",
        "Sağlık skoru (genel)": f"Trend {r.Trend}, momentum {r.Momentum}, yapı {r.Yapi}, likidite {r.Likidite}, temel {r.Temel}.",
    }
    puanlar = [("Teknik", r.TeknikPuan), ("Değerleme", r.DegerPuan), ("Kalite", r.KalitePuan), ("Büyüme", r.BuyumePuan), ("Risk (yüksek=güvenli)", r.RiskPuan),
               ("Bileşik sinyal", r.SinyalPuan), ("Karar puanı", r.KararPuan), ("Formasyon", r.PatPuan), ("Sağlık skoru (genel)", r.Skor)]
    for ad_, p in puanlar:
        p = num(p)
        key = ad_.split(" (")[0]
        a1, a2 = st.columns([1, 3])
        a1.markdown(f"**{ad_}**  \n{'-' if np.isnan(p) else f'{p:.0f}/100 · ' + yorum(p)}")
        if not np.isnan(p):
            a2.progress(int(max(0, min(100, p))))
        a2.caption(nedenler.get(key, ""))
    st.caption("Puanlar 0-100 arasıdır. 60 üstü güçlü, 45 altı zayıf sayılır. Motorlar birbiriyle çelişirse bileşik puan düşer.")
    try:
        d_ = E.indicators(E.prices(sec)); fund = E.get_fund(sec)
        nar = E.narrative(sec, r.to_dict(), d_, fund)
        with st.expander("📝 Akıllı hisse raporu (kural tabanlı)", expanded=True):
            for h, t in nar[:-1]:
                st.markdown(f"**{h}**  \n{t}")
            st.markdown(f"**Kalite ve nakit riski**  \n{K.quality_text(sec, r)}")
            st.caption(nar[-1][1])
        with st.expander("❓ Teknik skor neden bu?"):
            rows, kaz, kis, kay = K.why_score(r, d_)
            st.markdown("**Puan kazandıran:** " + ("; ".join(kaz) or "yok"))
            st.markdown("**Kısmen puan alan:** " + ("; ".join(kis) or "yok"))
            st.markdown("**Puan alamayan:** " + ("; ".join(kay) or "yok"))
    except Exception as ex:
        st.caption(f"Rapor oluşturulamadı: {ex}")

# ---------------- DEĞERLEME ----------------
with tabs[1]:
    fv = num(r.get("MakulDeger")); fiy = float(r.Fiyat)
    if np.isnan(fv):
        st.info("Bu hisse için adil değer hesaplanamadı (veri yetersiz).")
    else:
        mos = num(r.get("GuvenlikMarji"))
        iskonto = (1 - fiy / fv) * 100
        v1, v2, v3, v4 = st.columns(4)
        v1.metric("Fiyat", f"{fiy:.2f} ₺")
        v2.metric("Adil değer", f"{fv:.2f} ₺")
        v3.metric("İskonto / prim", f"%{iskonto:+.0f}", "iskontolu" if iskonto > 0 else "primli", delta_color="off")
        v4.metric("12 ay model hedefi", f"{f(num(r.get('Hedef12A')))} ₺")
        st.markdown("**İskonto çubuğu**")
        pos = float(np.clip(50 + iskonto / 2, 0, 100))
        st.progress(int(pos), text=f"Sol: pahalı · orta: adil değer · sağ: ucuz. Şimdi %{iskonto:+.0f} ({r.DegerEtiket}, güven: {r.DegerGuven})")
        y = vr["Yontemler"] if vr is not None and isinstance(vr["Yontemler"], dict) else {}
        fig = go.Figure()
        for i_, (k_, v_) in enumerate(y.items()):
            fig.add_trace(go.Scatter(x=[v_], y=[0], mode="markers+text", text=[f"{k_}<br>{v_:.1f}"], textposition="top center", marker=dict(size=14), name=k_))
        fig.add_vline(x=fiy, line_color="red", annotation_text=f"Fiyat {fiy:.1f}")
        fig.add_vline(x=fv, line_color="green", annotation_text=f"Adil {fv:.1f}", annotation_position="bottom")
        fig.update_layout(height=260, showlegend=False, yaxis=dict(visible=False), margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "staticPlot": True})
        st.markdown("**Yöntem yöntem değer**")
        if y:
            tb = pd.DataFrame([(k_, round(v_, 2), f"%{(v_ / fiy - 1) * 100:+.0f}") for k_, v_ in y.items()], columns=["Yöntem", "Değer (₺)", "Fiyata göre"])
            st.dataframe(tb, hide_index=True, use_container_width=True)
            st.caption("DCF: gelecek nakit akışı. PD/DD (ROE): özkaynak getirisine göre adil defter çarpanı. Sektör F/K: sektör medyanı. Graham: √(22.5×EPS×DEFTER).")
        if vr is not None and vr["Notlar"]:
            st.warning(vr["Notlar"])
        if iskonto > 60:
            st.warning("İskonto çok büyük: model hatası, düşük veri güveni veya tek seferlik kâr olabilir. Rakamları KAP'tan doğrula.")
        try:
            disp = np.std(list(y.values())) / np.mean(list(y.values())) if len(y) > 1 else np.nan
            if pd.notna(disp) and disp > 0.5:
                st.warning("Değerleme yöntemleri birbirinden çok farklı sonuç veriyor; adil değer düşük güvenlidir.")
        except Exception:
            pass
        try:
            sens = VAL.sensitivity(r.to_dict(), VP)
            with st.expander("Duyarlılık tablosu (faiz × büyüme)"):
                st.dataframe(sens.round(1), use_container_width=True)
        except Exception:
            pass
    st.markdown("**Fiyat geçmişine göre konum**")
    a52 = num(r.Zirve52)
    st.write(f"52 hafta zirvesine uzaklık %{f(a52,1)}; Bollinger pozisyonu {f(num(r.BBpoz),2)}; 1 ay %{f(num(r.G1A),1)}, 3 ay %{f(num(r.G3A),1)}, 1 yıl %{f(num(r.G1Y),1)}.")

# ---------------- TEMEL ----------------
with tabs[2]:
    def sat(ad, v, fmt, iyi, ack):
        v = num(v)
        if np.isnan(v):
            return (ad, "-", "Veri yok", ack)
        d = "✅" if iyi(v) else "⚠️"
        return (ad, fmt(v), d, ack)
    L = [
        sat("F/K", r.FK, lambda v: f"{v:.1f}", lambda v: 0 < v <= 10, "Kârın kaç katı ödeniyor. Düşük ucuz sayılır (hedef ≤10)."),
        sat("PD/DD", r.PDDD, lambda v: f"{v:.2f}", lambda v: 0 < v <= 1.5, "Defter değerinin kaç katı (hedef ≤1,5)."),
        sat("FD/FAVÖK", r.get("FDFAVOK"), lambda v: f"{v:.1f}", lambda v: 0 < v <= 8, "Borç dahil şirket değeri / faaliyet kârı (hedef ≤8)."),
        sat("PEG", r.get("PEG"), lambda v: f"{v:.2f}", lambda v: 0 < v <= 1, "F/K'nın büyümeye oranı; yüksek enflasyonda yanıltıcı olabilir (hedef ≤1)."),
        sat("ROE", num(r.ROEraw) * 100, lambda v: f"%{v:.1f}", lambda v: v >= 15, "Özkaynak getirisi (hedef ≥%15)."),
        sat("ROIC", num(r.get("ROIC")) * 100, lambda v: f"%{v:.1f}", lambda v: v >= 15, "Yatırılan sermayenin getirisi (hedef ≥%15)."),
        sat("ROA", num(r.get("ROA")) * 100, lambda v: f"%{v:.1f}", lambda v: v >= 8, "Varlık getirisi (hedef ≥%8)."),
        sat("Net marj", num(r.get("NetMarj")) * 100, lambda v: f"%{v:.1f}", lambda v: v >= 8, "Satışın ne kadarı kâra dönüyor."),
        sat("Net borç/FAVÖK", r.get("NetBorcFAVOK"), lambda v: f"{v:.1f}", lambda v: v <= 3, "Borcun faaliyet kârıyla kaç yılda kapanacağı (hedef ≤3)."),
        sat("Faiz karşılama", r.get("FaizKarsilama"), lambda v: f"{v:.1f}", lambda v: v >= 3, "Faaliyet kârı faizi kaç kez karşılıyor (hedef ≥3)."),
        sat("Cari oran", r.get("CariOran"), lambda v: f"{v:.2f}", lambda v: v >= 1.5, "Kısa vadeli borç ödeme gücü (hedef ≥1,5)."),
        sat("Piotroski F", r.Piotroski, lambda v: f"{v:.0f}/9", lambda v: v >= 6, "Finansal sağlık puanı (6+ iyi)."),
        sat("Altman Z", r.Altman, lambda v: f"{v:.2f} ({r.AltmanBolge})", lambda v: v >= 2.6, "İflas riski (2,6 üstü güvenli bölge)."),
        sat("Beneish M", r.Beneish, lambda v: f"{v:.2f} ({r.BeneishDurum})", lambda v: v <= -1.78, "Muhasebe manipülasyonu şüphesi (−1,78 altı temiz)."),
        sat("Beta", r.Beta, lambda v: f"{v:.2f}", lambda v: v <= 1.2, "Piyasaya göre oynaklık."),
        sat("Temettü dağıtım oranı", num(r.Payout) * 100, lambda v: f"%{v:.0f}", lambda v: v > 0, "Kârın dağıtılan kısmı; temettü politikası göstergesi."),
        sat("ATR %", r.ATRyuzde, lambda v: f"%{v:.1f}", lambda v: v <= 3, "Günlük ortalama hareket aralığı (hedef ≤%3)."),
        sat("Günlük hacim (milyon ₺)", r.IslemHacmi, lambda v: f"{v:,.0f}", lambda v: v >= 20, "Likidite; düşükse alım-satım zorlaşır."),
    ]
    tb = pd.DataFrame(L, columns=["Gösterge", "Değer", "Durum", "Ne anlama geliyor"])
    st.dataframe(tb, hide_index=True, use_container_width=True)
    ok_say = int((tb.Durum == "✅").sum()); olc = int((tb.Durum != "Veri yok").sum())
    st.caption(f"Ölçülebilen {olc} göstergeden {ok_say} tanesi hedefi karşılıyor. Hedefler genel eşiklerdir, sektöre göre değişir.")
    sk = S[(S.Sektor == r.Sektor) & (S.Sembol != sec)]
    if len(sk) >= 4:
        st.markdown("**Sektör karşılaştırması (medyan)**")
        rows_ = []
        for ad_, col, sc, dusuk in [("F/K", "FK", 1, True), ("PD/DD", "PDDD", 1, True), ("ROE %", "ROEraw", 100, False), ("Bileşik puan", "SinyalPuan", 1, False)]:
            med = pd.to_numeric(sk[col], errors="coerce").median() * sc; me = num(r[col]) * sc
            if np.isnan(me) or np.isnan(med):
                continue
            iyi = me < med if dusuk else me > med
            rows_.append((ad_, round(me, 2), round(med, 2), "✅ sektörden iyi" if iyi else "⚠️ sektörden zayıf"))
        st.dataframe(pd.DataFrame(rows_, columns=["Gösterge", sec, "Sektör medyanı", "Durum"]), hide_index=True, use_container_width=True)

# ---------------- TEKNİK ----------------
with tabs[3]:
    try:
        import grafik as GR
        g1, g2 = st.columns([1, 2])
        per = g1.radio("Dönem", ["3 ay", "6 ay", "1 yıl", "2 yıl (haftalık)"], index=1, key="derin_per")
        ind = g2.multiselect("Göstergeler", GR.SECENEKLER, default=["Trend başlangıcı", "EMA 20", "EMA 50", "EMA 200", "Bollinger", "Destek/Direnç", "Uyumsuzluk sinyalleri", "Tuzaklar", "Formasyonlar", "Hacim"], key="derin_ind")
        dok = st.checkbox("Grafiği dokunarak incele (kapalıyken sayfa kaydırması rahat olur)", value=False, key="derin_dok")
        bars_, fr_ = {"3 ay": (63, "D"), "6 ay": (130, "D"), "1 yıl": (250, "D"), "2 yıl (haftalık)": (104, "W")}[per]
        st.plotly_chart(GR.temiz(sec, bars_, fr_, ind), use_container_width=True, config=GR.config(dok))
        st.caption("Yeşil mum yükseliş, kırmızı mum düşüş. Mavi bant Bollinger (20 gün ±2 sapma). Fibonacci seçilirse seçili dönemin en düşük ve en yüksek noktasından otomatik çizilir; sarı alan 0,382-0,618 bölgesidir.")
        try:
            GR.panel(sec)
        except Exception as ex_:
            st.caption(f"Sinyal özeti hazırlanamadı: {ex_}")
    except Exception as ex:
        st.caption(f"Grafik çizilemedi: {ex}")
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("RSI", f(num(r.RSI), 0)); t2.metric("ADX", f(num(r.ADX), 0)); t3.metric("Destek", f(num(r.Destek))); t4.metric("Direnç", f(num(r.Direnc)))
    st.markdown("#### Formasyonlar")
    if len(ptr):
        st.dataframe(ptr[["Formasyon", "Yon", "Durum", "Guven", "Hedef", "Iptal", "Aciklama"]].rename(columns={"Yon": "Yön", "Guven": "Güven %", "Iptal": "İptal seviyesi", "Aciklama": "Açıklama"}),
                     hide_index=True, use_container_width=True)
        st.caption("Formasyonlar kesin sinyal değil, olasılık göstergesidir. İptal seviyesi kırılırsa senaryo geçersiz olur.")
    else:
        st.info("Şu an belirgin bir formasyon yok.")
    try:
        d_ = RD.E.indicators(RD.E.prices(sec)); c0_ = float(d_.close.iloc[-1])
        uf_, ay_ = RD.ufuklar(d_); ek_ = RD.ekstra(d_, None)
        st.markdown("#### Vade görünümü ve analist notu (kural tabanlı)")
        for t_ in RD.analist_notu(sec, uf_, ek_, c0_):
            st.markdown(t_)
        for t_ in RD.explain(sec, ay_)[1:]:
            st.markdown(t_)
        for tp_ in ay_["traps"]:
            (st.success if tp_["yon"] > 0 else st.error)(f"{tp_['tip']}: {tp_['ack']}")
        sp_ = ay_["stops"]
        z1, z2, z3 = st.columns(3)
        z1.metric("Zarar-kes (yapı)", f"{sp_['yapi']:.2f}"); z2.metric("Zarar-kes (2×ATR)", f"{sp_['atr']:.2f}"); z3.metric("İz süren", f"{sp_['trailing']:.2f}")
        st.session_state["derin_tek"] = (uf_, ek_, c0_, ay_)
    except Exception as ex:
        st.caption(f"Vade analizi yapılamadı: {ex}")


# ---------------- Gemini yardımcı ----------------
def gemini(sis, paket, arama=False, tavan=6000):
    import requests
    gk = st.secrets.get("GEMINI_API_KEY") if hasattr(st, "secrets") else None
    if not gk:
        return None, "GEMINI_API_KEY yok", []
    hdr = {"x-goog-api-key": gk, "Content-Type": "application/json"}
    adaylar = [st.secrets.get("GEMINI_MODEL")] if st.secrets.get("GEMINI_MODEL") else []
    adaylar += ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    hatalar = []
    for m in adaylar:
        for ara in ([True, False] if arama else [False]):
            govde = {"systemInstruction": {"parts": [{"text": sis}]}, "contents": [{"parts": [{"text": paket}]}],
                     "generationConfig": {"temperature": 0.3, "maxOutputTokens": tavan}}
            if ara:
                govde["tools"] = [{"google_search": {}}]
            rr = None
            try:
                rr = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", headers=hdr, json=govde, timeout=120).json()
                cand = rr["candidates"][0]
                yan = "".join(p.get("text", "") for p in cand["content"]["parts"])
                if yan.strip():
                    kay = []
                    for ch in cand.get("groundingMetadata", {}).get("groundingChunks", []):
                        w = ch.get("web", {})
                        if w.get("uri"):
                            kay.append((w.get("title", "kaynak"), w["uri"]))
                    return yan, m + (" + web araması" if ara else ""), kay
                hatalar.append(f"{m}: boş yanıt")
            except Exception as ex:
                hata = rr.get("error", {}).get("message", "") if isinstance(rr, dict) else ""
                hatalar.append(f"{m}: {hata or ex}")
    return None, " | ".join(hatalar), []


def paket_olustur():
    cols = ["Sembol", "Ad", "Sektor", "Fiyat", "Gunluk", "Skor", "Sinyal", "MotorSinyal", "Karar", "KararPuan", "SinyalPuan", "TeknikPuan", "DegerPuan",
            "KalitePuan", "BuyumePuan", "RiskPuan", "PatPuan", "VeriGuveni", "MakulDeger", "Hedef12A", "GuvenlikMarji", "DegerEtiket", "DegerGuven",
            "FK", "PDDD", "FDFAVOK", "PEG", "ROEraw", "ROIC", "ROA", "NetMarj", "NetBorcFAVOK", "FaizKarsilama", "CariOran", "Piotroski", "Altman",
            "AltmanBolge", "Beneish", "BeneishDurum", "Nakit", "NakitNeden", "Kalite", "Buyume", "KarBuyume", "Payout", "Beta", "RSI", "ADX", "ATRyuzde",
            "G1H", "G1A", "G3A", "G1Y", "Zirve52", "Destek", "Direnc", "HacimOran", "IslemHacmi", "OyAL", "OySAT", "Gerekce"]
    L = [f"{c}={r[c]}" for c in cols if c in r.index and pd.notna(r[c])]
    ok_, rk_, stop_ = SG.thesis(r)
    L.append("Olumlu: " + "; ".join(ok_)); L.append("Riskler: " + "; ".join(rk_)); L.append(f"2ATR stop referansı: {stop_}")
    if vr is not None and isinstance(vr["Yontemler"], dict):
        L.append("Değerleme yöntemleri: " + ", ".join(f"{k}={v:.1f}" for k, v in vr["Yontemler"].items()))
    for _, p in ptr.iterrows():
        L.append(f"Formasyon: {p.Formasyon} yön={p.Yon} durum={p.Durum} güven={p.Guven} hedef={p.Hedef} iptal={p.Iptal}")
    tk = st.session_state.get("derin_tek")
    if tk:
        try:
            L.append(RD.veri_paketi(sec, tk[0], tk[1], tk[2], pd.DataFrame(), tk[3], ""))
        except Exception:
            pass
    return "\n".join(L)


# ---------------- HABER / KAP ----------------
with tabs[4]:
    st.markdown("Yapay zeka internette güncel haber ve KAP bildirimlerini tarar: iş ilişkileri, sözleşmeler, geri alım, temettü, bölünme/bedelsiz, sermaye artırımı, dava ve diğer önemli gelişmeler.")
    if st.button("📰 Güncel haber ve KAP taraması yap", key="derin_haber"):
        sis = ("Sen BIST araştırma asistanısın. Verilen hisse için internette güncel (son 60 gün) KAP bildirimlerini ve haberleri ara. Türkçe, sade ve maddeler halinde yaz. "
               "Başlıklar: 1) Son önemli KAP bildirimleri 2) İş ilişkileri ve sözleşmeler 3) Pay geri alımı 4) Temettü ve bedelsiz/bölünme 5) Sermaye artırımı, borçlanma, dava ve riskler "
               "6) Analist hedef ve görüşleri (varsa) 7) Genel haber akışı olumlu mu olumsuz mu. Bulamadığın başlığa 'bulunamadı' yaz; uydurma. Her maddede tarih ve kaynağı belirt. "
               "Yatırım tavsiyesi verme. En fazla 450 kelime.")
        with st.spinner("Haberler taranıyor..."):
            yan, md, kay = gemini(sis, f"Hisse: {sec} ({ad}), sektör {r.Sektor}. Bugünün tarihi: {r.Tarih}.", arama=True)
        if yan:
            st.caption(f"Model: {md}"); st.markdown(yan)
            for t_, u_ in kay[:8]:
                st.markdown(f"- [{t_}]({u_})")
        else:
            st.error("Yanıt alınamadı."); st.code(md)
    try:
        import kap_veri as KAPV
        with st.expander("KAP finansal tablo özeti"):
            res, kay_ = KAPV.kap_ozet(sec)
            st.caption(kay_)
            if res:
                st.dataframe(KAPV.satirlar(res, "balance_sheet", 25), hide_index=True, use_container_width=True)
    except Exception:
        pass

# ---------------- KURUM VE ANALİST ----------------
@st.cache_data(ttl=3600, show_spinner="Analist verisi alınıyor...")
def analist_verisi(sym):
    import yfinance as yf
    t = yf.Ticker(sym + ".IS"); o = {}
    for ad_, fn in [("info", lambda: t.info), ("oneri", lambda: t.recommendations), ("degisim", lambda: t.upgrades_downgrades),
                    ("fon", lambda: t.mutualfund_holders), ("kurum", lambda: t.institutional_holders), ("sahip", lambda: t.major_holders)]:
        try:
            o[ad_] = fn()
        except Exception:
            o[ad_] = None
    return o


with tabs[5]:
    fv = num(r.get("MakulDeger")); fiy = float(r.Fiyat); hm = num(r.get("Hedef12A"))
    st.markdown("#### 💵 Fiyat, adil değer ve hedef")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Güncel fiyat", f"{fiy:.2f} ₺")
    k2.metric("Adil (makul) değer", f"{f(fv)} ₺")
    k3.metric("İskonto oranı", "-" if np.isnan(fv) else f"%{(1 - fiy / fv) * 100:+.0f}", "adil değere göre", delta_color="off")
    k4.metric("12 ay model hedefi", f"{f(hm)} ₺")
    if not np.isnan(fv):
        st.dataframe(pd.DataFrame([(f"%{m} güvenlik marjlı alım fiyatı", round(fv * (1 - m / 100), 2),
                                   "fiyat bu seviyenin altında" if fiy <= fv * (1 - m / 100) else f"fiyata göre %{(fv * (1 - m / 100) / fiy - 1) * 100:+.0f}")
                                  for m in (20, 30, 40)], columns=["İskontolu fiyat", "₺", "Durum"]), hide_index=True, use_container_width=True)
    try:
        A = analist_verisi(sec); info = A.get("info") or {}
    except Exception as ex:
        A = {}; info = {}; st.caption(f"Analist verisi alınamadı: {ex}")
    st.markdown("#### 🏦 Analist ve aracı kurum görüşleri (veri sağlayıcı)")
    hf = num(info.get("targetMeanPrice")); n_an = info.get("numberOfAnalystOpinions")
    if not np.isnan(hf):
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Ortalama hedef", f"{hf:.2f} ₺", f"%{(hf / fiy - 1) * 100:+.1f}", delta_color="off")
        b2.metric("En yüksek / en düşük", f"{f(num(info.get('targetHighPrice')))} / {f(num(info.get('targetLowPrice')))}")
        b3.metric("Analist sayısı", str(n_an) if n_an else "-")
        b4.metric("Genel öneri", str(info.get("recommendationKey", "-")), f"ort. {f(num(info.get('recommendationMean')),1)} (1=güçlü al, 5=sat)", delta_color="off")
    else:
        st.info("Veri sağlayıcıda bu hisse için analist hedef fiyatı yok.")
    ro = A.get("oneri")
    if isinstance(ro, pd.DataFrame) and len(ro):
        try:
            z = ro.iloc[0]
            gal = int(z.get("strongBuy", 0)) + int(z.get("buy", 0)); tut = int(z.get("hold", 0)); sat_ = int(z.get("sell", 0)) + int(z.get("strongSell", 0)); top = gal + tut + sat_
            if top:
                st.markdown(f"**Tavsiye dağılımı ({top} görüş):** Al {gal} (%{gal / top * 100:.0f}) · Tut {tut} (%{tut / top * 100:.0f}) · Sat {sat_} (%{sat_ / top * 100:.0f})")
                st.bar_chart(pd.DataFrame({"Görüş sayısı": [gal, tut, sat_]}, index=["Al", "Tut", "Sat"]))
        except Exception:
            pass
    dg = A.get("degisim")
    if isinstance(dg, pd.DataFrame) and len(dg):
        st.markdown("**Kurum bazlı son tavsiye ve hedef değişiklikleri**")
        st.dataframe(dg.head(15).reset_index(), hide_index=True, use_container_width=True)
    fo = A.get("fon")
    if isinstance(fo, pd.DataFrame) and len(fo):
        st.markdown(f"**Hisseyi tutan fonlar ({len(fo)} kayıt)**")
        st.dataframe(fo.head(15), hide_index=True, use_container_width=True)
    else:
        st.caption("Fon sayısı: ücretsiz veri sağlayıcıda bu hisse için fon listesi yok. TEFAS fon portföy dağılımları gerekir.")
    ku = A.get("kurum")
    if isinstance(ku, pd.DataFrame) and len(ku):
        st.markdown("**Kurumsal ortaklar**"); st.dataframe(ku.head(10), hide_index=True, use_container_width=True)
    st.caption("Bu bölüm veri sağlayıcıdan gelir; BIST hisselerinin çoğunda kurum ve fon bilgisi eksik olabilir. Doğruluğu garanti edilmez.")

    st.markdown("#### 🌍 Aracı kurum raporları ve yabancı alım-satım (internet taraması)")
    st.caption("BofA, HSBC, JP Morgan, Goldman Sachs, Morgan Stanley, Citi gibi kurumların bu hisseye bakışı ve yabancı alım/satım haberleri aranır. "
               "AKD ve takas listesi ücretsiz otomatik veriyle gelmez; yalnızca haberlerde geçenler bulunabilir.")
    if st.button("🔎 Kurum raporlarını ve yabancı akışını tara", key="derin_kurum"):
        sis = ("Sen BIST araştırma asistanısın. Verilen hisse için internette son 90 günü ara. Türkçe, sade, maddeler halinde yaz; uydurma, bulamadığına 'bulunamadı' yaz. Başlıklar: "
               "1) Aracı kurum ve banka tavsiyeleri: kurum adı, tavsiye (al/tut/sat), hedef fiyat, tarih. Özellikle BofA, HSBC, JP Morgan, Goldman Sachs, Morgan Stanley, Citi, Ak Yatırım, İş Yatırım ve yerli kurumlar. "
               "2) Tavsiye oranı: bulduğun tavsiyelerin kaçı al, kaçı tut, kaçı sat. "
               "3) Ortalama hedef fiyat ve güncel fiyata göre yüzde. "
               "4) Beklenti raporlarının kısa özeti: kurumlar kâr, marj, büyüme için ne bekliyor. "
               "5) Yabancı yatırımcı hareketi: BofA, HSBC veya diğer yabancı kurumların bu hisseyi alım-satım listelerinde, en çok alınan/satılan hisse haberlerinde geçip geçmediği; yabancı payı eğilimi. Haberde yoksa 'listelerde bulunamadı'. "
               "6) Hisseyi tutan fon sayısı veya fon pozisyonu bilgisi (varsa). Her maddede tarih ve kaynağı yaz. Yatırım tavsiyesi verme. En fazla 500 kelime.")
        with st.spinner("Kurum raporları taranıyor..."):
            yan, md, kay = gemini(sis, f"Hisse: {sec} ({ad}), sektör {r.Sektor}. Güncel fiyat {fiy:.2f} TL. Bugünün tarihi: {r.Tarih}.", arama=True)
        if yan:
            st.caption(f"Model: {md}"); st.markdown(yan)
            for t_, u_ in kay[:8]:
                st.markdown(f"- [{t_}]({u_})")
        else:
            st.error("Yanıt alınamadı."); st.code(md)

# ---------------- YAPAY ZEKA ----------------
with tabs[6]:
    st.markdown("Tüm motor çıktıları yapay zekaya verilir; derin, güncel bir analiz ve puanlama üretir.")
    if st.button("🧠 Derin analizi başlat", key="derin_ai"):
        sis = ("Sen kıdemli bir BIST hisse analisti ve risk denetçisisin. Sadece verilen veriyi kullan, veri uydurma, Türkçe ve sade yaz. Çıktıyı şu başlıklarla ver: "
               "1) Özet: şirket ve durum, 3-4 cümle. "
               "2) Puanlama (hepsi 100 üzerinden, kısa gerekçeli): Genel puan, Temel puan, Teknik puan, Değerleme puanı, Güven/Risk puanı. "
               "3) Sistem sinyali: verideki MotorSinyal ve Sinyal değerlerini aynen aktar ve neden böyle olduğunu açıkla; kendi al/sat çağrını yapma, bunun yerine 'model eğilimi' olarak Olumlu, Nötr, Olumsuz veya Riskli de. "
               "4) Temel durum: kârlılık, borç, nakit, büyüme, kalite; her satırda rakam ve neden. "
               "5) Çarpanlar ve adil değer: F/K, PD/DD, FD/FAVÖK, adil değer, iskonto/prim, 12 ay model hedefi, değerleme yöntemlerinin tutarlılığı. "
               "6) Teknik durum ve formasyon: trend, RSI/ADX, destek-direnç, formasyonlar, zarar-kes referansları. "
               "7) Olumlu yönler (madde madde). 8) Uyarılar ve riskler (madde madde, her birinin nedeni). "
               "9) Olması gerekenler: hissenin daha sağlıklı sayılması için hangi göstergelerin hangi seviyeye gelmesi gerekir. "
               "10) Takip edilecekler: izlenmesi gereken seviyeler ve gelişmeler. "
               "Kesin fiyat hedefi veya yatırım tavsiyesi verme; sondaki tek cümlede bunun model çıktısı olduğunu belirt. En fazla 900 kelime.")
        with st.spinner("Derin analiz hazırlanıyor..."):
            yan, md, kay = gemini(sis, paket_olustur(), arama=False, tavan=8000)
        if yan:
            st.caption(f"Model: {md}"); st.markdown(yan)
        else:
            st.error("Yapay zeka yanıt vermedi."); st.code(md)
    st.caption("Yatırım tavsiyesi değildir. Geçmiş performans geleceği garanti etmez. KAP, AKD ve takas bilgisini elle teyit et.")
