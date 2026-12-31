import streamlit as st, pandas as pd, numpy as np, os, gzip, shutil, datetime as dt
import engine as E
import kalite as K
import sinyal as SG

_GZ = os.path.join(E.BASE, "bist.db.gz")
if os.path.exists(_GZ) and (not os.path.exists(E.DB) or os.path.getmtime(_GZ) > os.path.getmtime(E.DB)):
    with gzip.open(_GZ, "rb") as _f, open(E.DB, "wb") as _o:
        shutil.copyfileobj(_f, _o)
E.db().close()

st.set_page_config(page_title="Akıllı Portföy", layout="wide")
st.title("🧠 Akıllı Portföy (Model Sepet)")
st.caption("Birden çok motorun ortak süzgecinden geçen hisselerden otomatik oluşturulan örnek sepet. Veri güncellendikçe kendiliğinden yenilenir. "
           "Bu bir model çıktısıdır, yatırım tavsiyesi değildir.")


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


def sec(S, a):
    S = S.copy()
    mot = ["TeknikPuan", "DegerPuan", "KalitePuan", "BuyumePuan", "RiskPuan"]
    for c in mot:
        S[c] = pd.to_numeric(S[c], errors="coerce")
    S["UzlasiOlumlu"] = sum((S[c] >= a["esik"]).astype(int) for c in mot)
    S["UzlasiVeri"] = sum(S[c].notna().astype(int) for c in mot)
    kapi = pd.DataFrame({
        "Likidite": S.IslemHacmi >= a["hacim"],
        "Fiyat": S.Fiyat >= a["fiyat"],
        "Veri kalitesi": S.VeriKalite >= a["veri"],
        "Nakit riski": ~S.Nakit.eq("Kırmızı"),
        "Aşırı ısınma": ~(S.RSI > a["rsi"]),
        "Trend": S.EMA200ustu.fillna(False) if a["trend"] else True,
        "Sinyal": (S.SinyalPuan >= a["minpuan"]) & ~S.MotorSinyal.isin(["SAT", "AZALT", "Veri yok"]),
        "Motor uzlaşısı": S.UzlasiOlumlu >= a["uzlasi"],
        "Motor çelişkisi": ~(S.Celiski > a["celiski"]),
        "Muhasebe riski": ~S.BeneishDurum.astype(str).str.contains("Risk|Şüphe|Manip", case=False, na=False),
    }, index=S.index)
    S["Elendi"] = kapi.apply(lambda r: ", ".join(r.index[~r.values.astype(bool)]), axis=1)
    A = S[kapi.all(axis=1)].sort_values("SinyalPuan", ascending=False)
    sec_ = []; say = {}
    for i, r in A.iterrows():
        k = r.Sektor
        if say.get(k, 0) >= a["sektor"]:
            continue
        say[k] = say.get(k, 0) + 1; sec_.append(i)
        if len(sec_) >= a["adet"]:
            break
    P = A.loc[sec_].copy()
    if P.empty:
        return P, S
    ham = P.SinyalPuan.clip(lower=1) / P.ATRyuzde.fillna(P.ATRyuzde.median()).clip(lower=1)
    w = ham / ham.sum()
    for _ in range(20):
        fazla = w > a["tavan"]
        if not fazla.any():
            break
        w[fazla] = a["tavan"]; kalan = 1 - w[fazla].sum(); dig = ~fazla
        if w[dig].sum() > 0:
            w[dig] = w[dig] / w[dig].sum() * kalan
    P["Agirlik"] = (w / w.sum() * 100).round(1)
    return P, S


