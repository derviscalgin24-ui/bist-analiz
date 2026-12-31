import streamlit as st, pandas as pd, requests, json, re, hashlib
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

try:
    from semboller import ALL_SYMBOLS
except Exception:
    ALL_SYMBOLS = []
SYM = set(ALL_SYMBOLS)

st.set_page_config(page_title="Olay Radarı + Yapay Zeka", layout="wide")

import kilit as _KL
_KL.kur()

KAT = {
    "Temettü": {"q": ["temettü KAP hisse", "kâr payı dağıtım kararı hisse"], "kw": ["temettü", "kâr payı", "kar payı", "nakit kâr", "nakit temettü"]},
    "Geri alım": {"q": ["pay geri alım programı hisse", "hisse geri alım KAP"], "kw": ["geri alım", "geri alim", "geri alacak"]},
    "Bölünme/Bedelsiz": {"q": ["bedelsiz sermaye artırımı hisse", "pay bölünmesi hisse"], "kw": ["bedelsiz", "bölünme", "pay bölün", "hisse bölün"]},
    "Bedelli": {"q": ["bedelli sermaye artırımı hisse", "bedelli sermaye artırımı SPK onay"], "kw": ["bedelli", "rüçhan", "sermaye artır"]},
    "Yeni iş ilişkisi": {"q": ["yeni iş ilişkisi KAP sözleşme", "sipariş aldı sözleşme imzaladı hisse"], "kw": ["iş ilişkisi", "sözleşme", "sipariş", "ihale", "anlaşma", "kontrat"]},
    "Dava/risk": {"q": ["şirket dava SPK ceza hisse", "işlem yasağı tedbir borsa hisse"], "kw": ["dava", "ceza", "soruşturma", "işlem yasağı", "tedbir", "iflas", "konkordato", "temerrüt", "haciz", "spk", "zarar"]},
}
ONCELIK = ["Bedelli", "Bölünme/Bedelsiz", "Geri alım", "Temettü", "Dava/risk", "Yeni iş ilişkisi"]


def _fetch(args):
    kat, q = args
    url = "https://news.google.com/rss/search?q=" + quote(q + " when:14d") + "&hl=tr&gl=TR&ceid=TR:tr"
    out = []
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        root = ET.fromstring(r.content)
        for it in root.iter("item"):
            t = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pd_ = it.findtext("pubDate")
            src = it.findtext("source") or ""
            try:
                dt = parsedate_to_datetime(pd_).astimezone(timezone.utc)
            except Exception:
                dt = None
            out.append({"kaynak_kat": kat, "Baslik": t, "Link": link, "Tarih": dt, "Yayinci": src})
    except Exception:
        pass
    return out


def _hisse(baslik):
    toks = re.findall(r"\b[A-ZÇĞİÖŞÜ0-9]{4,5}\b", baslik)
    bul = []
    for t in toks:
        if t in SYM and t not in bul:
            bul.append(t)
    return ", ".join(bul[:3])


@st.cache_data(ttl=1800, show_spinner=False)
def haberleri_getir():
    isler = [(k, q) for k, v in KAT.items() for q in v["q"]]
    with ThreadPoolExecutor(6) as ex:
        sonuc = [x for lst in ex.map(_fetch, isler) for x in lst]
    seen, rows = set(), []
    for r in sonuc:
        anahtar = re.sub(r"\W+", "", r["Baslik"].lower())[:80]
        if not anahtar or anahtar in seen:
            continue
        low = r["Baslik"].lower()
        kat = None
        for k in ONCELIK:
            if any(w in low for w in KAT[k]["kw"]):
                kat = k
                break
        if kat is None:
            continue
        seen.add(anahtar)
        r["Kategori"] = kat
        r["Hisse"] = _hisse(r["Baslik"])
        rows.append(r)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    now = datetime.now(timezone.utc)
    df["SaatOnce"] = df.Tarih.apply(lambda d: round((now - d).total_seconds() / 3600, 1) if d is not None else 9999)
    df["Zaman"] = df.SaatOnce.apply(lambda h: "?" if h >= 9999 else (f"{int(h)} sa" if h < 48 else f"{int(h // 24)} gün"))
    return df.sort_values("SaatOnce").reset_index(drop=True)


