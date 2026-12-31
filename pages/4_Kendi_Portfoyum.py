import streamlit as st, pandas as pd, numpy as np, os, gzip, shutil, datetime as dt
import engine as E
import kalite as K
import sinyal as SG

_GZ = os.path.join(E.BASE, "bist.db.gz")
if os.path.exists(_GZ) and (not os.path.exists(E.DB) or os.path.getmtime(_GZ) > os.path.getmtime(E.DB)):
    with gzip.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o:
        shutil.copyfileobj(_f, _o)
E.db().close()

st.set_page_config(page_title="Kendi Portföyüm", layout="wide")
import kilit as _KL
_KL.kur()
st.title("🧺 Kendi Portföyüm")
st.caption("Hisseleri kendin seçersin; motorlar ve yapay zeka portföyünü puanlar ve yorumlar. Bu bir model çıktısıdır, yatırım tavsiyesi değildir.")


@st.cache_data(ttl=1800, show_spinner="Motorlar çalışıyor...")
def evren():
    S = E.all_scores()
    if S is None or S.empty:
        return pd.DataFrame()
    try:
        Q = K.load_all()
    except Exception:
        Q = pd.DataFrame()
    kol = ["Kalite", "Altman", "AltmanBolge", "Piotroski", "Beneish", "BeneishDurum", "Nakit", "FK", "PDDD", "Buyume", "KarBuyume",
           "EPS", "BVPS", "ROEraw", "Payout"] + SG.NEWC
    if len(Q) and "Sembol" in Q:
        S = S.drop(columns=[c for c in kol if c in S.columns])
        S = S.merge(Q[["Sembol"] + [c for c in kol if c in Q]], on="Sembol", how="left")
    for c in kol:
        if c not in S:
            S[c] = np.nan
    S["VeriGuveni"] = np.where(S.FK.notna() | S.ROEraw.notna(), 50.0, 30.0)
    S["GuvenlikMarji"] = np.nan
    return SG.motor(S)


def hazirla(S, enf):
    S = S.copy()
    num = lambda c: pd.to_numeric(S[c], errors="coerce") if c in S else pd.Series(np.nan, index=S.index)
    fk = num("FK").where(num("FK") > 0); pdd = num("PDDD").where(num("PDDD") > 0)
    banka = S.Sektor.astype(str).str.contains("Banka", case=False, na=False)
    bd = SG.blend([(100 - SG.lin(pdd, 0.7, 2.5), 1.2), (100 - SG.lin(fk, 3, 10), 1.0), (SG.lin(num("ROEraw") * 100, 10, 35), 1.0)])
    S["DegerMutlak"] = S.DegerPuan.where(~banka, bd)
    S["DegerMutlak"] = S["DegerMutlak"].where(~banka | bd.notna(), S.DegerPuan)
    ham = SG.blend([(100 - SG.lin(fk, 3, 30), 1.0), (100 - SG.lin(pdd, 0.5, 6), 1.0)])
    S["_h"] = ham
    gs = S.groupby("Sektor")["_h"]
    yuz = gs.rank(pct=True) * 100
    uygun = gs.transform("count") >= 5
    S["DegerPuan"] = np.where(uygun & yuz.notna() & S.DegerMutlak.notna(), 0.6 * S.DegerMutlak + 0.4 * yuz, S.DegerMutlak)
    S["DegerPuan"] = pd.to_numeric(S["DegerPuan"], errors="coerce").round(1)
    g = num("Buyume"); kg = num("KarBuyume")
    rg = ((1 + g) / (1 + enf) - 1) * 100; rk = ((1 + kg) / (1 + enf) - 1) * 100
    S["BuyumePuan"] = SG.blend([(SG.lin(rg, -10, 40), 1.0), (SG.lin(rk, -20, 60), 0.8)]).round(1)
    mot = ["TeknikPuan", "DegerPuan", "KalitePuan", "BuyumePuan", "RiskPuan"]
    M = S[mot].apply(pd.to_numeric, errors="coerce")
    S["Celiski"] = (M.max(axis=1) - M.min(axis=1)).where(M.notna().sum(axis=1) >= 2)
    S["SinyalHam"] = SG.blend([(S.TeknikPuan, 0.30), (S.DegerPuan, 0.25), (S.KalitePuan, 0.20), (S.BuyumePuan, 0.10), (S.RiskPuan, 0.15)])
    S["SinyalPuan"] = (S.SinyalHam - 0.25 * (S.Celiski.fillna(0) - 40).clip(lower=0)).round(1)
    S["DegerlemeEtiket"] = np.select([S.DegerPuan.isna(), S.DegerPuan >= 65, S.DegerPuan <= 35], ["Veri yok", "Ucuz", "Pahalı"], "Makul")
    sp, tp, vg = S.SinyalPuan, S.TeknikPuan, S.VeriGuveni.fillna(0); kirmizi = S.Nakit.eq("Kırmızı")
    cond = [sp.isna(),
            (sp >= 75) & (tp >= 60) & (vg >= 40) & ~kirmizi & (S.DegerlemeEtiket != "Pahalı"),
            (sp >= 62) & (tp >= 50) & (vg >= 35) & ~kirmizi,
            (sp < 38) | (kirmizi & (tp < 45)),
            (sp < 48) & (tp < 45)]
    S["MotorSinyal"] = np.select(cond, ["Veri yok", "GÜÇLÜ AL", "AL", "SAT", "AZALT"], "TUT")
    def why(r):
        pos, neg = [], []
        for n, k in [("Teknik", "TeknikPuan"), ("Değerleme", "DegerPuan"), ("Kalite", "KalitePuan"), ("Büyüme", "BuyumePuan"), ("Risk", "RiskPuan")]:
            v = r[k]
            if pd.notna(v): (pos if v >= 65 else neg if v <= 35 else []).append(f"{n} {v:.0f}")
        if r.Nakit == "Kırmızı": neg.append("nakit riski kırmızı")
        if pd.notna(r.RSI) and r.RSI > 75: neg.append(f"RSI {r.RSI:.0f} aşırı alım")
        if pd.notna(r.Celiski) and r.Celiski > 60: neg.append(f"motorlar çelişiyor (fark {r.Celiski:.0f})")
        return ("+ " + ", ".join(pos) if pos else "") + (" | − " + ", ".join(neg) if neg else "")
    S["Gerekce"] = S.apply(why, axis=1)
    return S