with st.sidebar:
    st.header("Sepet ayarları")
    kilit = st.checkbox("🔒 Ayarları kilitle", value=False, help="Açıkken çubuklar değişmez; yanlışlıkla dokunmayı önler.")
    sl = lambda *x, **k: st.slider(*x, disabled=kilit, **k)
    sn = lambda *x, **k: st.number_input(*x, disabled=kilit, **k)
    sc = lambda *x, **k: st.checkbox(*x, disabled=kilit, **k)
    a = dict(
        adet=sl("Hisse sayısı", 5, 20, 10),
        sektor=sl("Sektör başına en çok", 1, 5, 2),
        tavan=sl("Tek hisse tavanı (%)", 10, 40, 20) / 100,
        uzlasi=sl("Olumlu motor sayısı (5 üzerinden)", 1, 5, 3),
        esik=sl("Motor olumlu eşiği (puan)", 40, 70, 50),
        hacim=sn("En az günlük hacim (milyon TL)", 0.0, 1000.0, 20.0, 5.0),
        fiyat=sn("En az fiyat (TL)", 0.0, 1000.0, 5.0, 1.0),
        veri=sl("En az veri kalitesi (%)", 0, 100, 50),
        rsi=sl("RSI üst sınırı", 60, 90, 65),
        minpuan=sl("En az bileşik puan", 40, 80, 50),
        celiski=sl("En çok motor çelişkisi (puan farkı)", 40, 100, 85),
        enf=sl("Enflasyon varsayımı (%)", 0, 80, 30) / 100,
        trend=sc("Fiyat EMA 200 üstünde olsun", True),
    )
    if st.button("Yenile"):
        evren.clear(); st.rerun()

S = evren()
if S is None or S.empty:
    st.warning("Veri yok. Önce veri güncellemesi çalışmalı.")
    st.stop()

S = hazirla(S, a["enf"])
P, T = sec(S, a)
tarih = str(S.Tarih.max()) if "Tarih" in S else "-"
c1, c2, c3, c4 = st.columns(4)
c1.metric("Taranan hisse", len(S))
c2.metric("Tüm süzgeçleri geçen", int((T.Elendi == "").sum()))
c3.metric("Sepetteki hisse", len(P))
c4.metric("Veri tarihi", tarih)

if P.empty:
    st.info("Bu ayarlarla tüm süzgeçleri geçen hisse yok. Soldan eşikleri gevşetebilirsin.")
