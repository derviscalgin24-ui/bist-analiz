import gzip, os, shutil, sys, time
import engine as E
import kalite as K

GZ = os.path.join(E.BASE, "bist.db.gz")

def unpack():
    if os.path.exists(GZ):
        with gzip.open(GZ, "rb") as f, open(E.DB, "wb") as o: shutil.copyfileobj(f, o)

def pack():
    con = E.db(); con.execute("PRAGMA wal_checkpoint(FULL)"); con.commit(); con.close()
    with open(E.DB, "rb") as f, gzip.open(GZ, "wb", compresslevel=9) as o: shutil.copyfileobj(f, o)

if __name__ == "__main__":
    t0 = time.time(); unpack(); E.db().close()
    print("Fiyatlar...", flush=True); E.update_prices()
    print("Temel veri...", flush=True); E.update_fund()
    E.mark_update()
    pack(); print("Fiyat paketi hazir", round(time.time() - t0), "sn", flush=True)
    if K.needs_update(7):
        print("Kalite verisi...", flush=True); K.update_quality(E.SYMBOLS)
        pack(); print("Kalite paketi hazir", round(time.time() - t0), "sn", flush=True)