def korelasyon(semboller):
    try:
        cl = {}
        for s_ in semboller:
            d_ = E.prices(s_)
            cl[s_] = d_["close"].tail(90)
        R = pd.DataFrame(cl).pct_change().dropna()
        if R.shape[1] < 2 or len(R) < 20:
            return np.nan
        k = R.corr().values
        return float(k[np.triu_indices_from(k, 1)].mean())
    except Exception:
        return np.nan



with st.sidebar:
    st.header("Ayarlar")
    enf = st.slider("Enflasyon varsayımı (%)", 0, 80, 30) / 100
    esik = st.slider("Motor olumlu eşiği (puan)", 40, 70, 50)
    if st.button("Yenile"):
        evren.clear(); st.rerun()

S = evren()
if S is None or S.empty:
    st.warning("Veri yok. Önce veri güncellemesi çalışmalı.")
    st.stop()
S = hazirla(S, enf)
S = S.drop_duplicates("Sembol").set_index("Sembol", drop=False)
mot = ["TeknikPuan", "DegerPuan", "KalitePuan", "BuyumePuan", "RiskPuan"]
for c_ in mot:
    S[c_] = pd.to_numeric(S[c_], errors="coerce")
S["UzlasiOlumlu"] = sum((S[c_] >= esik).astype(int) for c_ in mot)

st.subheader("1) Hisselerini seç")
sec_ = st.multiselect("Portföydeki hisseler", sorted(S.index), default=st.session_state.get("kp_sec", []), key="kp_sec")
if not sec_:
    st.info("Yukarıdan en az bir hisse seç.")
    st.stop()

st.subheader("2) Adet ve maliyet (isteğe bağlı)")
st.caption("Adet boş bırakılırsa hisseler eşit ağırlıklı sayılır. Maliyet girersen kâr/zarar da hesaplanır.")
eski = st.session_state.get("kp_tablo")
T0 = pd.DataFrame({"Sembol": sec_, "Adet": np.nan, "Maliyet": np.nan})
if isinstance(eski, pd.DataFrame):
    T0 = T0.drop(columns=["Adet", "Maliyet"]).merge(eski[["Sembol", "Adet", "Maliyet"]], on="Sembol", how="left")
