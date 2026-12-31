import streamlit as st, pandas as pd, numpy as np, os, gzip, shutil
import engine as E
import kalite as K
import sinyal as SG
import patterns as PTN
import valuation as VAL

_GZ = os.path.join(E.BASE, "bist.db.gz")
if os.path.exists(_GZ) and (not os.path.exists(E.DB) or os.path.getmtime(_GZ) > os.path.getmtime(E.DB)):
    with gzip.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o:
        shutil.copyfileobj(_f, _o)
E.db().close()

st.set_page_config(page_title="Piyasa Tarama Merkezi", layout="wide", page_icon="🧭")
import kilit as _KL
_KL.kur()
import kar_tarama as KT
st.title("🧭 Piyasa Tarama Merkezi")
st.caption("Tüm evren tek yerde taranır: değer ve büyüme hisseleri, bilanço kâr/zarar durumu ve sınıf listeleri. "
           "Kural tabanlı model çıktısıdır; yatırım tavsiyesi değildir.")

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



with st.sidebar:
    st.header("Tarama ayarları")
    enf = st.slider("Enflasyon varsayımı (%)", 0, 80, 30) / 100
    minhacim = st.number_input("En az günlük hacim (milyon TL)", 0.0, 1000.0, 5.0, 1.0)
    if st.button("Yenile"):
        evren.clear(); st.rerun()

S, V, PT = evren()
if S is None or S.empty or "Sektor" not in S.columns:
    st.warning("Veri yok. Ana sayfada soldan 'Şimdi güncelle'ye bas.")
    st.stop()

N = lambda c: pd.to_numeric(S[c], errors="coerce") if c in S else pd.Series(np.nan, index=S.index)
S["ReelGelir"] = ((1 + N("Buyume")) / (1 + enf) - 1) * 100
S["ReelKar"] = ((1 + N("KarBuyume")) / (1 + enf) - 1) * 100
muh = S.BeneishDurum.astype(str).str.contains("Risk|Şüphe|Manip", case=False, na=False)
kirmizi = S.Nakit.eq("Kırmızı")
hacim_ok = N("IslemHacmi") >= minhacim

tuzak = muh | (kirmizi & (N("KalitePuan") < 35))
yetersiz = N("VeriGuveni") < 40
kp = N("KararPuan"); sp = N("SinyalPuan")
S["Sinif"] = np.select(
    [yetersiz, tuzak,
     (kp >= 75) & (sp >= 62) & S.MotorSinyal.isin(["GÜÇLÜ AL", "AL"]) & (N("VeriGuveni") >= 60),
     kp >= 70,
     (kp >= 50) & (N("GuvenlikMarji") >= 20) & (N("RSI") < 60),
     kp >= 58, kp >= 45],
    ["Veri yetersiz", "Tuzak şüphesi", "Çok güçlü aday", "Güçlü aday", "Kademeli alım bölgesi", "Takip et", "Bekle"], "Uzak dur")

S["_deger"] = (N("DegerPuan") >= 55) & (N("GuvenlikMarji") >= 20) & (N("KalitePuan") >= 45) & ~kirmizi & ~muh & hacim_ok & (N("VeriGuveni") >= 50)
S["_buyume"] = (N("BuyumePuan") >= 60) & (S.ReelGelir > 0) & ((S.ReelKar > 0) | S.ReelKar.isna()) & (N("KalitePuan") >= 40) & ~kirmizi & ~muh \
    & S.EMA200ustu.fillna(False).astype(bool) & hacim_ok & (N("VeriGuveni") >= 50)


def tablo(D, ekstra=()):
    X = pd.DataFrame({
        "Sembol": D.Sembol, "Ad": D.get("Ad", D.Sembol).astype(str).str.slice(0, 28), "Sektör": D.Sektor, "Fiyat": D.Fiyat.round(2),
        "Karar puanı": D.KararPuan.round(0), "Sınıf": D.Sinif, "Sinyal": D.MotorSinyal,
        "Makul değer": pd.to_numeric(D.get("MakulDeger"), errors="coerce").round(2), "Güvenlik marjı %": pd.to_numeric(D.get("GuvenlikMarji"), errors="coerce").round(0),
        "F/K": pd.to_numeric(D.FK, errors="coerce").round(1), "PD/DD": pd.to_numeric(D.PDDD, errors="coerce").round(2),
        "ROE %": (pd.to_numeric(D.ROEraw, errors="coerce") * 100).round(0), "Reel gelir büy. %": D.ReelGelir.round(0), "Kalite": D.Kalite, "RSI": D.RSI.round(0),
    })
    for k_ in ekstra:
        X[k_[0]] = k_[1]
    return X.reset_index(drop=True)


