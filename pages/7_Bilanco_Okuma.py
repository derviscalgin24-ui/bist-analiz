import streamlit as st, pandas as pd, numpy as np, os, gzip, shutil
import engine as E
import kalite as K
import sinyal as SG

_GZ = os.path.join(E.BASE, "bist.db.gz")
if os.path.exists(_GZ) and (not os.path.exists(E.DB) or os.path.getmtime(_GZ) > os.path.getmtime(E.DB)):
    with gzip.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o:
        shutil.copyfileobj(_f, _o)
E.db().close()

st.set_page_config(page_title="Bilanço Okuma", layout="wide", page_icon="💰")
import kilit as _KL
_KL.kur()
st.title("💰 Finansal Bilgiler ve Bilanço Okuma")
st.caption("Piyasa değeri, kâr, likidite ve nakit durumu tek ekranda; yapay zeka bilançoyu okuyup yorumlar. Model çıktısıdır, yatırım tavsiyesi değildir.")


@st.cache_data(ttl=1800, show_spinner="Hisse listesi hazırlanıyor...")
def liste():
    S = E.all_scores()
    if S is None or S.empty:
        return pd.DataFrame()
    try:
        Q = K.load_all()
    except Exception:
        Q = pd.DataFrame()
    if len(Q) and "Sembol" in Q:
        kol = [c for c in Q.columns if c != "Sembol" and c not in S.columns]
        S = S.merge(Q[["Sembol"] + kol], on="Sembol", how="left")
    return S


@st.cache_data(ttl=3600, show_spinner="Bilanço alınıyor...")
def bilanco(sym):
    import yfinance as yf
    bs = fin = cf = None; info = {}; kaynak = "Yahoo"
    t = yf.Ticker(sym + ".IS")
    try:
        import borsa as B
        rd = K._bp_ready(B.fetch(sym))
        if rd is not None:
            bs, fin, cf = rd; kaynak = "borsapy (KAP)"
    except Exception:
        pass
    if bs is None:
        try:
            bs, fin, cf = t.balance_sheet, t.financials, t.cashflow
        except Exception:
            pass
    try:
        info = t.info or {}
    except Exception:
        info = {}
    try:
        usd = float(yf.Ticker("USDTRY=X").history(period="5d")["Close"].dropna().iloc[-1])
    except Exception:
        usd = np.nan
    return dict(bs=bs, fin=fin, cf=cf, info=info, usd=usd, kaynak=kaynak)


S = liste()
if S.empty or "Sektor" not in S.columns:
    st.warning("Veri yok. Ana sayfada soldan 'Şimdi güncelle'ye bas.")
    st.stop()
sem = sorted(S.Sembol)
if "derin_git" in st.session_state:
    _g = st.session_state.pop("derin_git")
    if _g in sem:
        st.session_state["bil_hisse"] = _g
sec = st.selectbox("Hisse seç (yazarak arayabilirsin)", sem, index=sem.index("THYAO") if "THYAO" in sem else 0, key="bil_hisse")
r = S[S.Sembol == sec].iloc[0]
B_ = bilanco(sec)
info = B_["info"]; bs, fin, cf = B_["bs"], B_["fin"], B_["cf"]; usd = B_["usd"]


def num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else np.nan
    except Exception:
        return np.nan


def tl(x):
    x = num(x)
    if np.isnan(x):
        return "-"
    a = abs(x)
    return f"{x/1e9:,.2f} Mr ₺" if a >= 1e9 else f"{x/1e6:,.1f} Mn ₺" if a >= 1e6 else f"{x:,.0f} ₺"


def f2(x, d=2, suf=""):
    x = num(x)
    return "-" if np.isnan(x) else f"{x:,.{d}f}{suf}"


def g(df, names, i=0):
    if df is None or getattr(df, "empty", True):
        return np.nan
    return K._g(df, names, i)


fiyat = num(r.Fiyat)
pay = num(info.get("sharesOutstanding")) if not np.isnan(num(info.get("sharesOutstanding"))) else num(r.get("Shares"))
pd_tl = num(info.get("marketCap")) if not np.isnan(num(info.get("marketCap"))) else num(r.get("PiyasaDeg"))
if np.isnan(pd_tl) and not np.isnan(pay):
    pd_tl = pay * fiyat