T = st.data_editor(T0, hide_index=True, use_container_width=True, disabled=["Sembol"], key="kp_editor",
                   column_config={"Adet": st.column_config.NumberColumn("Adet (lot)", min_value=0.0, step=1.0),
                                  "Maliyet": st.column_config.NumberColumn("Ort. maliyet (TL)", min_value=0.0, format="%.2f")})
st.session_state["kp_tablo"] = T

yuk = st.file_uploader("Kayıtlı portföyü yükle (CSV)", type=["csv"])
if yuk is not None and st.session_state.get("kp_yuklenen") != yuk.name:
    try:
        Y = pd.read_csv(yuk)
        Y = Y[Y.Sembol.isin(S.index)]
        st.session_state["kp_yuklenen"] = yuk.name
        st.session_state["kp_tablo"] = Y[["Sembol", "Adet", "Maliyet"]]
        st.session_state["kp_sec"] = list(Y.Sembol)
        st.rerun()
    except Exception as ex:
        st.error(f"Dosya okunamadı: {ex}")
st.download_button("Portföyü CSV olarak kaydet", T.to_csv(index=False).encode("utf-8"), "portfoyum.csv", "text/csv")

P = S.loc[T.Sembol].copy()
P["Adet"] = T.Adet.values; P["Maliyet"] = T.Maliyet.values
deger = (P.Adet * P.Fiyat)
P["Agirlik"] = (deger / deger.sum() * 100) if deger.notna().all() and deger.sum() > 0 else 100 / len(P)
P["Agirlik"] = P.Agirlik.round(1)
P["KZ"] = ((P.Fiyat / P.Maliyet - 1) * 100).where(P.Maliyet > 0).round(1)

st.subheader("📦 Portföyün")
gos = P[["Sembol", "Sektor", "Fiyat", "Agirlik", "KZ", "SinyalPuan", "UzlasiOlumlu", "TeknikPuan", "DegerPuan", "KalitePuan",
         "BuyumePuan", "RiskPuan", "MotorSinyal", "RSI", "ATRyuzde"]].copy()
gos.columns = ["Sembol", "Sektör", "Fiyat", "Ağırlık %", "K/Z %", "Bileşik puan", "Olumlu motor", "Teknik", "Değerleme", "Kalite",
               "Büyüme", "Risk", "Motor sinyali", "RSI", "ATR %"]
st.dataframe(gos.round(1), hide_index=True, use_container_width=True)
g1, g2 = st.columns(2)
g1.bar_chart(P.set_index("Sembol")["Agirlik"])
g2.bar_chart(P.groupby("Sektor")["Agirlik"].sum())
w = P.Agirlik / P.Agirlik.sum()
ort = lambda c_: float((P[c_] * w).sum(skipna=True) / w[P[c_].notna()].sum()) if P[c_].notna().any() else float("nan")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Ağırlıklı 1 ay (geçmiş)", f"%{ort('G1A'):.1f}")
m2.metric("Ağırlıklı 3 ay (geçmiş)", f"%{ort('G3A'):.1f}")
m3.metric("Ağırlıklı ATR %", f"{ort('ATRyuzde'):.1f}")
m4.metric("Ortalama bileşik puan", f"{ort('SinyalPuan'):.0f}")
kor = korelasyon(list(P.Sembol)) if len(P) > 1 else np.nan
n1, n2, n3 = st.columns(3)
n1.metric("Ortalama ikili korelasyon (90 gün)", "-" if pd.isna(kor) else f"{kor:.2f}")
n2.metric("En büyük sektör payı", f"%{P.groupby('Sektor')['Agirlik'].sum().max():.0f}")
n3.metric("Ortalama motor çelişkisi", f"{ort('Celiski'):.0f}")
st.caption("Geçmiş getiriler bilgi amaçlıdır; portföyün geleceği hakkında vaat içermez. Enflasyon nominal getirileri şişirir.")

st.subheader("🔬 Hisse notları")
for _, r in P.iterrows():
    with st.expander(f"{r.Sembol} · %{r.Agirlik:.1f} · puan {r.SinyalPuan:.0f}"):
        st.write(r.Gerekce or "-")
        st.write(f"Olumlu motor: {int(r.UzlasiOlumlu)}/5 · Motor sinyali: {r.MotorSinyal} · RSI {r.RSI:.0f} · "
                 f"Risk referansı (2×ATR altı): {r.Fiyat * (1 - 2 * r.ATRyuzde / 100):.2f} TL")

