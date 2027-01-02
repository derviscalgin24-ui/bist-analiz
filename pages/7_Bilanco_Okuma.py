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
    qbs = qfin = qcf = None
    try:
        qbs, qfin, qcf = t.quarterly_balance_sheet, t.quarterly_financials, t.quarterly_cashflow
    except Exception:
        pass
    return dict(bs=bs, fin=fin, cf=cf, info=info, usd=usd, kaynak=kaynak, qbs=qbs, qfin=qfin, qcf=qcf)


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
qbs, qfin, qcf = B_.get("qbs"), B_.get("qfin"), B_.get("qcf")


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
st.caption(f"{r.Sektor} · fiyat {fiyat:.2f} ₺ · bilanço kaynağı: {B_['kaynak']} · son bilanço dönemi: {donem}")
if bs is None or fin is None:
    st.warning("Bu hisse için bilanço kalemleri alınamadı. Aşağıda yalnızca piyasa verileri gösterilir.")

POS, MID, NEG, YOK = "🟢 İyi", "🟡 Orta", "🔴 Zayıf", "⚪ Veri yok"


def dur(v, iyi, orta, yuksek=True):
    v = num(v)
    if np.isnan(v):
        return YOK
    if yuksek:
        return POS if v >= iyi else MID if v >= orta else NEG
    return POS if v <= iyi else MID if v <= orta else NEG


cl_ok = not np.isnan(cl) and cl > 0
cari = ca / cl if cl_ok else np.nan
asit = (ca - (0 if np.isnan(stok) else stok)) / cl if cl_ok else np.nan
nkt = nakit / cl if cl_ok else np.nan
nis = ca - cl
cfo_ni = cfo / ni0 if not np.isnan(cfo) and not np.isnan(ni0) and ni0 > 0 else np.nan
op_ni = ni0 / op0 if not np.isnan(ni0) and not np.isnan(op0) and op0 > 0 else np.nan
nborc = debt - nakit if not np.isnan(debt) and not np.isnan(nakit) else np.nan
nb_oz = nborc / oz if not np.isnan(nborc) and not np.isnan(oz) and oz > 0 else np.nan
fmarj = op0 / rev0 * 100 if not np.isnan(op0) and not np.isnan(rev0) and rev0 > 0 else np.nan

# ---- Genel hüküm ----
pp = [x for x in [
    float(np.clip((cari - 0.8) / 1.2, 0, 1) * 100) if not np.isnan(cari) else np.nan,
    float(np.clip((asit - 0.6) / 0.9, 0, 1) * 100) if not np.isnan(asit) else np.nan,
    float(np.clip((nkt - 0.05) / 0.45, 0, 1) * 100) if not np.isnan(nkt) else np.nan] if not np.isnan(x)]
lik = float(np.mean(pp)) if pp else np.nan


def hukum(puan, iyi=65, orta=40):
    if np.isnan(puan):
        return "⚪ VERİ YOK", "info"
    return ("🟢 OLUMLU", "success") if puan >= iyi else ("🟡 KARIŞIK", "warning") if puan >= orta else ("🔴 OLUMSUZ", "error")


if np.isnan(cfo):
    nak_p = np.nan
else:
    nak_p = 85 if cfo > 0 and (np.isnan(cfo_ni) or cfo_ni >= 0.8) else 55 if cfo > 0 else 15
if np.isnan(ni0):
    kar_p = np.nan
else:
    kar_p = 85 if ni0 > 0 and (np.isnan(op0) or op0 > 0) else 50 if ni0 > 0 else 15
if np.isnan(nb_oz):
    brc_p = np.nan if np.isnan(nborc) else (85 if nborc < 0 else 50)
else:
    brc_p = 85 if nb_oz <= 0.3 else 55 if nb_oz <= 1.0 else 20

