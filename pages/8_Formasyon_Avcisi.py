import streamlit as st, pandas as pd, numpy as np
import engine as E
import formasyon as FM
import grafik as GR
import radar as RD
import kilit as KL

st.set_page_config(page_title="Formasyon Avcısı", layout="wide", page_icon="📐")
KL.kur()
st.title("📐 Formasyon Avcısı")
st.caption("BIST'in tamamını günlük ve haftalık tarar; dönüş formasyonlarını oluşuyor, kırılıma yakın, teyitli ve bozuldu olarak sınıflar. Grafikte formasyonun seviyelerini otomatik çizer. Model çıktısıdır, yatırım tavsiyesi değildir.")


@st.cache_data(ttl=1800, show_spinner="BIST taranıyor, formasyonlar aranıyor...")
def tara(tf):
    rows = []
    taranan = 0
    hatalar = []
    for s in list(E.SYMBOLS):
        try:
            df = E.prices(s)
            if df is None or len(df) < 120:
                continue
            d = E.indicators(df) if tf == "Günlük" else RD.haftalik(df)
            if d is None or len(d) < 60:
                continue
            taranan += 1
            c = float(d.close.iloc[-1])
            for p in FM.detect(d, tf):
                rows.append(dict(Sembol=s, Fiyat=round(c, 2), Zaman=tf, Formasyon=p["Formasyon"], Yon=p["Yon"], Durum=p["Durum"],
                                 Guven=p["Guven"], Seviye=p["Seviye"], Hedef=p["Hedef"], Iptal=p["Iptal"], Oncelik=p["Oncelik"], Aciklama=p["Aciklama"]))
        except Exception as ex:
            hatalar.append(f"{s}: {type(ex).__name__}: {str(ex)[:90]}")
    return pd.DataFrame(rows), taranan, hatalar


sek = st.radio("Zaman dilimi", ["Günlük", "Haftalık", "İkisi"], horizontal=True, index=0)
tf_list = ["Günlük", "Haftalık"] if sek == "İkisi" else [sek]
sonuc = [tara(t) for t in tf_list]
P = pd.concat([x[0] for x in sonuc], ignore_index=True) if sonuc else pd.DataFrame()
_tar = sum(x[1] for x in sonuc); _hat = [h for x in sonuc for h in x[2]]
st.caption(f"{len(list(E.SYMBOLS))} hisseden {_tar} tanesi tarandı, {len(P)} formasyon kaydı çıktı." + (f" {len(_hat)} hissede hata oluştu." if _hat else ""))

if P.empty:
    st.warning("Formasyon bulunamadı. Aşağıdaki bilgiler nedenini gösterir.")
    if _tar == 0:
        st.error("Hiç hisse taranamadı: fiyat verisi 120 bardan kısa veya boş. Ana sayfada 'Şimdi güncelle'ye bas, sonra tekrar dene.")
    elif _hat:
        st.code("\n".join(_hat[:10]))
        st.caption("Yukarıdaki hatalar tarama sırasında oluştu. Bana bu metni gönder, düzelteyim.")
    else:
        st.info("Veri tarandı ama seçili zaman diliminde kurala uyan formasyon çıkmadı. Zaman dilimini değiştir veya veriyi güncelle.")
    st.stop()

tey = int((P.Durum == "Kırılım (teyitli)").sum()); yak = int((P.Durum == "Kırılıma yakın").sum())
olu = int((P.Durum == "Oluşuyor").sum()); boz = int((P.Durum == "Bozuldu").sum())
m1, m2, m3, m4 = st.columns(4)
m1.metric("Teyitli kırılım", tey); m2.metric("Kırılıma yakın", yak); m3.metric("Oluşuyor", olu); m4.metric("Bozuldu", boz)

with st.expander("Süzgeçler", expanded=True):
    a1, a2, a3 = st.columns(3)
    sirali = [FM.ADLAR[i] for i in sorted(FM.ADLAR)]
    fs = a1.multiselect("Formasyon", sirali, default=sirali[:6], key="fs")
    fy = a2.multiselect("Yön", ["Yükseliş", "Düşüş"], default=["Yükseliş", "Düşüş"], key="fy")
    fd = a3.multiselect("Durum", ["Kırılım (teyitli)", "Kırılıma yakın", "Oluşuyor", "Bozuldu"], default=["Kırılım (teyitli)", "Kırılıma yakın"], key="fd")
    b1, b2 = st.columns(2)
    fg = b1.slider("En az güven", 0, 95, 50, key="fg"); fz = b2.number_input("En az işlem gören hisse sayısı", 0, 500, 0, key="fz")

F = P[P.Formasyon.isin(fs) & P.Yon.isin(fy) & P.Durum.isin(fd) & (P.Guven >= fg)]
if not F.empty:
    F = F.sort_values(["Oncelik", "Guven"], ascending=[True, False])

st.markdown("### Bulunan formasyonlar")
if F.empty:
    st.info("Bu süzgeçlere uyan formasyon yok. Eşiği düşür veya durum seçeneklerini genişlet.")