def goster(X, anahtar):
    try:
        ev = st.dataframe(X, hide_index=True, use_container_width=True, on_select="rerun", selection_mode="single-row", key="tbl_" + anahtar)
        if ev and ev.selection.rows:
            st.session_state["hizli"] = X.iloc[ev.selection.rows[0]]["Sembol"]
    except TypeError:
        st.dataframe(X, hide_index=True, use_container_width=True)


t1, t2, t3, t4 = st.tabs(["💎 Değer ve büyüme", "📑 Bilanço kâr / zarar", "🗂️ Sınıf listeleri", "🔬 Hızlı derin analiz"])

# ------------- DEĞER / BÜYÜME -------------
with t1:
    a, b = st.columns(2)
    a.metric("Değer-yatırım hisseleri", int(S["_deger"].sum())); b.metric("Büyüme hisseleri", int(S["_buyume"].sum()))
    st.markdown("### 💎 Değer ve yatırım hisseleri")
    st.caption("Kural: değerleme puanı ≥55, adil değere göre güvenlik marjı ≥%20, kalite puanı ≥45, nakit riski kırmızı değil, muhasebe riski yok, "
               "hacim ve veri güveni yeterli. Güvenlik marjı %60'ı aşıyorsa model hatası olabilir; KAP'tan doğrula.")
    D = S[S["_deger"]].sort_values("KararPuan", ascending=False)
    if D.empty:
        st.info("Bu kurallarla değer hissesi bulunamadı.")
    else:
        goster(tablo(D, [("Not", np.where(D.GuvenlikMarji > 60, "Marj çok yüksek: doğrula", ""))]), "deger")
    st.markdown("### 🚀 Büyüme hisseleri")
    st.caption(f"Kural: büyüme puanı ≥60, enflasyondan (%{enf*100:.0f}) arındırılmış gelir büyümesi pozitif, kâr büyümesi pozitif (varsa), kalite ≥40, "
               "fiyat EMA200 üstünde, nakit riski kırmızı değil.")
    G = S[S["_buyume"]].sort_values("BuyumePuan", ascending=False)
    if G.empty:
        st.info("Bu kurallarla büyüme hissesi bulunamadı.")
    else:
        goster(tablo(G, [("Reel kâr büy. %", G.ReelKar.round(0)), ("Büyüme puanı", G.BuyumePuan.round(0))]), "buyume")
    st.caption("Bir hisse hem değer hem büyüme listesinde çıkabilir. Geçmiş verilere dayalı model çıktısıdır.")