kart = [
    ("💧 Likidite", hukum(lik), "Kısa vadeli borçları ödeme gücü" + ("" if np.isnan(cari) else f": her 1 ₺ borca {cari:.2f} ₺ dönen varlık var.")),
    ("🌊 Nakit akışı", hukum(nak_p), "Şirketin işinden nakit girişi" + ("" if np.isnan(cfo) else (": nakit girişi var." if cfo > 0 else ": nakit çıkışı var."))),
    ("💵 Kâr", hukum(kar_p), "Dönem sonucu" + ("" if np.isnan(ni0) else (": kâr açıklandı." if ni0 > 0 else ": zarar açıklandı."))),
    ("🏦 Borç", hukum(brc_p), "Net borç yükü" + ("" if np.isnan(nborc) else (": nakit borçtan fazla." if nborc < 0 else ": borç nakitten fazla."))),
]
cols = st.columns(4)
for cw, (ad_, (etiket, tip), ack) in zip(cols, kart):
    getattr(cw, tip)(f"**{ad_}**\n\n### {etiket}\n\n{ack}")
if not np.isnan(lik):
    st.progress(int(lik), text=f"Likidite puanı {lik:.0f}/100 (65 üstü olumlu, 40 altı olumsuz)")


def tablo(satirlar):
    def renk(ds):
        ds = str(ds)
        if ds.startswith("🟢"): return "#16a34a"
        if ds.startswith("🟡"): return "#d97706"
        if ds.startswith("🔴"): return "#dc2626"
        return "#6b7280"

    h = ["<table style='width:100%;border-collapse:collapse;font-size:0.92rem'>",
         "<tr style='text-align:left;color:#6b7280;font-size:0.8rem'><th style='padding:6px 8px'>Gösterge</th><th style='padding:6px 8px'>Değer</th><th style='padding:6px 8px'>Durum</th><th style='padding:6px 8px'>Ne demek?</th></tr>"]
    for i_, (g_, v_, d_, n_) in enumerate(satirlar):
        arka = "#f9fafb" if i_ % 2 == 0 else "#ffffff"
        rk = renk(d_)
        vk = f"<span style='background:{rk};color:#fff;padding:3px 9px;border-radius:6px;font-weight:600;white-space:nowrap'>{v_}</span>" if rk != "#6b7280" else f"<span style='background:#e5e7eb;color:#111827;padding:3px 9px;border-radius:6px;font-weight:600;white-space:nowrap'>{v_}</span>"
        h.append(f"<tr style='background:{arka};border-top:1px solid #eef0f2'><td style='padding:7px 8px;font-weight:600'>{g_}</td><td style='padding:7px 8px'>{vk}</td><td style='padding:7px 8px;color:{rk};font-weight:600;white-space:nowrap'>{d_}</td><td style='padding:7px 8px;color:#374151'>{n_}</td></tr>")
    h.append("</table>")
    st.markdown("".join(h), unsafe_allow_html=True)


st.markdown("### 💵 Kâr durumu")
tablo([
    ("Satış geliri (hasılat)", tl(rev0), "—", "Şirketin dönemde sattığı mal ve hizmetin toplamı."),
    ("Esas faaliyet kârı", tl(op0), POS if op0 > 0 else NEG if op0 <= 0 else YOK, "Asıl işten kazanç. Pozitifse şirket asıl işinde kâr ediyor." if not np.isnan(op0) else "Veri yok."),
    ("Faaliyet marjı", f2(fmarj, 1, "%"), dur(fmarj, 15, 5), "Her 100 ₺ satıştan kaç ₺ asıl işten kâr kalıyor."),
    ("Net dönem kârı", tl(ni0), POS if ni0 > 0 else NEG if ni0 <= 0 else YOK, "Tüm gelir, gider, faiz ve vergiden sonra kalan. Negatifse zarar."),
    ("Net kâr / esas faaliyet kârı", f2(op_ni), YOK if np.isnan(op_ni) else POS if 0.3 <= op_ni <= 1.5 else MID,
     "Yaklaşık 0,3-1,5 normaldir. Çok yüksekse kâr asıl işten değil, parasal kazanç veya tek seferlik gelirden gelmiş olabilir. Çok düşükse faiz ve vergi kârı eritiyor."),
])