else:
    st.subheader("📦 Güncel model sepet")
    gos = P[["Sembol", "Sektor", "Fiyat", "Agirlik", "SinyalPuan", "UzlasiOlumlu", "TeknikPuan", "DegerPuan", "KalitePuan",
             "BuyumePuan", "RiskPuan", "MotorSinyal", "RSI", "ATRyuzde", "Gerekce"]].copy()
    gos.columns = ["Sembol", "Sektör", "Fiyat", "Ağırlık %", "Bileşik puan", "Olumlu motor", "Teknik", "Değerleme", "Kalite",
                   "Büyüme", "Risk", "Motor sinyali", "RSI", "ATR %", "Gerekçe"]
    st.dataframe(gos.round(1), use_container_width=True, hide_index=True)
    g1, g2 = st.columns(2)
    g1.bar_chart(P.set_index("Sembol")["Agirlik"])
    g2.bar_chart(P.groupby("Sektor")["Agirlik"].sum())
    w = P.Agirlik / 100
    ort = lambda c: float((P[c] * w).sum())
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Ağırlıklı 1 ay (geçmiş)", f"%{ort('G1A'):.1f}")
    m2.metric("Ağırlıklı 3 ay (geçmiş)", f"%{ort('G3A'):.1f}")
    m3.metric("Ağırlıklı ATR %", f"{ort('ATRyuzde'):.1f}")
    m4.metric("Ortalama bileşik puan", f"{ort('SinyalPuan'):.0f}")
    kor = korelasyon(list(P.Sembol))
    n1, n2, n3 = st.columns(3)
    n1.metric("Ortalama ikili korelasyon (90 gün)", "-" if pd.isna(kor) else f"{kor:.2f}")
    n2.metric("En büyük sektör payı", f"%{P.groupby('Sektor')['Agirlik'].sum().max():.0f}")
    n3.metric("Ortalama motor çelişkisi", f"{ort('Celiski'):.0f}")
    if len(P) * a["tavan"] < 1:
        st.info("Sepette az hisse olduğu için tek hisse tavanı uygulanamıyor; ağırlıklar eşitlendi. Eşikleri gevşetirsen sepet genişler.")
    st.caption("Geçmiş getiriler bilgi amaçlıdır; sepetin geleceği hakkında vaat içermez. Enflasyon (~%30) nominal getirileri şişirir.")

    st.subheader("🔬 Neden bu hisseler?")
    for _, r in P.iterrows():
        with st.expander(f"{r.Sembol} · %{r.Agirlik:.1f} · puan {r.SinyalPuan:.0f}"):
            st.write(r.Gerekce or "-")
            st.write(f"Olumlu motor: {int(r.UzlasiOlumlu)}/5 · Motor sinyali: {r.MotorSinyal} · RSI {r.RSI:.0f} · "
                     f"Risk referansı (2×ATR altı): {r.Fiyat * (1 - 2 * r.ATRyuzde / 100):.2f} TL")

    st.subheader("🤖 Yapay zeka denetçisi")
    gk = st.secrets.get("GEMINI_API_KEY") if hasattr(st, "secrets") else None
    if not gk:
        st.caption("Yapay zeka yorumu için Streamlit Secrets bölümüne GEMINI_API_KEY ekli olmalı. Motorlar anahtarsız da çalışır.")
    elif st.button("Sepeti yapay zekaya puanlat ve yorumlat"):
        P2 = P.copy(); P2["Stop2ATR"] = P2.Fiyat * (1 - 2 * P2.ATRyuzde / 100)
        kol_ = ["Sembol", "Sektor", "Agirlik", "SinyalPuan", "TeknikPuan", "DegerPuan", "KalitePuan", "BuyumePuan", "RiskPuan", "Celiski",
                "FK", "PDDD", "ROEraw", "PiyasaDeg", "IslemHacmi", "RSI", "ATRyuzde", "Stop2ATR", "G1A", "G3A", "Gerekce"]
        paket = (f"Model sepet (BIST). Ortalama ikili korelasyon (90 gün): {kor:.2f}. Enflasyon varsayımı %{a['enf']*100:.0f}. "
                 "Değerleme bankalarda PD/DD, F/K ve ROE ile, diğerlerinde sektör içi sıralamayla hesaplandı; büyüme reel (enflasyondan arındırılmış). "
                 "PiyasaDeg TL, IslemHacmi milyon TL, Stop2ATR risk referansıdır.\n" + P2[[k_ for k_ in kol_ if k_ in P2]].round(2).to_csv(index=False))
        sis = ("Sen sepet risk denetçisisin. Sadece verilen veriyi kullan, veri uydurma, Türkçe ve sade yaz. Çıktıyı şu başlıklarla ver: "
               "1) Genel puan: 100 üzerinden tek puan ve tek cümle gerekçe. "
               "2) Alt puanlar (her biri 10 üzerinden, kısa gerekçeli): Çeşitlendirme (sektör dağılımı, korelasyon), Risk/oynaklık (ATR, stop referansı), "
               "Motor uyumu (olumlu motor sayısı, çelişki), Değerleme ve kalite, Büyüme ve getiri sürdürülebilirliği (enflasyondan arındırma), Veri güvenilirliği. "
               "3) Güçlü yönler: en çok 3 madde. "
               "4) Eksikler ve zayıf noktalar: sepette olmayan ya da zayıf kalan unsurlar (örneğin eksik sektör, yoğunlaşma, eksik veri, tek hisse ağırlığı, "
               "çelişkili hisseler); hisse bazında belirt. "
               "5) Hisse hisse kısa yorum: her hisse için tek satır. "
               "6) Sepeti iyileştirmek için hangi süzgeç ayarlarının gözden geçirilebileceği. "
               "Al/sat çağrısı, kesin fiyat hedefi veya yatırım tavsiyesi verme; bunun model çıktısı olduğunu en sonda tek cümleyle belirt. En fazla 600 kelime.")
        import requests
        hdr = {"x-goog-api-key": gk, "Content-Type": "application/json"}
        adaylar = [st.secrets.get("GEMINI_MODEL")] if st.secrets.get("GEMINI_MODEL") else []
        adaylar += ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
        govde = {"systemInstruction": {"parts": [{"text": sis}]}, "contents": [{"parts": [{"text": paket}]}],
                 "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4000}}
        yan = None; hatalar = []
        for m in adaylar:
            try:
                rr = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", headers=hdr, json=govde, timeout=90).json()
                pr = rr["candidates"][0]["content"]["parts"]
                yan = "".join(p.get("text", "") for p in pr)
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

    st.subheader("🗓️ Sepet geçmişi")
    try:
        con = E.db()
        con.execute("CREATE TABLE IF NOT EXISTS portfoy_gecmis(tarih TEXT, symbol TEXT, agirlik REAL, fiyat REAL, PRIMARY KEY(tarih, symbol))")
        bugun = str(dt.date.today())
        if not con.execute("SELECT 1 FROM portfoy_gecmis WHERE tarih=?", (bugun,)).fetchone():
            con.executemany("INSERT OR REPLACE INTO portfoy_gecmis VALUES(?,?,?,?)", [(bugun, r.Sembol, float(r.Agirlik), float(r.Fiyat)) for _, r in P.iterrows()])
            con.commit()
        h = pd.read_sql("SELECT * FROM portfoy_gecmis ORDER BY tarih DESC", con); con.close()
        if len(h):
            fy = S.set_index("Sembol")["Fiyat"]
            h["Getiri %"] = ((h.symbol.map(fy) / h.fiyat - 1) * 100).round(1)
            ozet = h.groupby("tarih").apply(lambda g: pd.Series({"Hisse": len(g), "Ağırlıklı getiri %": round(float((g["Getiri %"] * g.agirlik).sum() / g.agirlik.sum()), 1)}))
            st.dataframe(ozet.sort_index(ascending=False), use_container_width=True)
            st.caption("Her gün sepet kaydedilir ve kayıt günündeki fiyata göre bugünkü değişimi gösterilir. Sunucu yeniden başladığında bu geçmiş sıfırlanabilir.")
    except Exception as ex:
        st.caption(f"Geçmiş kaydı yapılamadı: {ex}")

with st.expander("🥈 Tek süzgeçten elenen yedek adaylar"):
    yd = T[(T.Elendi != "") & ~T.Elendi.str.contains(",")][["Sembol", "Sektor", "SinyalPuan", "Elendi"]].sort_values("SinyalPuan", ascending=False).head(30)
    yd.columns = ["Sembol", "Sektör", "Bileşik puan", "Elendiği süzgeç"]
    st.dataframe(yd, use_container_width=True, hide_index=True)

with st.expander("🚪 Süzgeçleri geçemeyenler ve nedenleri"):
    el = T[T.Elendi != ""][["Sembol", "Sektor", "SinyalPuan", "Elendi"]].sort_values("SinyalPuan", ascending=False).head(150)
    st.dataframe(el, use_container_width=True, hide_index=True)

with st.expander("⚙️ Sistem nasıl çalışıyor?"):
    st.markdown("""
1. **Beş motor** her hisseyi ayrı puanlar: Teknik, Değerleme, Kalite, Büyüme, Risk. Bankalar PD/DD, F/K ve ROE ile; diğerleri sektör içi sıralamayla değerlenir. Büyüme reel (enflasyondan arındırılmış) hesaplanır. Motorlar arası fark büyükse bileşik puan düşer.
2. **On süzgeç** sırayla uygulanır: likidite, fiyat, veri kalitesi, nakit riski, aşırı ısınma, trend, motor sinyali, motor uzlaşısı, muhasebe riski.
3. Geçenler bileşik puana göre sıralanır; **sektör sınırı** ile tek sektörde yığılma engellenir.
4. Ağırlıklar bileşik puan ÷ oynaklık (ATR) ile verilir, tek hisse tavanı uygulanır.
5. Veri her güncellendiğinde sepet kendiliğinden yeniden hesaplanır. Yapay zeka sadece denetçi olarak yorum yapar, seçimi motorlar yapar.

Bu bir eğitim ve tarama aracıdır; yatırım tavsiyesi değildir.
""")
