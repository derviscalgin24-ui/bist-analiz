import streamlit as st, pandas as pd, numpy as np
import engine as E
import kalite as K
import os, gzip, shutil

_GZ = os.path.join(E.BASE, "bist.db.gz")
if os.path.exists(_GZ) and (not os.path.exists(E.DB) or os.path.getmtime(_GZ) > os.path.getmtime(E.DB)):
    with gzip.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o:
        shutil.copyfileobj(_f, _o)
E.db().close()

st.set_page_config(page_title="Bölünme / Bedelsiz Potansiyeli", layout="wide")
import kilit as _KL
_KL.kur()

st.title("✂️ Bölünme / Bedelsiz Potansiyeli")
st.caption("Kural tabanlı bir tarama aracıdır. Bölünme ve bedelsiz kararını şirket yönetimi ve SPK verir; bu skor tahmin değil, "
           "'fiyat yüksek ve bedelsiz kapasitesi geniş' olan hisseleri öne çıkarır. Yatırım tavsiyesi değildir.")


@st.cache_data(ttl=1800, show_spinner=False)
def hesapla():
    con = E.db()
    p = pd.read_sql("SELECT symbol, date, close, volume FROM prices WHERE date >= date('now','-420 day') ORDER BY symbol, date", con)
    con.close()
    q = K.load_all()
    rows = []
    for s, g in p.groupby("symbol"):
        g = g.dropna(subset=["close"])
        if len(g) < 30:
            continue
        son = float(g.close.iloc[-1])
        yil = float(g.close.iloc[-252]) if len(g) >= 252 else float(g.close.iloc[0])
        t20 = float((g.close * g.volume).tail(20).mean()) / 1e6
        rows.append(dict(Sembol=s, Fiyat=son, Getiri1Y=(son / yil - 1) * 100 if yil > 0 else np.nan, HacimMTL=t20))
    d = pd.DataFrame(rows)
    if d.empty:
        return d
    if q is not None and len(q) and "Sembol" in q:
        cols = [c for c in ["Sembol", "BVPS", "PDDD", "Payout", "TemettuVerim", "Ozkaynak", "OdenmisSermaye", "YDF", "YDFOran", "BedelsizPot"] if c in q]
        d = d.merge(q[cols], on="Sembol", how="left")
    for c in ["BVPS", "PDDD", "Payout", "TemettuVerim", "Ozkaynak", "OdenmisSermaye", "YDF", "YDFOran", "BedelsizPot"]:
        if c not in d:
            d[c] = np.nan
    d["GenelPot"] = d.BedelsizPot.where(d.BedelsizPot.notna(), (d.BVPS - 1) * 100)
    d["PotKaynak"] = np.where(d.BedelsizPot.notna(), "Bilanço", np.where(d.BVPS.notna(), "Yaklaşık (BVPS)", "-"))
    d["KapasiteKat"] = (d.GenelPot / 100 + 1).clip(lower=0)
    d["FiyatP"] = np.select([d.Fiyat >= 500, d.Fiyat >= 200, d.Fiyat >= 100, d.Fiyat >= 50], [40, 32, 24, 12], 0)
    d["KapP"] = np.select([d.KapasiteKat >= 50, d.KapasiteKat >= 20, d.KapasiteKat >= 10, d.KapasiteKat >= 5], [30, 24, 16, 8], 0)
    d["GetP"] = np.select([d.Getiri1Y >= 100, d.Getiri1Y >= 50, d.Getiri1Y >= 25], [15, 10, 5], 0)
    d["LikP"] = np.select([d.HacimMTL >= 100, d.HacimMTL >= 20, d.HacimMTL >= 5], [15, 10, 5], 0)
    d["Skor"] = d.FiyatP + d.KapP + d.GetP + d.LikP
    d["Seviye"] = np.select([d.Skor >= 70, d.Skor >= 50, d.Skor >= 30], ["Yüksek", "Orta", "Düşük"], "Çok düşük")
    return d.sort_values("Skor", ascending=False).reset_index(drop=True)


d = hesapla()
if d is None or d.empty:
    hesapla.clear()
    st.warning("Fiyat verisi yok. Önce veri güncellemesi çalışmalı.")
    st.stop()