st.subheader("🤖 Yapay zeka puanlaması")
gk = st.secrets.get("GEMINI_API_KEY") if hasattr(st, "secrets") else None
if not gk:
    st.caption("Yapay zeka yorumu için Streamlit Secrets bölümüne GEMINI_API_KEY ekli olmalı.")
elif st.button("Portföyümü yapay zekaya puanlat ve yorumlat"):
    P2 = P.copy(); P2["Stop2ATR"] = P2.Fiyat * (1 - 2 * P2.ATRyuzde / 100)
    kol_ = ["Sembol", "Sektor", "Agirlik", "KZ", "SinyalPuan", "TeknikPuan", "DegerPuan", "KalitePuan", "BuyumePuan", "RiskPuan", "Celiski",
            "FK", "PDDD", "ROEraw", "PiyasaDeg", "IslemHacmi", "RSI", "ATRyuzde", "Stop2ATR", "G1A", "G3A", "Gerekce"]
    kors = "hesaplanamadı" if pd.isna(kor) else f"{kor:.2f}"
    paket = (f"Kullanıcının kendi seçtiği BIST portföyü ({len(P)} hisse). Ortalama ikili korelasyon (90 gün): {kors}. Enflasyon varsayımı %{enf*100:.0f}. "
             "Ağırlık, adet girildiyse piyasa değerine göre, girilmediyse eşittir. KZ, kullanıcının girdiği maliyete göre yüzde kâr/zarardır. "
             "PiyasaDeg TL, IslemHacmi milyon TL, Stop2ATR risk referansıdır.\n" + P2[[k_ for k_ in kol_ if k_ in P2]].round(2).to_csv(index=False))
    sis = ("Sen portföy risk denetçisisin. Sadece verilen veriyi kullan, veri uydurma, Türkçe ve sade yaz. Çıktıyı şu başlıklarla ver: "
           "1) Genel puan: 100 üzerinden tek puan ve tek cümle gerekçe. "
           "2) Alt puanlar (her biri 10 üzerinden, kısa gerekçeli): Çeşitlendirme (sektör dağılımı, korelasyon, hisse sayısı), Risk/oynaklık, "
           "Motor uyumu, Değerleme ve kalite, Büyüme ve getiri sürdürülebilirliği, Veri güvenilirliği. "
           "3) Güçlü yönler: en çok 3 madde. "
           "4) Eksikler ve zayıf noktalar: yoğunlaşma, tek hisse ağırlığı, eksik sektör, zayıf veya çelişkili hisseler, eksik veri; hisse bazında belirt. "
           "5) Hisse hisse kısa yorum: her hisse için tek satır. "
           "6) Portföyün dengesini iyileştirmek için dikkat edilebilecek genel noktalar. "
           "Al/sat çağrısı, kesin fiyat hedefi veya yatırım tavsiyesi verme; bunun model çıktısı olduğunu en sonda tek cümleyle belirt. En fazla 600 kelime.")
    import requests
    hdr = {"x-goog-api-key": gk, "Content-Type": "application/json"}
    adaylar = [st.secrets.get("GEMINI_MODEL")] if st.secrets.get("GEMINI_MODEL") else []
    adaylar += ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    govde = {"systemInstruction": {"parts": [{"text": sis}]}, "contents": [{"parts": [{"text": paket}]}],
             "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4000}}
    yan = None; hatalar = []
    for m in adaylar:
        rr = None
        try:
            rr = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", headers=hdr, json=govde, timeout=90).json()
            yan = "".join(p.get("text", "") for p in rr["candidates"][0]["content"]["parts"])
            if yan.strip():
                st.caption(f"Model: {m}"); break
            hatalar.append(f"{m}: boş yanıt")
        except Exception as ex:
            hata = rr.get("error", {}).get("message", "") if isinstance(rr, dict) else ""
            hatalar.append(f"{m}: {hata or ex}")
            yan = None
    if yan and yan.strip():
        st.markdown(yan)
    else:
        st.error("Yapay zeka yanıt vermedi.")
        for h_ in hatalar:
            st.code(h_)
