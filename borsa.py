import numpy as np, pandas as pd

Deneyin:
    borsapy'yi bp olarak içe aktarın
İstisna hariç:
    bp = Yok

HARİTA = {
    "Toplam Varlıklar": ["toplam varlıklar", "toplam aktifler", "toplam aktif"],
    "Cari Varlıklar": ["dönen varlāklar"],
    "Cari Yükümlülükler": ["kāṣa vadeli yṣṣm ...
    "Geçmiş Yıllar Kar", "Geçmiş Yılllar Zarar", "Birikmiş Kar"],
    "Stockholders Equity": ["ana ortaklĄ±ĄŸa ait Ã¶zkaynaklar", "Ã¶zkaynaklar"],
    "Total Liability Net Minority Interest": ["toplam yÃ¼kÃ¼mlÃ¼lÃ¼kler", "toplam borÃ§lar"],
    "Uzun Vadeli Borç": ["uzun vadeli finansal borÃ§", "uzun vadeli borÃ§lanmalar"],
    "Toplam Borç": ["toplam finansal borç"],
    "Nakit ve Nakit Benzerleri": ["nakit ve nakit benzerleri"],
    "Alacak Hesapları": ["ticari alacaklar"],
    "Net KKD": ["maddi duran varlıklar"],
    "Toplam Gelir": ["satış gelirleri", "haslat", "net faiz geliri", "faiz gelirleri"],
    "Brüt Kar": ["brÃ¼t kar", "ticari faaliyetlerinden brÃ¼t kar"],
    "Faaliyet Gelirleri": ["esas faaliyet karÄ±", "faaliyet karÄ±"],
    "EBIT": ["faaliyet karı"],
    "Vergi Öncesi Gelir": ["vergi sonucu kar", "sürdürülün mali durumu"],
    "Vergi Karşılığı": ["vergi gideri", "dönem vergi"],
    "Faiz Giderleri": ["finansman giderleri", "faiz giderleri", "(esas faaliyet dÄ±ÅŸÄ±) mali giderler"],
    "Net Gelir": ["net dünem karÄ±", "net dÃ¶nem kÃ¢rÄ±", "net dÃ¶nem k", "dönem net k", "ana ortaklÄ±k paylarÄ±"],
    "Satış Genel Ve Yönetim": ["genel yönetim giderleri"],
    "İşletme Nakit Akışı": ["işletme faaliyetlerinden", "faaliyetlerden elde edilen nakit"],
    "Sermaye Harcamaları": ["maddi duran varlÄ±k alÄ±mlarÄ±", "maddi ve maddi olmayan duran varlÄ±k alÄ±m"],
    "Amortisman ve Değer Azalması": ["amortisman"],
    "Free Cash Flow": ["serbest nakit akÄ±m"],
}

def _lc(s): return str(s).strip().replace("Ä°", "i").replace("I", "Ä±").lower()

def _orient(df):
    Eğer df boşsa veya hasattr(df, "shape") değilse ya da df boşsa, None döndürün.
    d = df.copy()
    Eğer d.index[: min(5), len(d.index))] içindeki tüm i'ler için i'nin bir örneği değilse ve d.columns[: min(5), len(d.columns))] içindeki tüm c'ler için c'nin bir örneği değilse:
        d = dT
    try: d = d[sorted(d.columns, key=lambda c: str(c), reverse=True)]
    İstisna hariç: başarılı
    return d

def _normalize(df):
    d = _orient(df)
    Eğer d boşsa, boş değer döndür.
    etiketler = {i: _lc(i) for i in d.index}; satırlar = {}
    ENG için, MAP.items() içindeki pats:
        for p in pats:
            hit = next((i for i, l in labels.items() if l.startswith(p)), None) or next((i for i, l in labels.items() if p in l), None)
            Eğer isabet None değilse:
                v = d.loc[hit]
                if isinstance(v, pd.DataFrame): v = v.iloc[0]
                satırlar[eng] = pd.to_numeric(v, errors="coerce").values; break
    pos = [n for n, i in enumerate(d.index) if _lc(i) == "finansal borÃ§lar"]
    Eğer "pos" ve "Toplam Borç" satırlarda yoksa:
        vs = [pd.to_numeric(d.iloc[n], errors="coerce").fillna(0).values ​​for n in pos]
        satırlar["Toplam Borç"] = np.sum(vs, eksen=0)
        if len(pos) >= 2: rows["Long Term Debt"] = pd.to_numeric(d.iloc[pos[-1]], errors="coerce").values
    Eğer satır yoksa, None döndür.
    return pd.DataFrame(rows, index=d.columns).T

def _stmt(t, name, group):
    fn = getattr(t, "get_" + name)
    try: return fn(financial_group=group) if group else fn()
    Exception dışında: None döndür

def _both(t, name):
    d = _stmt(t, name, None)
    Eğer d boşsa veya "boş" ise, d = _stmt(t, name, "UFRS")
    return d

def fetch(sym):
    bp boş ise, boş değer döndür.
    t = bp.Ticker(sym)
    çıktı = sözlük(bs=_normalize(_both(t, "balance_sheet")), fin=_normalize(_both(t, "income_stmt")), cf=_normalize(_both(t, "cashflow")), info={})
    try: out["info"] = dict(t.info or {})
    İstisna hariç: başarılı
    return out

def analyst(sym):
    bp boş ise, {} döndür.
    t = bp.Ticker(sym); res = {}
    for k in ["analyst_price_targets", "recommendations_summary", "major_holders"]:
        Deneyin:
            v = getattr(t, k)
            res[k] = v.to_dict() eğer hasattr(v, "to_dict") ise, aksi halde v
        except Exception as ex: res[k] = f"hata: {type(ex).__name__}"
    return res

def raw_labels(sym):
    t = bp.Ticker(sym); out = {}
    for k in ["balancesheet", "incomestmt", "cashflow"]:
        Deneyin:
            d = _both(t, k)
            if d is none: Raise ValueError("veri yok (XI_29 ve UFRS denendi)")
            ix = liste(harita(str, d.index)); tuşları = ("kar", "kör", "Özkaynak", "toplam", "faiz", "hasÄ±lat", "satış", "amortisman", "işletme", "nakit", "borç", "finansal", "gider", "yÜkÜmlÜlÜk", "kiralama", "vergi")
            out[k] = (d.shape, [x for x in ix if any(w in _lc(x) for w in keys)][:90], list(map(str, d.columns[:4])), "ilk satÄ±r: " + ix[0])
        except Exception as ex: out[k] = f"hata: {type(ex).__name__}: {str(ex)[:120]}"
    return out