oz = g(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"])
sermaye = g(bs, ["Paid In Capital"])
ni0 = g(fin, ["Net Income"]); op0 = g(fin, ["Operating Income", "EBIT"]); rev0 = g(fin, ["Total Revenue"])
ca = g(bs, ["Current Assets"]); cl = g(bs, ["Current Liabilities"]); nakit = g(bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"])
stok = g(bs, ["Inventory"]); alacak = g(bs, ["Accounts Receivable"]); ta = g(bs, ["Total Assets"]); debt = g(bs, ["Total Debt"])
cfo = g(cf, ["Operating Cash Flow"])
donem = str(fin.columns[0]) if fin is not None and not getattr(fin, "empty", True) else "-"
net12 = num(info.get("netIncomeToCommon"))
eps = num(r.get("EPS")); bvps = num(r.get("BVPS")); fk = num(r.get("FK")); pddd = num(r.get("PDDD")); fdf = num(r.get("FDFAVOK"))
dr = num(info.get("dividendRate")); tv = dr / fiyat * 100 if not np.isnan(dr) and fiyat > 0 else num(r.get("TemettuVerim")) * (1 if num(r.get("TemettuVerim")) > 1 else 100)
flt = num(info.get("floatShares"))

st.subheader(f"{sec} · {r.get('Ad', sec)}")
st.caption(f"{r.Sektor} · fiyat {fiyat:.2f} ₺ · veri tarihi {r.Tarih} · bilanço kaynağı: {B_['kaynak']} · son bilanço dönemi: {donem}")

st.markdown("### 📋 Finansal bilgiler")
a = st.columns(4)
a[0].metric("Piyasa değeri", tl(pd_tl))
a[1].metric("Piyasa değeri (USD)", "-" if np.isnan(usd) or np.isnan(pd_tl) else f"{pd_tl / usd / 1e9:,.2f} Mr $", None if np.isnan(usd) else f"USD/TRY {usd:.2f}", delta_color="off")
a[2].metric("Ödenmiş sermaye", tl(sermaye))
a[3].metric("Özkaynak", tl(oz))
b = st.columns(4)
b[0].metric("Net kâr (son 12 ay)", tl(net12 if not np.isnan(net12) else eps * pay))
b[1].metric("Son dönem net kâr", tl(ni0), f"dönem: {donem}", delta_color="off")
b[2].metric("FD/FAVÖK", f2(fdf, 1))
b[3].metric("F/K", f2(fk, 1))
c = st.columns(4)
c[0].metric("Hisse başı kâr (EPS)", f2(eps) + " ₺")
c[1].metric("PD/DD", f2(pddd))
c[2].metric("Defter değeri (hisse başı)", f2(bvps) + " ₺")
c[3].metric("Temettü verimi", f2(tv, 1, "%") if not np.isnan(tv) else "-")
d = st.columns(3)
d[0].metric("Toplam pay (lot) sayısı", "-" if np.isnan(pay) else f"{pay/1e6:,.1f} Mn")
d[1].metric("Dolaşımdaki pay (lot)", "-" if np.isnan(flt) else f"{flt/1e6:,.1f} Mn", None if np.isnan(flt) or np.isnan(pay) or pay <= 0 else f"halka açıklık %{flt / pay * 100:.0f}", delta_color="off")
d[2].metric("Dolaşımdaki pay değeri", "-" if np.isnan(flt) else tl(flt * fiyat))
st.caption("Dolaşımdaki pay ve temettü bilgisi veri sağlayıcıdan gelir; her hissede bulunmaz. Halka açıklık ve ortaklık yapısı için KAP ve MKK'ya bak.")
st.markdown("### 🔎 Kâr ve likidite okuması")
if bs is None or fin is None:
    st.info("Bu hisse için bilanço kalemleri alınamadı.")
else:
    cari = ca / cl if cl and cl > 0 else np.nan
    asit = (ca - (0 if np.isnan(stok) else stok)) / cl if cl and cl > 0 and not np.isnan(ca) else np.nan
    nkt = nakit / cl if cl and cl > 0 else np.nan
    nis = ca - cl
    cfo_ni = cfo / ni0 if ni0 and ni0 > 0 and not np.isnan(cfo) else np.nan
    op_ni = ni0 / op0 if op0 and op0 > 0 and not np.isnan(ni0) else np.nan
    satirlar = [
        ("Esas faaliyet kârı", tl(op0), "", "Şirketin asıl işinden kazancı."),
        ("Net dönem kârı", tl(ni0), "✅" if ni0 > 0 else "⚠️", "Tüm gelir ve giderler sonrası kâr. Negatifse zarar."),
        ("Dönen varlıklar", tl(ca), "", "1 yıl içinde nakde dönecek varlıklar (nakit, alacak, stok)."),
        ("Kısa vadeli yükümlülükler", tl(cl), "", "1 yıl içinde ödenecek borçlar."),
        ("Dönen varlık / kısa vadeli borç (cari oran)", f2(cari), "✅" if cari >= 1.5 else "~" if cari >= 1 else "⚠️", "1,5 üstü rahat, 1 altı kısa vadede sıkışma riski."),
        ("Asit-test oranı (stoksuz)", f2(asit), "✅" if asit >= 1 else "~" if asit >= 0.7 else "⚠️", "Stok satılamasa da borç karşılanır mı."),
        ("Nakit oranı (nakit / kısa vadeli borç)", f2(nkt), "✅" if nkt >= 0.3 else "~" if nkt >= 0.1 else "⚠️", "En sert likidite testi; 0,3 üstü iyi."),
        ("Net işletme sermayesi", tl(nis), "✅" if nis > 0 else "⚠️", "Dönen varlık eksi kısa vadeli borç; pozitif olması beklenir."),
        ("Nakit / dönen varlık", f2(nakit / ca * 100 if ca and ca > 0 else np.nan, 0, "%"), "", "Dönen varlıkların ne kadarı gerçek nakit."),
        ("Net kâr / esas faaliyet kârı", f2(op_ni), "~" if op_ni > 1.5 else "✅" if op_ni >= 0.3 else "⚠️",
         "1,5 üstü: net kâr asıl işten fazla; parasal kazanç, finansal gelir veya tek seferlik kalem olabilir. 0,3 altı: finansman gideri ve vergi kârı eritiyor."),
        ("İşletme nakit akışı / net kâr", f2(cfo_ni), "✅" if cfo_ni >= 0.8 else "⚠️", "Kâr gerçek nakde dönüyor mu (0,8 üstü iyi). Enflasyon muhasebesi etkileyebilir."),
        ("Net borç", tl(debt - nakit) if not np.isnan(debt) else "-", "✅" if not np.isnan(debt) and debt - nakit < 0 else "", "Negatifse şirket net nakit pozisyonunda."),
    ]
    SD = pd.DataFrame(satirlar, columns=["Gösterge", "Değer", "Durum", "Ne anlama geliyor"])
    SD.loc[SD["Değer"] == "-", "Durum"] = "Veri yok"
    st.dataframe(SD, hide_index=True, use_container_width=True)
    lin = lambda x, lo, hi: float(np.clip((x - lo) / (hi - lo), 0, 1) * 100) if not np.isnan(x) else np.nan
    pp = [lin(cari, 0.8, 2.0), lin(asit, 0.6, 1.5), lin(nkt, 0.05, 0.5), lin(cfo_ni, 0, 1.2)]
    pp = [x for x in pp if not np.isnan(x)]
    lik = float(np.mean(pp)) if pp else np.nan
    if not np.isnan(lik):
        st.markdown(f"**Likidite ve nakit puanı: {lik:.0f}/100** ({'güçlü' if lik >= 65 else 'orta' if lik >= 40 else 'zayıf'})")
        st.progress(int(lik))

    st.markdown("#### Dönem dönem karşılaştırma")
    kal = [("Hasılat", fin, ["Total Revenue"]), ("Esas faaliyet kârı", fin, ["Operating Income", "EBIT"]), ("Net dönem kârı", fin, ["Net Income"]),
           ("Dönen varlıklar", bs, ["Current Assets"]), ("Nakit", bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
           ("Kısa vadeli yükümlülükler", bs, ["Current Liabilities"]), ("Toplam varlıklar", bs, ["Total Assets"]), ("Özkaynak", bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"]),
           ("Toplam finansal borç", bs, ["Total Debt"]), ("İşletme nakit akışı", cf, ["Operating Cash Flow"])]
    n = min(4, bs.shape[1])
    kol = [str(bs.columns[i]) for i in range(n)]
    T = pd.DataFrame([[ad_] + [tl(g(df_, nm_, i)) for i in range(n)] for ad_, df_, nm_ in kal], columns=["Kalem"] + kol)
    st.dataframe(T, hide_index=True, use_container_width=True)
    st.caption("Sütunlar bilanço dönemleridir (en yeni solda). Kümülatif (3A, 6A, 9A, yıllık) raporlama ve enflasyon muhasebesi (TMS 29) nedeniyle dönemler arası karşılaştırmada dikkatli ol; KAP'tan doğrula.")


def gemini(sis, paket, tavan=8000):
    import requests
    gk = st.secrets.get("GEMINI_API_KEY") if hasattr(st, "secrets") else None
    if not gk:
        return None, "GEMINI_API_KEY yok"
    hdr = {"x-goog-api-key": gk, "Content-Type": "application/json"}
    adaylar = [st.secrets.get("GEMINI_MODEL")] if st.secrets.get("GEMINI_MODEL") else []
    adaylar += ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    hata_l = []
    for m in adaylar:
        rr = None
        try:
            govde = {"systemInstruction": {"parts": [{"text": sis}]}, "contents": [{"parts": [{"text": paket}]}], "generationConfig": {"temperature": 0.3, "maxOutputTokens": tavan}}
            rr = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", headers=hdr, json=govde, timeout=120).json()
            yan = "".join(p.get("text", "") for p in rr["candidates"][0]["content"]["parts"])
            if yan.strip():
                return yan, m
            hata_l.append(f"{m}: boş yanıt")
        except Exception as ex:
            h = rr.get("error", {}).get("message", "") if isinstance(rr, dict) else ""
            hata_l.append(f"{m}: {h or ex}")
    return None, " | ".join(hata_l)


st.markdown("### 🤖 Yapay zeka bilanço okuması")
if st.button("🧠 Tam bilanço analizini başlat"):
    L = [f"Hisse: {sec} ({r.get('Ad', sec)}), sektör {r.Sektor}, fiyat {fiyat:.2f} TL. Bilanço kaynağı {B_['kaynak']}, son dönem {donem}. Tutarlar TL."]
    L += [f"Piyasa değeri={tl(pd_tl)}; USD karşılığı={'-' if np.isnan(usd) else round(pd_tl / usd / 1e9, 2)} milyar $; ödenmiş sermaye={tl(sermaye)}; özkaynak={tl(oz)}",
          f"Net kâr 12 ay={tl(net12)}; son dönem net kâr={tl(ni0)}; esas faaliyet kârı={tl(op0)}; hasılat={tl(rev0)}",
          f"FD/FAVÖK={f2(fdf,1)}; F/K={f2(fk,1)}; EPS={f2(eps)}; PD/DD={f2(pddd)}; defter değeri/hisse={f2(bvps)}; temettü verimi={f2(tv,1)}%",
          f"Toplam pay={f2(pay/1e6 if not np.isnan(pay) else np.nan,1)} Mn; dolaşımdaki pay={f2(flt/1e6 if not np.isnan(flt) else np.nan,1)} Mn",
          f"Dönen varlıklar={tl(ca)}; nakit={tl(nakit)}; stok={tl(stok)}; ticari alacak={tl(alacak)}; kısa vadeli yükümlülük={tl(cl)}; toplam varlık={tl(ta)}; finansal borç={tl(debt)}; işletme nakit akışı={tl(cfo)}"]
    if "T" in globals():
        L.append("Dönem tablosu:\n" + T.to_csv(index=False))
    for c_ in ["KararPuan", "Skor", "Kalite", "Nakit", "NakitNeden", "Altman", "AltmanBolge", "Piotroski", "Beneish", "BeneishDurum", "ROEraw", "ROIC", "NetBorcFAVOK", "FaizKarsilama", "CariOran", "NetMarj", "FaalMarj", "Buyume", "KarBuyume"]:
        if c_ in r.index and pd.notna(r[c_]):
            L.append(f"{c_}={r[c_]}")
    sis = ("Sen kıdemli bir bilanço analistisin. Sadece verilen veriyi kullan, veri uydurma, Türkçe ve sade yaz; rakamları yorumla. Çıktıyı şu başlıklarla ver: "
           "1) Özet: şirketin finansal durumu 3-4 cümle. "
           "2) Puanlar (100 üzerinden, kısa gerekçeli): Genel finansal sağlık, Kârlılık kalitesi, Likidite ve nakit, Borç/risk. "
           "3) Kâr okuması: esas faaliyet kârı ile net kâr arasındaki fark neden oluşuyor (finansman gideri, parasal kazanç, vergi, tek seferlik); kâr kalitesi. "
           "4) Likidite ve nakit: dönen varlıklar, kısa vadeli borç, cari ve asit-test, nakit oranı, işletme nakit akışı; kısa vadeli borç ödeme gücü. "
           "5) Dönem karşılaştırması: önceki dönemlere göre iyileşme veya bozulma. "
           "6) Çarpanlar ve değerleme: F/K, PD/DD, FD/FAVÖK, temettü; piyasa değeri bilançoyla uyumlu mu. "
           "7) Güçlü yönler. 8) Uyarılar ve riskler (her biri nedeniyle). 9) Takip edilecek kalemler: hangi rakam hangi seviyeye gelirse durum iyileşir veya bozulur. "
           "Verinin eksik olduğu kalemleri açıkça belirt. Enflasyon muhasebesi ve kümülatif raporlama uyarısını ekle. Al/sat çağrısı, hedef fiyat veya yatırım tavsiyesi verme; sonda tek cümleyle bunun model çıktısı olduğunu belirt. En fazla 900 kelime.")
    with st.spinner("Bilanço okunuyor..."):
        yan, md = gemini(sis, "\n".join(L))
    if yan:
        st.caption(f"Model: {md}"); st.markdown(yan)
    else:
        st.error("Yapay zeka yanıt vermedi."); st.code(md)
st.caption("Yatırım tavsiyesi değildir. Rakamları KAP'taki resmi bilançodan teyit et.")