SIS = ("Sen deneyimli bir Borsa İstanbul olay analistisin. Sana numaralı haber başlıkları verilir. SADECE başlıktaki bilgiyi kullan; "
       "rakam, oran, tarih veya şirket adı uydurma. Başlıklar KAP'tan doğrulanmamıştır; bunu belirt. Yatırım tavsiyesi, al/sat çağrısı veya fiyat hedefi verme. "
       "Her başlık için olayın olası etkisini (kısa/orta vade), fiyatlanmış olma riskini (haber önceden biliniyorsa etki sınırlı olabilir) ve "
       "doğrulanması gereken noktayı yaz. Temettü için verim ve tarih, bedelsiz için değer yaratmadığını (sadece pay sayısı artar), bedelli için "
       "seyrelme ve fon kullanım amacını, geri alım için tutar ve süreyi, iş ilişkisi için tutarın şirket cirosuna oranını, dava/risk için tutar ve "
       "olasılığı mutlaka değerlendir. Hisse kodunu yalnızca başlıktan emin olduğun durumda yaz, değilse '-'. Türkçe yaz. "
       "Çıktı SADECE geçerli JSON olsun: {\"ozet\": \"genel değerlendirme, en fazla 120 kelime\", \"maddeler\": [{\"id\": 1, \"hisse\": \"THYAO veya -\", "
       "\"etki\": \"Olumlu|Olumsuz|Nötr|Belirsiz\", \"onem\": 1-5, \"yorum\": \"en fazla 45 kelime\", \"dogrula\": \"en fazla 20 kelime\"}]}")


def _modeller(key, tercih):
    base = "https://generativelanguage.googleapis.com/v1beta"
    hdr = {"x-goog-api-key": key}
    ad = [tercih] if tercih else []
    try:
        rr = requests.get(base + "/models", headers=hdr, params={"pageSize": 200}, timeout=20).json()
        ms = []
        for m in rr.get("models", []):
            nm = m.get("name", "").replace("models/", "")
            if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in nm and not any(
                    x in nm for x in ("tts", "live", "image", "omni", "audio", "native", "embedding", "robotics", "computer", "exp")):
                ms.append(nm)
        ad += sorted(sorted(set(ms), reverse=True), key=lambda x: ("lite" in x) + ("preview" in x))[:4]
    except Exception:
        pass
    ad += ["gemini-2.5-flash"]
    return list(dict.fromkeys(ad))


def yz_degerlendir(df, key, tercih=None):
    satirlar = [f"{i + 1}. [{r.Kategori}] {r.Baslik} ({r.Zaman} önce)" for i, r in enumerate(df.itertuples())]
    govde = {"systemInstruction": {"parts": [{"text": SIS}]},
             "contents": [{"role": "user", "parts": [{"text": "Başlıklar:\n" + "\n".join(satirlar)}]}],
             "generationConfig": {"temperature": 0.3, "maxOutputTokens": 8000, "responseMimeType": "application/json"}}
    base = "https://generativelanguage.googleapis.com/v1beta"
    son = None
    for md in _modeller(key, tercih):
        try:
            r = requests.post(f"{base}/models/{md}:generateContent", headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json=govde, timeout=90)
            j = r.json()
            if "candidates" not in j:
                son = str(j)[:200]
                continue
            tx = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
            tx = re.sub(r"^```(?:json)?|```$", "", tx.strip(), flags=re.M).strip()
            try:
                return json.loads(tx), md
            except Exception:
                m = re.search(r"\{.*\}", tx, re.S)
                if m:
                    return json.loads(m.group(0)), md
                son = "JSON okunamadı"
        except Exception as e:
            son = f"{type(e).__name__}: {str(e)[:150]}"
    raise RuntimeError(son or "Model yanıt vermedi")


st.title("📰 Olay Radarı + Yapay Zeka")
st.caption("Google News başlıklarından temettü, geri alım, bölünme/bedelsiz, bedelli, yeni iş ilişkisi ve dava/risk olaylarını toplar; Gemini değerlendirir. "
           "Başlıklar KAP'tan doğrulanmamıştır. Yatırım tavsiyesi değildir.")

c1, c2, c3 = st.columns([2, 1, 1])
secili = c1.multiselect("Olay türü", list(KAT.keys()), default=list(KAT.keys()))
gun = c2.slider("Son kaç gün", 1, 14, 7)
if c3.button("🔄 Haberleri yenile"):
    haberleri_getir.clear()
    st.session_state.pop("yz_sonuc", None)