else:
    def et(p):
        if p.Durum == "Bozuldu": return "🔴", "#dc2626"
        if p.Durum == "Kırılım (teyitli)": return ("🟢", "#16a34a") if p.Yon == "Yükseliş" else ("🔴", "#dc2626")
        if p.Durum == "Kırılıma yakın": return "🟡", "#d97706"
        return "⚪", "#6b7280"
    h = ["<table style='width:100%;border-collapse:collapse;font-size:0.86rem'>",
         "<tr style='text-align:left;color:#6b7280;font-size:0.76rem'><th style='padding:5px'>Hisse</th><th style='padding:5px'>Formasyon</th><th style='padding:5px'>Yön</th><th style='padding:5px'>Durum</th><th style='padding:5px'>Güven</th><th style='padding:5px'>Boyun</th><th style='padding:5px'>Hedef</th><th style='padding:5px'>İptal</th></tr>"]
    for i_, row_ in F.head(60).iterrows():
        ik, rk = et(row_)
        h.append(f"<tr style='border-top:1px solid #eef0f2'><td style='padding:5px;font-weight:700'>{row_.Sembol}</td><td style='padding:5px'>{row_.Formasyon}</td><td style='padding:5px'>{row_.Yon}</td>"
                 f"<td style='padding:5px;color:{rk};font-weight:600'>{ik} {row_.Durum}</td><td style='padding:5px'>{row_.Guven}</td>"
                 f"<td style='padding:5px'>{'-' if pd.isna(row_.Seviye) else f'{row_.Seviye:.2f}'}</td><td style='padding:5px'>{'-' if pd.isna(row_.Hedef) else f'{row_.Hedef:.2f}'}</td>"
                 f"<td style='padding:5px'>{'-' if pd.isna(row_.Iptal) else f'{row_.Iptal:.2f}'}</td></tr>")
    h.append("</table>")
    st.markdown("".join(h), unsafe_allow_html=True)
    st.caption(f"{len(F)} kayıt. Sıralama önceliğine göre: Ters OBO, OBO, Çift dip, Çift tepe, Düşen takoz, Yükselen takoz ve diğerleri. Güven puanı kural tabanlıdır, kesinlik değildir.")

st.markdown("### Hisse detayı ve grafik")
hisseler = sorted(F.Sembol.unique()) if not F.empty else sorted(P.Sembol.unique())
sec = st.selectbox("Hisse", hisseler, key="fav_hisse")
df = E.prices(sec)
d = E.indicators(df) if sek != "Haftalık" else RD.haftalik(df)
pl = FM.detect(d, "Günlük" if sek != "Haftalık" else "Haftalık")
sec_set = {k for k in GR.SECENEKLER if k in ["Mum", "Hacim", "EMA 20", "EMA 50", "Bollinger", "Destek/Direnç", "Formasyonlar", "RSI", "Hacim"]}
if "Formasyonlar" not in sec_set:
    sec_set.add("Formasyonlar")
fig = GR.ciz(d, sec, 160, sec_set, formasyon=pl if pl else None)
for p in (pl or [])[:2]:
    pts = p.get("Noktalar") or []
    if len(pts) >= 2:
        renk = "#16a34a" if p["Yon"] == "Yükseliş" else "#dc2626"
        fig.add_trace(__import__("plotly.graph_objects", fromlist=["go"]).Scatter(x=[a for a, _ in pts], y=[b for _, b in pts], mode="lines+markers",
                                                                                  line=dict(color=renk, width=2, dash="dot"), marker=dict(size=6, color=renk),
                                                                                  name=p["Formasyon"] + " iskeleti", hoverinfo="skip"), row=1, col=1)
st.plotly_chart(fig, use_container_width=True, config=GR.config())
st.caption("Noktalı çizgi formasyonun iskeletidir: omuzlar/dipler ve boyun seviyesi. Yatay çizgiler boyun, hedef ve iptal seviyeleridir. Model sinyalidir, yatırım tavsiyesi değildir.")

st.markdown("### 🧠 Sade yorum")
try:
    T = FM.teyitler(d)
except Exception as _ex:
    T = []
    st.caption(f"Ek teyitler hazırlanamadı: {type(_ex).__name__}")
if pl:
    for p in pl[:3]:
        st.markdown(f"**{p['Formasyon']} · {p['Yon']} · {p['Durum']}** (güven {p['Guven']}/100)")
        st.markdown(p["Aciklama"])
    ilk = pl[0]
    if ilk["Durum"] == "Kırılım (teyitli)":
        st.success(f"{ilk['Formasyon']} teyit edildi. Hedef yaklaşık {ilk['Hedef']:.2f}; iptal seviyesi {ilk['Iptal']:.2f}. Bu seviyenin diğer tarafına kapanış fikri bozar.")
    elif ilk["Durum"] == "Kırılıma yakın":
        st.warning(f"{ilk['Formasyon']} neredeyse tamam. {ilk['Seviye']:.2f} üzerinde (veya yönüne göre altında) hacimli kapanış teyit olur; teyitsiz giriş erken olur.")
    elif ilk["Durum"] == "Bozuldu":
        st.error(f"{ilk['Formasyon']} bozuldu; iptal seviyesi {ilk['Iptal']:.2f} aşıldı. Bu formasyon artık geçerli değil.")
    else:
        st.info(f"{ilk['Formasyon']} hâlâ oluşuyor. Boyun çizgisi {ilk['Seviye']:.2f}; kırılım gelmeden sinyal sayılmaz.")
else:
    st.info("Bu hissede seçili zaman diliminde geçerli formasyon yok.")

st.markdown("**Ek teyitler**")
for ad, yn, ac in T:
    st.markdown(f"- {ad}: {yn} · {ac}")
uy = sum(1 for _, y, _ in T if y.startswith("🟢")) - sum(1 for _, y, _ in T if y.startswith("🔴"))
if not T:
    st.info("Ek teyit verisi bu hissede üretilemedi.")
elif uy >= 2:
    st.success("Teyitler çoğunlukla yükseliş yönünde; formasyonla uyumlu.")
elif uy <= -2:
    st.error("Teyitler çoğunlukla düşüş yönünde; formasyonla çelişiyor olabilir.")
else:
    st.warning("Teyitler karışık; net bir yön yok.")
st.caption("Tüm çıktılar kural tabanlıdır, yatırım tavsiyesi değildir. Formasyonlar sonradan da bozulabilir; iptal seviyesini takip et.")