st.markdown("### 💧 Likidite: kısa vadeli borçlar ödenebiliyor mu?")
tablo([
    ("Dönen varlıklar", tl(ca), "—", "Bir yıl içinde nakde dönecek her şey: nakit, alacaklar, stok."),
    ("Kısa vadeli borçlar", tl(cl), "—", "Bir yıl içinde ödenmesi gereken borçlar."),
    ("Cari oran", f2(cari), dur(cari, 1.5, 1.0), "Dönen varlık ÷ kısa vadeli borç. 1,5 üstü rahat, 1 altı kısa vadede sıkışma riski demek."),
    ("Asit-test oranı", f2(asit), dur(asit, 1.0, 0.7), "Stok satılamasa bile borç karşılanır mı? 1 üstü iyidir."),
    ("Nakit oranı", f2(nkt), dur(nkt, 0.3, 0.1), "Sadece eldeki nakitle borcun ne kadarı ödenir. 0,3 üstü iyidir."),
    ("Net işletme sermayesi", tl(nis), YOK if np.isnan(nis) else POS if nis > 0 else NEG, "Dönen varlık eksi kısa vadeli borç. Pozitifse kısa vadede açık yok."),
])

st.markdown("### 🌊 Nakit akışı ve borç")
tablo([
    ("İşletme nakit akışı", tl(cfo), YOK if np.isnan(cfo) else POS if cfo > 0 else NEG, "Şirketin asıl işinden kasaya giren veya çıkan nakit. Pozitif olması beklenir."),
    ("Nakit akışı / net kâr", f2(cfo_ni), dur(cfo_ni, 0.8, 0.4), "Kâr gerçek nakde dönüyor mu? 0,8 üstü iyi. Düşükse kâr kâğıt üzerinde kalmış olabilir."),
    ("Eldeki nakit", tl(nakit), "—", "Kasadaki ve bankadaki para."),
    ("Finansal borç", tl(debt), "—", "Bankalara ve tahvil sahiplerine borç."),
    ("Net borç", tl(nborc), YOK if np.isnan(nborc) else POS if nborc < 0 else MID, "Borç eksi nakit. Eksi çıkarsa şirket net nakit pozisyonundadır (iyi)."),
    ("Net borç / özkaynak", f2(nb_oz), dur(nb_oz, 0.3, 1.0, yuksek=False), "Borç yükünün şirket büyüklüğüne oranı. 0,3 altı düşük, 1 üstü yüksek."),
])

st.markdown("### 📋 Şirket büyüklüğü ve çarpanlar")
tablo([
    ("Piyasa değeri", tl(pd_tl), "—", "Borsanın şirkete biçtiği toplam değer (fiyat × pay sayısı)."),
    ("Piyasa değeri (USD)", "-" if np.isnan(usd) or np.isnan(pd_tl) else f"{pd_tl / usd / 1e9:,.2f} Mr $", "—", "Aynı değerin dolar karşılığı." + ("" if np.isnan(usd) else f" Kur: {usd:.2f}.")),
    ("Ödenmiş sermaye", tl(sermaye), "—", "Ortakların kâğıt üzerindeki toplam sermayesi."),
    ("Özkaynak", tl(oz), "—", "Varlıklardan borçlar çıkınca ortaklara kalan değer."),
    ("Net kâr (son 12 ay)", tl(net12 if not np.isnan(net12) else eps * pay), "—", "Son dört çeyreğin toplam net kârı."),
    ("Son dönem net kâr", tl(ni0), "—", f"Son bilanço dönemi: {donem}."),
    ("F/K", f2(fk, 1), dur(fk, 10, 20, yuksek=False) if not np.isnan(fk) and fk > 0 else YOK, "Fiyat ÷ hisse başı kâr. Kârın kaç katı ödendiğini gösterir. Düşük ucuz sayılır."),
    ("PD/DD", f2(pddd), dur(pddd, 1.5, 3, yuksek=False) if not np.isnan(pddd) and pddd > 0 else YOK, "Piyasa değeri ÷ özkaynak. 1'in altı defter değerinden ucuz demek."),
    ("FD/FAVÖK", f2(fdf, 1), dur(fdf, 8, 14, yuksek=False) if not np.isnan(fdf) and fdf > 0 else YOK, "Borç dahil şirket değeri ÷ faaliyet kârı. Düşük ucuz sayılır."),
    ("Hisse başı kâr (EPS)", f2(eps) + " ₺", YOK if np.isnan(eps) else POS if eps > 0 else NEG, "Her bir hisseye düşen yıllık kâr."),
    ("Defter değeri (hisse başı)", f2(bvps) + " ₺", "—", "Hisse başına düşen özkaynak."),
    ("Temettü verimi", f2(tv, 1, "%") if not np.isnan(tv) else "-", "—", "Yıllık temettünün fiyata oranı."),
    ("Toplam pay (lot)", "-" if np.isnan(pay) else f"{pay/1e6:,.1f} Mn", "—", "Şirketin toplam hisse sayısı. 1 lot = 1 hisse."),
    ("Dolaşımdaki pay (lot)", "-" if np.isnan(flt) else f"{flt/1e6:,.1f} Mn", "—",
     "Borsada serbestçe işlem gören pay." + ("" if np.isnan(flt) or np.isnan(pay) or pay <= 0 else f" Halka açıklık yaklaşık %{flt / pay * 100:.0f}.")),
])