c1, c2, c3 = st.columns(3)
minf = c1.number_input("En az fiyat (TL)", 0.0, 5000.0, 50.0, 10.0)
minh = c2.number_input("En az günlük hacim (milyon TL)", 0.0, 1000.0, 5.0, 5.0)
lv = c3.multiselect("Seviye", ["Yüksek", "Orta", "Düşük", "Çok düşük"], default=["Yüksek", "Orta"])
f = d[(d.Fiyat >= minf) & (d.HacimMTL >= minh) & d.Seviye.isin(lv)]

m1, m2, m3 = st.columns(3)
m1.metric("Taranan hisse", len(d))
m2.metric("Yüksek seviye", int((d.Seviye == "Yüksek").sum()))
m3.metric("Listelenen", len(f))

g = f[["Sembol", "Seviye", "Skor", "Fiyat", "YDFOran", "GenelPot", "PotKaynak", "YDF", "OdenmisSermaye", "Ozkaynak", "PDDD", "Getiri1Y", "HacimMTL"]].rename(columns={
    "YDFOran": "YDF bazlı oran %", "GenelPot": "Genel bedelsiz potansiyeli %", "PotKaynak": "Veri türü", "YDF": "Yeniden değerleme fonu",
    "OdenmisSermaye": "Ödenmiş sermaye", "Ozkaynak": "Özkaynaklar", "PDDD": "PD/DD", "Getiri1Y": "1 yıl getiri %", "HacimMTL": "Hacim (mn TL)"})
st.dataframe(g.round(2), hide_index=True, use_container_width=True, height=520)

st.markdown("#### 🧮 Hesaplama formülleri")
st.markdown(
    "- **YDF bazlı oran (%)** = (Yeniden Değerleme Fonu / Ödenmiş Sermaye) × 100\n"
    "- **Genel bedelsiz potansiyeli (%)** = ((Özkaynaklar − Ödenmiş Sermaye) / Ödenmiş Sermaye) × 100\n\n"
    "Değerler son açıklanan bilançodan gelir. Bilanço kalemi bulunamayan hisselerde genel potansiyel, defter değeri/pay üzerinden "
    "yaklaşık hesaplanır ('Veri türü' sütununda belirtilir). Bu yaklaşımda ödenmiş sermayenin pay sayısı × 1 TL olduğu varsayılır.")
if d.YDFOran.notna().sum() == 0:
    st.info("YDF ve ödenmiş sermaye verisi henüz yok. Bir sonraki veri güncellemesi bittikten sonra bilanço verisiyle dolacak.")

with st.expander("Skor nasıl hesaplanıyor?"):
    st.markdown(
        "- **Fiyat (40 puan):** Lot fiyatı 50 TL, 100 TL, 200 TL, 500 TL üstüne çıktıkça puan artar. Yüksek nominal fiyat bölünme ve bedelsiz baskısını artırır.\n"
        "- **Bedelsiz kapasite (30 puan):** Özkaynağın ödenmiş sermayenin kaç katı olduğuna bakar (genel bedelsiz potansiyeline göre 5, 10, 20, 50 kat eşikleri).\n"
        "- **1 yıllık getiri (15 puan):** Güçlü yükseliş sonrası fiyat yükselir, işlem yapılabilirlik tartışması başlar.\n"
        "- **Likidite (15 puan):** 20 günlük ortalama işlem hacmi yüksekse puan alır.\n\n"
        "Sınırlar: Özkaynağın tamamı bedelsize konu edilemez. Yalnızca dağıtılabilir iç kaynaklar (geçmiş yıl kârları, yedekler vb.) kullanılabilir. "
        "Enflasyon düzeltme farkları defter değerini şişirebilir. Son yıllarda yapılan bedelsizler ve şirketin temettü ya da geri alım tercihi bu skora dahil değil. "
        "Bu yüzden skor yüksek olsa da karar çıkmayabilir.")
st.caption("Haber tarafı için '📰 Olay Radarı + Yapay Zeka' sayfasında Bölünme/Bedelsiz ve Bedelli olaylarını izle. Bu liste yatırım tavsiyesi değildir.")