# ------------- BİLANÇO KÂR / ZARAR -------------
with t2:
    KR = KT.load_all()
    c1, c2 = st.columns([3, 1])
    c1.caption("Son açıklanan çeyrek net dönem kârı. Karşılaştırma önceki çeyrek ve geçen yılın aynı çeyreğiyle yapılır. "
               "Enflasyon muhasebesi (TMS 29) ve bazı hisselerde kümülatif raporlama rakamları etkileyebilir; kritik kararlar için KAP'tan doğrula.")
    if c2.button("🔄 Kâr/zarar verisini güncelle"):
        bar = st.progress(0.0, "Bilançolar alınıyor (10-15 dk sürebilir, ekranı açık tut)")
        KT.update(progress=lambda p, s: bar.progress(p, f"Bilanço: {s}"))
        bar.empty(); st.rerun()
    if KR.empty:
        st.info("Çeyreklik kâr/zarar verisi henüz yok. Sağdaki düğmeye bas ya da veri güncellemesinin (GitHub Actions) çalışmasını bekle.")
        e_ = N("EPS")
        st.markdown("**Geçici görünüm: son bilanço dönemi net kâr işareti (EPS)**")
        kr_ = S[e_ > 0].sort_values("KararPuan", ascending=False); zr_ = S[e_ <= 0].sort_values("KararPuan", ascending=False)
        x1, x2 = st.columns(2)
        x1.metric("Kâr açıklayan (EPS>0)", len(kr_)); x2.metric("Zarar açıklayan (EPS≤0)", len(zr_))
        sec_ = st.radio("Liste", ["Kâr açıklayanlar", "Zarar açıklayanlar"], horizontal=True, key="kz_gecici")
        goster(tablo(kr_ if sec_.startswith("Kâr") else zr_), "kz_g")
    else:
        K2 = KR.merge(S[["Sembol", "Ad", "Sektor", "Fiyat", "KararPuan", "MotorSinyal", "Sinif"]], on="Sembol", how="inner")
        q0, q1, q4 = K2.Q0, K2.Q1, K2.Yoy
        K2["Kategori"] = np.select(
            [(q0 > 0) & (q1 <= 0), (q0 < 0) & (q1 > 0), q0 > 0, q0 <= 0], ["Zarardan kâra geçen", "Kârdan zarara düşen", "Kâr açıklayan", "Zarar açıklayan"], "Belirsiz")
        K2["Kâr (mn ₺)"] = (K2.Q0 / 1e6).round(1); K2["Önceki çeyrek (mn ₺)"] = (K2.Q1 / 1e6).round(1); K2["Geçen yıl aynı çeyrek (mn ₺)"] = (K2.Yoy / 1e6).round(1)
        K2["Önceki çeyreğe göre %"] = np.where(K2.Q1 > 0, (K2.Q0 / K2.Q1 - 1) * 100, np.nan).round(0)
        K2["Yıllık %"] = np.where(K2.Yoy > 0, (K2.Q0 / K2.Yoy - 1) * 100, np.nan).round(0)
        gor = K2.Donem.value_counts().idxmax()
        st.caption(f"En çok hissenin son dönemi: {gor}. Veri güncelleme tarihi: {pd.to_datetime(K2.Guncelleme.max(), unit='s').strftime('%d.%m.%Y')}.")
        # kâr açıklayan = pozitif; zarardan kâra ve kârdan zarara ayrı
        gruplar = {
            "✅ Kâr açıklayanlar": K2[K2.Q0 > 0],
            "🔄 Zarardan kâra geçenler": K2[K2.Kategori == "Zarardan kâra geçen"],
            "📉 Kârdan zarara düşenler": K2[K2.Kategori == "Kârdan zarara düşen"],
            "🔴 Zarar açıklayanlar": K2[K2.Q0 < 0],
        }
        m_ = st.columns(4)
        for i_, (ad_, df_) in enumerate(gruplar.items()):
            m_[i_].metric(ad_, len(df_))
        sec_ = st.radio("Liste", list(gruplar), horizontal=True, key="kz_liste")
        L = gruplar[sec_].sort_values("Kâr (mn ₺)", ascending=sec_.startswith(("🔴", "📉")))
        X = L[["Sembol", "Ad", "Sektor", "Donem", "Kâr (mn ₺)", "Önceki çeyrek (mn ₺)", "Önceki çeyreğe göre %", "Geçen yıl aynı çeyrek (mn ₺)", "Yıllık %", "Fiyat", "KararPuan", "Sinif"]].copy()
        X.columns = ["Sembol", "Ad", "Sektör", "Dönem", "Net kâr (mn ₺)", "Önceki çeyrek", "Çeyreğe göre %", "Geçen yıl aynı çeyrek", "Yıllık %", "Fiyat", "Karar puanı", "Sınıf"]
        X["Ad"] = X.Ad.astype(str).str.slice(0, 28)
        goster(X.reset_index(drop=True), "kz")
        st.caption("Zarardan kâra geçiş: son çeyrek pozitif, önceki çeyrek sıfır veya negatif. Kârdan zarara düşüş: tersi.")