def renkli_deger(v, onceki):
    if np.isnan(v):
        return "<span style='background:#e5e7eb;color:#374151;padding:3px 9px;border-radius:6px'>-</span>"
    m = tl(v)
    if onceki is None or np.isnan(onceki) or abs(onceki) < 1:
        return f"<span style='background:#f3f4f6;color:#111827;padding:3px 9px;border-radius:6px;font-weight:600;white-space:nowrap'>{m}</span>"
    if v > onceki:
        return f"<span style='background:#16a34a;color:#fff;padding:3px 9px;border-radius:6px;font-weight:600;white-space:nowrap'>{m}</span>"
    if v < onceki:
        return f"<span style='background:#dc2626;color:#fff;padding:3px 9px;border-radius:6px;font-weight:600;white-space:nowrap'>{m}</span>"
    return f"<span style='background:#f3f4f6;color:#111827;padding:3px 9px;border-radius:6px;font-weight:600;white-space:nowrap'>{m}</span>"


def donem_html(basliklar, satirlar):
    h = ["<table style='width:100%;border-collapse:collapse;font-size:0.88rem'>",
         "<tr style='text-align:left;color:#6b7280;font-size:0.78rem'><th style='padding:6px 8px'>Kalem</th>"]
    h.append("<th style='padding:6px 8px'>Son iki dönem farkı</th>")
    for bb in basliklar:
        h.append(f"<th style='padding:6px 8px'>{bb}</th>")
    h.append("</tr>")
    for i_, (ad_, degerler) in enumerate(satirlar):
        arka = "#f9fafb" if i_ % 2 == 0 else "#ffffff"
        v0 = degerler[0] if len(degerler) else np.nan
        v1 = degerler[1] if len(degerler) > 1 else np.nan
        if np.isnan(v0) or np.isnan(v1) or abs(v1) < 1:
            fk_ = "<span style='background:#e5e7eb;color:#374151;padding:3px 9px;border-radius:6px'>-</span>"
        else:
            yuz = (v0 - v1) / abs(v1) * 100
            rk = "#16a34a" if yuz > 0 else "#dc2626" if yuz < 0 else "#6b7280"
            fk_ = f"<span style='background:{rk};color:#fff;padding:3px 9px;border-radius:6px;font-weight:600;white-space:nowrap'>%{yuz:+.1f}</span>"
        h.append(f"<tr style='background:{arka};border-top:1px solid #eef0f2'><td style='padding:7px 8px;font-weight:600'>{ad_}</td><td style='padding:7px 8px'>{fk_}</td>")
        for j_, vv in enumerate(degerler):
            onceki = degerler[j_ + 1] if j_ + 1 < len(degerler) else np.nan
            h.append(f"<td style='padding:7px 8px'>{renkli_deger(vv, onceki)}</td>")
        h.append("</tr>")
    h.append("</table>")
    st.markdown("".join(h), unsafe_allow_html=True)


