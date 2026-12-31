import gzip, json, os, shutil, sys, time
import engine as E
import kalite as K

GZ = os.path.join(E.BASE, "bist.db.gz")
HAFTA = 7 * 86400

def unpack():
    if os.path.exists(GZ):
        with gzip.open(GZ, "rb") as f, open(E.DB, "wb") as o: shutil.copyfileobj(f, o)

def pack():
    con = E.db(); con.execute("PRAGMA wal_checkpoint(FULL)"); con.commit(); con.close()
    with open(E.DB, "rb") as f, gzip.open(GZ, "wb", compresslevel=9) as o: shutil.copyfileobj(f, o)

def taze_olanlar():
    con = K._init(); rows = con.execute("SELECT symbol, j, updated FROM quality").fetchall(); con.close()
    return {s for s, j, u in rows if '"mig": 9' in (j or "") and time.time() - (u or 0) < HAFTA}

def isaretle(syms):
    con = K._init()
    for s in syms:
        r = con.execute("SELECT j FROM quality WHERE symbol=?", (s,)).fetchone()
        if r:
            try: d = json.loads(r[0]); d["mig"] = 9; con.execute("UPDATE quality SET j=? WHERE symbol=?", (json.dumps(d), s))
            except Exception: pass
    con.commit(); con.close()

if __name__ == "__main__":
    t0 = time.time(); unpack(); E.db().close()
    print("Fiyatlar...", flush=True); E.update_prices()
    print("Temel veri...", flush=True); E.update_fund()
    E.mark_update()
    pack(); print("Fiyat paketi hazir", round(time.time() - t0), "sn", flush=True)
    try:
        import kar_tarama as KT
        print("Kar/zarar...", flush=True); KT.update(); pack(); print("Kar/zarar paketi hazir", flush=True)
    except Exception as ex:
        print("Kar/zarar hatasi", ex, flush=True)
    done = taze_olanlar(); todo = [s for s in E.SYMBOLS if s not in done]
    print("Kalite icin", len(todo), "hisse islenecek", flush=True)
    for i in range(0, len(todo), 100):
        if time.time() - t0 > 4.5 * 3600: print("Sure doldu, kalan sonraki calismada", flush=True); break
        part = todo[i:i + 100]
        K.update_quality(part); isaretle(part); pack()
        print("Kalite paketi hazir", min(i + 100, len(todo)), "/", len(todo), round(time.time() - t0), "sn", flush=True)