# ------------- SINIF LİSTELERİ -------------
with t3:
    SIRA = ["Çok güçlü aday", "Güçlü aday", "Kademeli alım bölgesi", "Takip et", "Bekle", "Uzak dur", "Tuzak şüphesi", "Veri yetersiz"]
    sayi = S.Sinif.value_counts()
    cols = st.columns(4)
    for i_, s_ in enumerate(SIRA):
        cols[i_ % 4].metric(s_, int(sayi.get(s_, 0)))
    sec_ = st.radio("Sınıf", [f"{s_} ({int(sayi.get(s_, 0))})" for s_ in SIRA], horizontal=True, key="sinif_sec")
    ad_s = sec_.rsplit(" (", 1)[0]
    L = S[S.Sinif == ad_s].sort_values("KararPuan", ascending=False)
    if L.empty:
        st.info("Bu sınıfta hisse yok.")
    else:
        goster(tablo(L, [("Neden", L.Gerekce)]), "sinif")
    with st.expander("Sınıflar nasıl belirleniyor?"):
        st.markdown(
            "- **Veri yetersiz:** veri güveni %40'ın altında.\n"
            "- **Tuzak şüphesi:** muhasebe riski (Beneish) var ya da nakit riski kırmızı ve kalite zayıf.\n"
            "- **Çok güçlü aday:** karar puanı ≥75, bileşik puan ≥62, motor sinyali AL/GÜÇLÜ AL, veri güveni ≥%60.\n"
            "- **Güçlü aday:** karar puanı ≥70.\n"
            "- **Kademeli alım bölgesi:** karar puanı ≥50, adil değere göre güvenlik marjı ≥%20 ve RSI 60'ın altında.\n"
            "- **Takip et:** karar puanı 58-70. **Bekle:** 45-58. **Uzak dur:** 45'in altı.\n\n"
            "Sınıflar sırayla uygulanır; hisse ilk uyduğu sınıfa girer. Skorlar aday daraltma aracıdır, yatırım tavsiyesi değildir.")

# ------------- HIZLI DERİN ANALİZ -------------
with t4:
    sem = sorted(S.Sembol)
    if "hizli" not in st.session_state or st.session_state["hizli"] not in sem:
        st.session_state["hizli"] = "THYAO" if "THYAO" in sem else sem[0]
    sec = st.selectbox("Hisse seç (listelerden satıra dokunarak da seçebilirsin)", sem, key="hizli")
    r = S[S.Sembol == sec].iloc[0]
    fv = pd.to_numeric(pd.Series([r.get("MakulDeger")]), errors="coerce").iloc[0]
    st.subheader(f"{sec} · {r.get('Ad', sec)}")
    st.caption(f"{r.Sektor} · veri tarihi {r.Tarih} · sınıf: {r.Sinif}")
    h = st.columns(5)
    h[0].metric("Fiyat", f"{r.Fiyat:.2f} ₺", f"%{r.Gunluk:+.2f}")
    h[1].metric("Karar puanı", f"{r.KararPuan:.0f}/100", str(r.Karar), delta_color="off")
    h[2].metric("Sinyal", str(r.MotorSinyal), str(r.Sinyal), delta_color="off")
    h[3].metric("Makul değer", "-" if pd.isna(fv) else f"{fv:.2f} ₺", None if pd.isna(r.get("GuvenlikMarji")) else f"%{r.GuvenlikMarji:.0f} marj", delta_color="off")
    h[4].metric("Veri güveni", f"%{r.VeriGuveni:.0f}")
    pz = [("Teknik", r.TeknikPuan), ("Değerleme", r.DegerPuan), ("Kalite", r.KalitePuan), ("Büyüme", r.BuyumePuan), ("Risk", r.RiskPuan)]
    for ad_, p in pz:
        p = pd.to_numeric(p, errors="coerce")
        c_a, c_b = st.columns([1, 4]); c_a.write(f"**{ad_}** {'-' if pd.isna(p) else f'{p:.0f}'}")
        if pd.notna(p):
            c_b.progress(int(max(0, min(100, p))))
    ok_, rk_, stop_ = SG.thesis(r)
    z1, z2 = st.columns(2)
    z1.success("✅ " + "\n\n✅ ".join(ok_) if ok_ else "Belirgin olumlu yön yok")
    z2.warning("⚠️ " + "\n\n⚠️ ".join(rk_) if rk_ else "Belirgin risk yok")
    if st.button("🔬 Tam derin analizi aç (grafik, yapay zeka, haber, kurum)"):
        st.session_state["derin_git"] = sec
        try:
            st.switch_page("pages/5_Hisse_Derin_Analiz.py")
        except Exception:
            st.info("Sol menüden 'Hisse Derin Analiz' sayfasını aç; seçtiğin hisse hazır gelecek.")