st.markdown("### 📅 2026 çeyrek bilanço özeti (3 aylık dönemler)")
QK = [("Hasılat", qfin, ["Total Revenue"]), ("Esas faaliyet kârı", qfin, ["Operating Income", "EBIT"]), ("Net kâr", qfin, ["Net Income"]),
      ("Dönen varlıklar", qbs, ["Current Assets"]), ("Nakit", qbs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
      ("Kısa vadeli borçlar", qbs, ["Current Liabilities"]), ("Finansal borç", qbs, ["Total Debt"]), ("Toplam varlıklar", qbs, ["Total Assets"]),
      ("Özkaynak", qbs, ["Stockholders Equity", "Total Equity Gross Minority Interest"]), ("İşletme nakit akışı", qcf, ["Operating Cash Flow"])]
qkol = []
for df_ in [qfin, qbs, qcf]:
    if df_ is not None and not getattr(df_, "empty", True):
        for c_ in df_.columns:
            try:
                if pd.Timestamp(c_).year == 2026 and pd.Timestamp(c_) not in qkol:
                    qkol.append(pd.Timestamp(c_))
            except Exception:
                pass
qkol = sorted(qkol, reverse=True)
if qkol:
    bas = [c_.strftime("%d.%m.%Y") for c_ in qkol]
    qsat = []
    for ad_, df_, nm_ in QK:
        if df_ is None or getattr(df_, "empty", True):
            qsat.append((ad_, [np.nan] * len(qkol)))
            continue
        de = []
        for c_ in qkol:
            try:
                vals = [df_.loc[n, c_] for n in nm_ if n in df_.index and c_ in df_.columns]
                de.append(num(vals[0]) if vals else np.nan)
            except Exception:
                de.append(np.nan)
        qsat.append((ad_, de))
    donem_html(bas, qsat)
    st.caption("En yeni çeyrek solda. Soldaki ilk sütun, en yeni iki çeyrek arasındaki yüzde farkı gösterir: yeşil artış, kırmızı azalış. Yeşil kutu: o kalem bir önceki çeyreğe göre arttı. Kırmızı kutu: azaldı. Gri: karşılaştırma yok. Kaynak Yahoo çeyrek tabloları; KAP'ta bazı şirketler kümülatif (3A, 6A, 9A) açıklar, o yüzden çeyrek rakamları KAP ile birebir tutmayabilir. Yatırım tavsiyesi değildir.")
else:
    st.info("Kaynakta 2026 çeyrek (3 aylık) bilanço dönemi bulunamadı. Bu durumda aşağıdaki dönem tablosu yıllık dönemleri gösterir.")

if bs is not None and fin is not None:
    kal = [("Satış geliri", fin, ["Total Revenue"]), ("Esas faaliyet kârı", fin, ["Operating Income", "EBIT"]), ("Net dönem kârı", fin, ["Net Income"]),
           ("Dönen varlıklar", bs, ["Current Assets"]), ("Nakit", bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
           ("Kısa vadeli borçlar", bs, ["Current Liabilities"]), ("Toplam varlıklar", bs, ["Total Assets"]), ("Özkaynak", bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"]),
           ("Finansal borç", bs, ["Total Debt"]), ("İşletme nakit akışı", cf, ["Operating Cash Flow"])]
    nn = min(5, bs.shape[1])
    bas = [str(bs.columns[i]) for i in range(nn)]
    sat = []
    for ad_, df_, nm_ in kal:
        sat.append((ad_, [num(g(df_, nm_, i)) for i in range(nn)]))
    st.markdown("### 📅 Yıllık dönem karşılaştırması (son dönem solda)")
    donem_html(bas, sat)
    eks = [ad_ for ad_, de in sat if all(np.isnan(x) for x in de)]
    if eks:
        st.warning("Kaynaktan hiç gelmeyen kalemler: " + ", ".join(eks) + ". Veri çekilemediği içindir, hesap hatası değil.")
    st.caption("Yeşil kutu: bir önceki döneme göre artış, kırmızı: azalış. Soldaki ilk sütun: en yeni iki dönem arasındaki yüzde fark. Kümülatif raporlama (3A, 6A, 9A, yıllık) ve enflasyon muhasebesi (TMS 29) dönemleri karşılaştırmayı bozabilir; KAP'tan doğrula.")

with st.expander("✅ Veri doğru mu? Hızlı kontrol"):
    kt = []
    cm = num(r.get("CariOran"))
    if not np.isnan(cari) and not np.isnan(cm):
        kt.append(("Cari oran", f"Bu sayfa {cari:.2f}, uygulamanın diğer motoru {cm:.2f}", "🟢 Uyumlu" if abs(cari - cm) / max(cm, 0.01) < 0.15 else "🔴 Uyumsuz: KAP'tan bak"))
    if not np.isnan(pd_tl) and not np.isnan(oz) and oz > 0 and not np.isnan(pddd):
        hes = pd_tl / oz
        kt.append(("PD/DD", f"Piyasa değeri ÷ özkaynak = {hes:.2f}, kaynaktaki PD/DD {pddd:.2f}", "🟢 Uyumlu" if abs(hes - pddd) / max(pddd, 0.01) < 0.2 else "🟡 Fark var (pay sayısı veya dönem farkı)"))
    if not np.isnan(pay) and not np.isnan(fiyat) and not np.isnan(pd_tl) and pd_tl > 0:
        hm = pay * fiyat
        kt.append(("Piyasa değeri", f"Pay sayısı × fiyat = {tl(hm)}, kaynaktaki değer {tl(pd_tl)}", "🟢 Uyumlu" if abs(hm - pd_tl) / pd_tl < 0.1 else "🟡 Fark var"))
    if not np.isnan(ta) and not np.isnan(ca):
        kt.append(("Dönen varlık / toplam varlık", f"%{ca / ta * 100:.0f}", "🟢 Makul" if 0 < ca <= ta else "🔴 Hatalı olabilir"))
    kt.append(("Kaynak ve dönem", f"{B_['kaynak']} · {donem}", "ℹ️ Bilgi"))
    st.dataframe(pd.DataFrame(kt, columns=["Kontrol", "Sonuç", "Durum"]), hide_index=True, use_container_width=True)
    st.caption("Uyumsuz çıkan rakamı KAP'taki resmi bilançodan teyit et. Veri sağlayıcı bazen eski dönem veya kümülatif rakam verebilir.")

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


st.markdown("### ❓ Boş görünen veriler neden yok?")
kontroller = [
    ("Hasılat", rev0, "Gelir tablosunda bu satır yok."),
    ("Esas faaliyet kârı", op0, "Faaliyet kârı satırı gelmedi; bazı şirketlerde farklı adla raporlanır."),
    ("Net kâr", ni0, "Net kâr satırı gelmedi."),
    ("Dönen varlıklar", ca, "Bilançoda dönen varlık toplamı yok."),
    ("Kısa vadeli borçlar", cl, "Bilançoda kısa vadeli borç toplamı yok; cari oran bu yüzden hesaplanamaz."),
    ("Nakit", nakit, "Nakit ve benzeri satırı gelmedi."),
    ("Stok", stok, "Stok satırı yok; asit-test oranı stok düşülmeden hesaplanır veya boş kalır."),
    ("Finansal borç", debt, "Toplam finansal borç satırı yok; net borç hesaplanamaz."),
    ("İşletme nakit akışı", cfo, "Nakit akış tablosu gelmedi."),
    ("Özkaynak", oz, "Özkaynak satırı gelmedi; net borç/özkaynak hesaplanamaz."),
]
sorun = []
for ad_, v_, neden in kontroller:
    if np.isnan(num(v_)):
        sorun.append((ad_, neden))
if np.isnan(pay) or np.isnan(pd_tl):
    sorun.append(("Pay sayısı / piyasa değeri", "Yahoo tarafındaki şirket bilgisi (info) boş döndü."))
if sorun:
    st.markdown("Aşağıdaki kalemler **kaynaktan hiç gelmedi**, yani veri çekilemedi. Hesap hatası değil:")
    for ad_, neden in sorun:
        st.markdown(f"- **{ad_}:** {neden}")
else:
    st.success("Temel bilanço kalemlerinin hepsi kaynaktan geldi. Boş görünen oran yoksa bölen sıfır veya negatif olduğu içindir; örneğin kısa vadeli borç sıfırsa cari oran hesaplanmaz.")
if B_["kaynak"].startswith("borsapy"):
    st.caption("Kaynak borsapy (KAP) ve son dönem " + donem + ". KAP'ta bazen kalemler farklı adla gelir; bu yüzden tek tek eşleştirilemeyen satır boş kalır. Rakamı KAP'taki resmi tablodan teyit et.")
else:
    st.caption("Kaynak Yahoo Finance ve son dönem " + donem + ". Yahoo, Türk şirketlerinde bazı kalemleri boş bırakabilir. KAP ile karşılaştır.")

st.markdown("### 🤖 Yapay zeka yorumu")
st.caption("Yukarıdaki tüm rakamları okuyup sade bir dille anlatır.")
if st.button("🧠 Bilançoyu yapay zekaya okut"):
    L = [f"Hisse: {sec} ({r.get('Ad', sec)}), sektör {r.Sektor}, fiyat {fiyat:.2f} TL. Bilanço kaynağı {B_['kaynak']}, son dönem {donem}. Tutarlar TL."]
    L += [f"Piyasa değeri={tl(pd_tl)}; USD karşılığı={'-' if np.isnan(usd) or np.isnan(pd_tl) else round(pd_tl / usd / 1e9, 2)} milyar $; ödenmiş sermaye={tl(sermaye)}; özkaynak={tl(oz)}",
          f"Net kâr 12 ay={tl(net12)}; son dönem net kâr={tl(ni0)}; esas faaliyet kârı={tl(op0)}; hasılat={tl(rev0)}",
          f"FD/FAVÖK={f2(fdf,1)}; F/K={f2(fk,1)}; EPS={f2(eps)}; PD/DD={f2(pddd)}; defter değeri/hisse={f2(bvps)}; temettü verimi={f2(tv,1)}%",
          f"Dönen varlıklar={tl(ca)}; nakit={tl(nakit)}; stok={tl(stok)}; ticari alacak={tl(alacak)}; kısa vadeli borç={tl(cl)}; toplam varlık={tl(ta)}; finansal borç={tl(debt)}; işletme nakit akışı={tl(cfo)}",
          f"Cari oran={f2(cari)}; asit-test={f2(asit)}; nakit oranı={f2(nkt)}; nakit akışı/net kâr={f2(cfo_ni)}; net kâr/esas faaliyet kârı={f2(op_ni)}; net borç/özkaynak={f2(nb_oz)}",
          f"Sayfa hükümleri: likidite {kart[0][1][0]}, nakit akışı {kart[1][1][0]}, kâr {kart[2][1][0]}, borç {kart[3][1][0]}"]
    if "T" in globals():
        L.append("Dönem tablosu:\n" + T.to_csv(index=False))
    for c_ in ["KararPuan", "Kalite", "Nakit", "NakitNeden", "Altman", "AltmanBolge", "Piotroski", "Beneish", "BeneishDurum", "ROEraw", "ROIC", "NetBorcFAVOK", "FaizKarsilama", "Buyume", "KarBuyume"]:
        if c_ in r.index and pd.notna(r[c_]):
            L.append(f"{c_}={r[c_]}")
    sis = ("Sen bilanço okuyan bir analistsin. Çok sade, kısa cümlelerle ve teknik terim kullanmadan yaz; kullanırsan hemen parantez içinde açıkla. Sadece verilen veriyi kullan, uydurma. "
           "Şu başlıkları kullan: 1) Tek cümlelik sonuç: şirketin likidite ve nakit durumu OLUMLU, KARIŞIK veya OLUMSUZ mu. "
           "2) Puanlar (100 üzerinden, tek satır gerekçeli): Likidite, Nakit akışı, Kâr kalitesi, Borç, Genel. "
           "3) Neden böyle? En fazla 5 madde, rakamla. "
           "4) Olumlu yönler (en fazla 3). 5) Uyarılar (en fazla 4, her birinin nedeni). "
           "6) Dönem dönem karşılaştırma tablosuna bakarak son dönemde hangi kalem iyileşti hangisi bozuldu; rakamla söyle. 7) Takip edilecekler: hangi rakam hangi seviyeye gelirse durum değişir. "
           "Eksik veriyi açıkça belirt. Al/sat çağrısı veya hedef fiyat verme; sonda tek cümleyle bunun model çıktısı olduğunu yaz. En fazla 500 kelime.")
    with st.spinner("Bilanço okunuyor..."):
        yan, md = gemini(sis, "\n".join(L))
    if yan:
        st.caption(f"Model: {md}"); st.markdown(yan)
    else:
        st.error("Yapay zeka yanıt vermedi."); st.code(md)
st.caption("Yatırım tavsiyesi değildir. Rakamları KAP'taki resmi bilançodan teyit et.")
