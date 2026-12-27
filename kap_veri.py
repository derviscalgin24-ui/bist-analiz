import pandas as pd

def kap_ozet(ticker):
    try:
        import asyncio, inspect
        from kap import server as S
    except Exception:
        return None, "kap-mcp kurulu değil. requirements.txt dosyasına 'kap-mcp' satırını ekleyip uygulamayı yeniden başlat."
    try:
        fn = getattr(S, "get_company_financials"); fn = getattr(fn, "fn", fn)
    except Exception:
        return None, "kap-mcp içinde beklenen fonksiyon bulunamadı (sürüm farkı olabilir)."
    last = "Veri alınamadı."
    for y, p in [(2026, 3), (2026, 2), (2025, 4)]:
        try:
            res = fn(ticker, y, p)
            if inspect.isawaitable(res): res = asyncio.run(res)
            if isinstance(res, dict) and not res.get("error"):
                return res, f"KAP {y} dönem kodu {p} (1=3A, 2=6A, 3=9A, 4=Yıllık)"
            last = str(res)[:200]
        except Exception as e:
            last = str(e)[:200]
    return None, last

def satirlar(res, sheet="balance_sheet", n=25):
    d = res.get(sheet) or {}
    return pd.DataFrame([(k, v) for k, v in list(d.items())[:n]], columns=["Kalem", "TL"])
