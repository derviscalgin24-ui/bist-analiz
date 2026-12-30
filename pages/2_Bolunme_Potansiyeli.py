import streamlit as st, pandas as pd, numpy as np
motoru E olarak içe aktar
K olarak ithalat kalitesi
os, gzip, shutil'i içe aktarın

_GZ = os.path.join(E.BASE, "bist.db.gz")
Eğer os.path.exists(_GZ) mevcutsa ve (os.path.exists(E.DB) mevcut değilse veya os.path.getmtime(_GZ) > os.path.getmtime(E.DB) değilse):
    gzip.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o:
        shutil.copyfileobj(_f, _o)
E.db().close()

st.set_page_config(page_title = "BÜnme / Bedelsiz Potansiyeli", düzen = "geniş")
st.title("âœ‚ï¸ Bülünme / Bedelsiz Potansiyeli")
st.caption("Kural tabanlÄ± bir tarama aracÄ±dÄ±r. BÃ¶lÃ¼nme ve bedelsiz kararÄ±nÄ± ÅŸirket yÃ¶netimi ve SPK verir; bu skor tahmin deÄŸil, "
           "'fiyat yüksek ve bedelsiz kapasitesi geniÅŸ' olan hisleri Ã¶ne Ã§Ä±karÄ±r. YatÄ±rÄ±m tavsiyesi deÄŸildir.")


@st.cache_data(ttl=1800, show_spinner=False)
def hesapla():
    con = E.db()
    p = pd.read_sql("SELECT symbol, date, close, volume FROM prices WHERE date >= date('now','-420 day') ORDER BY symbol, date", con)
    con.close()
    q = K.load_all()
    satırlar = []
    s, g için p.groupby("sembol"):
        g = g.dropna(subset=["close"])
        eğer len(g) < 30 ise:
            devam et
        son = float(g.close.iloc[-1])
        yil = float(g.close.iloc[-252]) eğer len(g) >= 252 ise, aksi halde float(g.close.iloc[0])
        t20 = float((g.close * g.volume).tail(20).mean()) / 1e6
        row.append(dict(Sembol=s, Fiyat=son, Getiri1Y=(son / yıl - 1) * 100 if yıl > 0 else np.nan, HacimMTL=t20))
    d = pd.DataFrame(rows)
    eğer d boşsa:
        return d
    Eğer q, None değilse ve len(q) ve "Sembol" q'da mevcutsa:
        cols = [c for c in ["Sembol", "BVPS", "PDDD", "Payout", "TemettuVerim", "Ozkaynak", "OdenmisSermaye", "YDF", "YDFOran", "BedelsizPot"] if c in q]
        d = d.merge(q[cols], on="Sembol", how="left")
    for c in ["BVPS", "PDDD", "Payout", "TemettuVerim", "Ozkaynak", "OdenmisSermaye", "YDF", "YDFOran", "BedelsizPot"]:
        Eğer c, d'de değilse:
            d[c] = np.nan
    d["GenelPot"] = d.BedelsizPot.where(d.BedelsizPot.notna(), (d.BVPS - 1) * 100)
    d["PotKaynak"] = np.where(d.BedelsizPot.notna(), "BilanÃ§o", np.where(d.BVPS.notna(), "YaklaŸÄ±k (BVPS)", "-"))
    d["KapasiteKat"] = (d.GenelPot / 100 + 1).clip(alt=0)
    d["FiyatP"] = np.select([d.Fiyat >= 500, d.Fiyat >= 200, d.Fiyat >= 100, d.Fiyat >= 50], [40, 32, 24, 12], 0)
    d["KapP"] = np.select([d.KapasiteKat >= 50, d.KapasiteKat >= 20, d.KapasiteKat >= 10, d.KapasiteKat >= 5], [30, 24, 16, 8], 0)
    d["GetP"] = np.select([d.Getiri1Y >= 100, d.Getiri1Y >= 50, d.Getiri1Y >= 25], [15, 10, 5], 0)
    d["LikP"] = np.select([d.HacimMTL >= 100, d.HacimMTL >= 20, d.HacimMTL >= 5], [15, 10, 5], 0)
    d["Skor"] = d.FiyatP + d.KapP + d.GetP + d.LikP
    d["Seviye"] = np.select([d.Skor >= 70, d.Skor >= 50, d.Skor >= 30], ["YÜksek", "Orta", "DÜŞÜK"], "ÇOK DÜĞÜK")
    return d.sort_values("Skor", ascending=False).reset_index(drop=True)