with st.spinner("Haberler toplanıyor..."):
    df = haberleri_getir()

if df is None or df.empty:
    st.warning("Şu an haber bulunamadı. Biraz sonra 'Haberleri yenile'ye bas.")
    st.stop()

df = df[df.Kategori.isin(secili) & (df.SaatOnce <= gun * 24)].reset_index(drop=True)
if df.empty:
    st.info("Seçtiğin filtrelerle haber yok. Gün sayısını artır.")
    st.stop()

m = st.columns(len(secili) if secili else 1)
for i, k in enumerate(secili):
    m[i].metric(k, int((df.Kategori == k).sum()))

st.markdown("#### 📋 Haber listesi")
goster = df[["Zaman", "Kategori", "Hisse", "Baslik", "Yayinci", "Link"]].rename(columns={"Baslik": "Başlık", "Yayinci": "Yayıncı"})
st.dataframe(goster, hide_index=True, use_container_width=True, height=380,
             column_config={"Link": st.column_config.LinkColumn("Link", display_text="Aç")})

st.markdown("#### 🤖 Yapay zeka değerlendirmesi (Gemini)")
try:
    gk = st.secrets.get("GEMINI_API_KEY")
    gm = st.secrets.get("GEMINI_MODEL")
except Exception:
    gk, gm = None, None
if not gk:
    st.info("Bu bölüm için Streamlit Secrets içinde GEMINI_API_KEY tanımlı olmalı.")

adet = st.slider("Değerlendirilecek en yeni haber sayısı", 5, 40, 25)
sec = df.head(adet)
imza = hashlib.md5("|".join(sec.Baslik).encode()).hexdigest()
if st.button("Yapay zeka ile değerlendir", disabled=not gk):
    try:
        with st.spinner("Haberler değerlendiriliyor..."):
            js, md = yz_degerlendir(sec, gk, gm)
        st.session_state["yz_sonuc"] = (imza, js, md)
    except Exception as ex:
        st.error(f"Yapay zeka yorumu alınamadı: {str(ex)[:300]}")

res = st.session_state.get("yz_sonuc")
if res and res[0] == imza:
    _, js, md = res
    st.caption(f"Model: {md}")
    st.markdown("**Genel değerlendirme**")
    st.write(js.get("ozet", ""))
    maddeler = js.get("maddeler", [])
    f1, f2 = st.columns(2)
    etki_f = f1.multiselect("Etki filtresi", ["Olumlu", "Olumsuz", "Nötr", "Belirsiz"], default=["Olumlu", "Olumsuz", "Nötr", "Belirsiz"])
    min_onem = f2.slider("En az önem", 1, 5, 1)
    ikon = {"Olumlu": "🟢", "Olumsuz": "🔴", "Nötr": "⚪", "Belirsiz": "🟡"}
    liste = []
    for mm in maddeler:
        try:
            i = int(mm.get("id")) - 1
            if 0 <= i < len(sec):
                liste.append((mm, sec.iloc[i]))
        except Exception:
            continue
    liste.sort(key=lambda x: -(int(x[0].get("onem", 0)) if str(x[0].get("onem", 0)).isdigit() else 0))
    for mm, row in liste:
        e = mm.get("etki", "Belirsiz")
        on = int(mm.get("onem", 1)) if str(mm.get("onem", 1)).isdigit() else 1
        if e not in etki_f or on < min_onem:
            continue
        hs = mm.get("hisse") or row.Hisse or "-"
        with st.container(border=True):
            st.markdown(f"{ikon.get(e, '🟡')} **{hs}** · {row.Kategori} · etki: {e} · önem: {'★' * on}{'☆' * (5 - on)} · {row.Zaman} önce")
            st.write(row.Baslik)
            st.write(mm.get("yorum", ""))
            if mm.get("dogrula"):
                st.caption("Doğrulanacak: " + str(mm["dogrula"]))
            st.markdown(f"[Habere git]({row.Link})")
    st.caption("Yapay zeka yorumu yalnızca başlıklara dayanır, hata yapabilir ve yatırım tavsiyesi değildir. Olayları KAP'tan doğrula.")