d = hesapla()
Eğer d boşsa veya None ise:
    hesapla.clear()
    st.warning("Fiyat verisi yok. nce veri guncellemesi Ã§alÄ±ÅŸmalÄ±.")
    st.stop()

c1, c2, c3 = st.columns(3)
minf = c1.number_input("En az fiyat (TL)", 0.0, 5000.0, 50.0, 10.0)
minh = c2.number_input("En az günlük hacim (milyon TL)", 0.0, 1000.0, 5.0, 5.0)
lv = c3.multiselect("Seviye", ["YÜksek", "Orta", "DÜŞÜK", "ÜŞÜK DÜĞÜK"], default=["YÜKŞEK", "Orta"])
f = d[(d.Fiyat >= minf) & (d.HacimMTL >= minh) & d.Seviye.isin(lv)]

m1, m2, m3 = st.columns(3)
m1.metric("Taranan hissi", len(d))
m2.metric("Yüksek seviye", int((d.Seviye == "YÜksek").sum()))
m3.metric("Listelenin", len(f))

g = f[["Sembol", "Seviye", "Skor", "Fiyat", "YDFOran", "GenelPot", "PotKaynak", "YDF", "OdenmişSermaye", "Özkaynak", "PDDD", "Getiri1Y", "HacimMTL"]].rename(columns={
    "YDFOran": "YDF bazlı oran %", "GenelPot": "Genel bedelsiz potansiyel potansiyeli %", "PotKaynak": "Veri turÃ¼", "YDF": "Yeniden değerleme fonu",
    "OdenmisSermaye": "İdenmiș sermaye", "Ozkaynak": "Ã–zkaynaklar", "PDDD": "PD/DD", "Getiri1Y": "1 yıl getiri %", "HacimMTL": "Hacim (mn TL)"})
st.dataframe(g.round(2), hide_index=True, use_container_width=True, height=520)

st.markdown("#### ğŸ§® Hesaplama formülleri")
st.markdown(
    "- **YDF bazlı oran (%)** = (Yeniden Değerleme Fonu / Ã–denmiŞ Sermaye) Ã— 100\n"
    "- **Genel bedelsiz potansiyeli (%)** = ((Ã–zkaynaklar âˆ' Ã–denmiÅŸ Sermaye) / Ã–denmiÅŸ Sermaye) Ã— 100\n\n"
    "Değerler son aşklanan bilançodan gelir. Bilanço kalemi bulunamayan hislerde genel potansiyel, defter deşieri/pay zerinden "
    "Yaklaşık hesaplanıyor ('Veri tur' sÜtununda belirtilir). Bu yaklaşıkmda sermayenin maaş sayımı 1 TL olduğu varsayılıyor.")
eğer d.YDFOran.notna().sum() == 0 ise:
    st.info("YDF ve sermaye sermaye verisi henüz yok. Bir sonraki veri gününden sonra alındıktan sonra bilanço verisiyle dolacak.")

with st.expander("Skor nasÄ±l hesaplanÄ±yor?"):
    st.markdown(
        "- **Fiyat (40 puan):** Lot fiyatı 50 TL, 100 TL, 200 TL, 500 TL Üşütün puana yükselir. Yüksek nominal fiyat bÜnme ve bedelsiz baskın artÄ±rÄ±r.\n"
        "- **Bedelsiz kapasite (30 puan):** Özkaynağının sermayesinin kaÇ katı olduğuna bakar (genel bedelsiz potansiyeline göre 5, 10, 20, 50 kat eşekleri).\n"
        "- **1 yıl getiri (15 puan):** Gümüşlük sonrasÄ± fiyat yükselir, i̅Ÿlem yapılabilirlik tartımları baÅŸlar.\n"
        "- **Likidite (15 puan):** 20 günlük ortalama iş hacmi büyüksekse puandır.\n\n"
        "Sınırlar: Üzkaynağn tamam bedeli size konulamaz. Yalnzca daĞşılabilir ĩ§ kaynaklar (geşmiş yığlar, yedekler vb.) kullanılabilir. "
        "Enflasyon düztme farkları defter deşifre edebilir. Son yıllarda yapılan bedelsizler ve Şirketin temettü ya da geri alma tercihi bu skora dahildir."
        "Bu yuzden skor yuksek olsa da karar vermeyebilir.")
st.caption("Haber tarafının 'ğŸ“° Olay Radarı + Yapay Zeka' sayfasında Bülünme/Bedelsiz ve Bedelli olaylarını izle. Bu liste yatirim tavsiyesi delidir.")
