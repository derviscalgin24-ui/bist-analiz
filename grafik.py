import numpy as np, pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

YESIL, KIRMIZI = "#16a34a", "#dc2626"
UYARI, TUZAK = "#1d4ed8", "#eab308"
SECENEKLER = ["Trend başlangıcı", "EMA 20", "EMA 50", "EMA 200", "Bollinger", "Fibonacci", "Destek/Direnç", "Trend içi giriş sinyalleri", "Uyumsuzluk sinyalleri", "Tuzaklar", "Formasyonlar", "Mum formasyonları", "Hacim", "RSI", "MACD"]
VARSAYILAN = ["Trend başlangıcı", "EMA 20", "EMA 50", "EMA 200", "Destek/Direnç", "Hacim"]
RADAR_OPS = {"Uyumsuzluk sinyalleri", "Tuzaklar", "Formasyonlar", "Mum formasyonları"}
RADAR_VARSAYILAN = ["Trend başlangıcı", "EMA 20", "EMA 50", "Destek/Direnç", "Uyumsuzluk sinyalleri", "Tuzaklar", "Formasyonlar", "Hacim", "RSI"]
FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]


def supertrend(d, n=10, m=3.0):
    h, l, c = d.high.to_numpy(float), d.low.to_numpy(float), d.close.to_numpy(float)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr = pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    hl2 = (h + l) / 2; ub, lb = hl2 + m * atr, hl2 - m * atr
    fub, flb = ub.copy(), lb.copy(); yon = np.ones(len(c))
    for i in range(1, len(c)):
        fub[i] = ub[i] if (ub[i] < fub[i - 1] or c[i - 1] > fub[i - 1]) else fub[i - 1]
        flb[i] = lb[i] if (lb[i] > flb[i - 1] or c[i - 1] < flb[i - 1]) else flb[i - 1]
        yon[i] = (-1 if c[i] < flb[i] else 1) if yon[i - 1] == 1 else (1 if c[i] > fub[i] else -1)
    hat = np.where(yon == 1, flb, fub)
    out = pd.DataFrame({"hat": hat, "yon": yon}, index=d.index)
    out.iloc[:n] = np.nan
    return out


def sinyaller(d):
    st = supertrend(d); yon = st.yon; c = d.close
    flip_up = (yon == 1) & (yon.shift() == -1); flip_dn = (yon == -1) & (yon.shift() == 1)
    up_pb = (yon == 1) & (c > d.ema20) & (c.shift() <= d.ema20.shift()) & (c > d.ema50) & ~flip_up
    dn_pb = (yon == -1) & (c < d.ema20) & (c.shift() >= d.ema20.shift()) & (c < d.ema50) & ~flip_dn
    return pd.DataFrame({"yon": yon, "hat": st.hat, "flip_up": flip_up.fillna(False), "flip_dn": flip_dn.fillna(False), "up_pb": up_pb.fillna(False), "dn_pb": dn_pb.fillna(False)}, index=d.index)


def _ist(d, maske, yukari, h=10):
    c = d.close.to_numpy(float); idx = np.where(maske.to_numpy(bool))[0]
    r = np.array([(c[i + h] / c[i] - 1) * 100 for i in idx if i + h < len(c)])
    if len(r) == 0:
        return None
    return len(r), float(r.mean()), float(((r > 0) if yukari else (r < 0)).mean() * 100)


def panel(sym):
    import streamlit as st
    import engine as E
    import radar as RD
    df = E.prices(sym)
    d = E.indicators(df)
    try:
        w = RD.haftalik(df)
    except Exception:
        w = None
    sg = sinyaller(d); x = d.iloc[-1]
    sat = []
    yk = float(sg.yon.dropna().iloc[-1]) if sg.yon.notna().any() else np.nan
    sat.append(("Kısa vade (günlük)", yk, "SuperTrend (ATR 10, çarpan 3) yönü; fiyat EMA20 " + ("üstünde" if x.close > x.ema20 else "altında")))
    if w is not None and len(w) > 30:
        yw = float(supertrend(w).yon.dropna().iloc[-1])
        sat.append(("Orta vade (haftalık)", yw, "Haftalık SuperTrend yönü"))
    sl = float(d.ema200.iloc[-1] / d.ema200.iloc[-21] - 1) * 100 if len(d) > 221 else np.nan
    yu = 1.0 if x.close > x.ema200 and (np.isnan(sl) or sl >= 0) else -1.0 if x.close < x.ema200 and (np.isnan(sl) or sl <= 0) else 0.0
    sat.append(("Uzun vade (EMA200)", yu, f"Fiyat EMA200 {'üstünde' if x.close > x.ema200 else 'altında'}" + ("" if np.isnan(sl) else f"; EMA200 eğimi son 1 ayda %{sl:+.1f}")))
    ad = lambda v: "🟢 Yükseliş" if v == 1 else "🔴 Düşüş" if v == -1 else "🟡 Yatay/karışık"
    st.markdown("**Zaman dilimlerinin uyumu**")
    st.dataframe(pd.DataFrame([(a, ad(v), n) for a, v, n in sat], columns=["Zaman dilimi", "Yön", "Dayanak"]), hide_index=True, use_container_width=True)
    ys = [v for _, v, _ in sat]
    if all(v == 1 for v in ys):
        st.success("Üç zaman dilimi de yükseliş yönünde: sinyaller uyumlu.")
    elif all(v == -1 for v in ys):
        st.error("Üç zaman dilimi de düşüş yönünde: yükseliş sinyalleri trendin aksine, zayıf kalır.")
    else:
        st.warning("Zaman dilimleri farklı yönde: kısa vadeli hareket büyük trendin aksine olabilir. Kısa vadeli yükseliş sinyalleri düşüş trendinde sık başarısız olur; teyit bekle.")
    tdv = sg[sg.flip_up | sg.flip_dn]
    if len(tdv):
        son = tdv.index[-1]; yon = "Yükseliş" if sg.loc[son, "flip_up"] else "Düşüş"
        gun = len(d) - 1 - d.index.get_loc(son); gt = (float(x.close) / float(d.close.loc[son]) - 1) * 100
        st.info(f"Son trend dönüşü: {yon} trendi başladı ({son.strftime('%d.%m.%Y')}, {gun} gün önce); sinyalden bugüne %{gt:+.1f}. Veri tarihi: {d.index[-1].strftime('%d.%m.%Y')}.")
    dd = d.tail(750); sd = sg.tail(750)
    rows = []
    for ad_, m, y in [("Yükseliş trendi başladı", sd.flip_up, True), ("Düşüş trendi başladı", sd.flip_dn, False), ("Trend içi AL (geri çekilme sonrası)", sd.up_pb, True), ("Trend içi SAT (tepki sonrası)", sd.dn_pb, False)]:
        s_ = _ist(dd, m, y)
        rows.append((ad_, "-" if s_ is None else s_[0], "-" if s_ is None else f"%{s_[1]:+.1f}", "-" if s_ is None else f"%{s_[2]:.0f}"))
    st.markdown("**Bu hissede sinyaller geçmişte nasıl çalıştı? (son ~3 yıl, 10 gün sonrası)**")
    st.dataframe(pd.DataFrame(rows, columns=["Sinyal", "Adet", "Ort. 10 gün getiri", "Sinyal yönünde sonuçlanma"]), hide_index=True, use_container_width=True)
    st.caption("Sonuçlanma oranı: AL sinyallerinde fiyatın 10 gün sonra yükselmiş, SAT sinyallerinde düşmüş olma yüzdesi. Adet azsa istatistik güvenilmezdir. Geçmiş sonuç gelecek için garanti değildir; yatırım tavsiyesi değildir.")


def config(dokun=False):
    if dokun:
        return {"displayModeBar": False, "scrollZoom": False}
    return {"displayModeBar": False, "staticPlot": True}


def ciz(d, sym, bars=130, secenek=None, sup=None, res=None, stop=None, haftalik=False, sinyal=None, analiz=None, formasyon=None):
    secenek = set(VARSAYILAN if secenek is None else secenek)
    d = d.dropna(subset=["close"])
    t = d.iloc[-bars:]
    ix = t.index
    alt = [k for k in ["Hacim", "RSI", "MACD"] if k in secenek]
    satir = 1 + len(alt)
    oran = [0.64] + [0.36 / len(alt)] * len(alt) if alt else [1]
    fig = make_subplots(rows=satir, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=oran)
    fig.add_trace(go.Candlestick(x=ix, open=t.open, high=t.high, low=t.low, close=t.close, name="Fiyat",
                                 increasing=dict(line=dict(color=YESIL, width=1), fillcolor=YESIL),
                                 decreasing=dict(line=dict(color=KIRMIZI, width=1), fillcolor=KIRMIZI), showlegend=False), row=1, col=1)
    lo, hi = float(t.low.min()), float(t.high.max())
    son = float(t.close.iloc[-1])

    if "Trend başlangıcı" in secenek and len(d) > 30:
        stt = supertrend(d).reindex(ix)
        yu = stt.hat.where(stt.yon == 1); yd = stt.hat.where(stt.yon == -1)
        fig.add_trace(go.Scatter(x=ix, y=yu, mode="lines", line=dict(color=YESIL, width=2.2), name="Yükseliş trendi", connectgaps=False, hovertemplate="%{y:.2f}"), row=1, col=1)
        fig.add_trace(go.Scatter(x=ix, y=yd, mode="lines", line=dict(color=KIRMIZI, width=2.2), name="Düşüş trendi", connectgaps=False, hovertemplate="%{y:.2f}"), row=1, col=1)
        yy = stt.yon.to_numpy()
        gec = [i for i in range(1, len(yy)) if yy[i] != yy[i - 1] and not np.isnan(yy[i]) and not np.isnan(yy[i - 1])]
        for sira, i in enumerate(gec):
            yukari = yy[i] == 1; son_mu = sira == len(gec) - 1
            fig.add_trace(go.Scatter(x=[ix[i]], y=[t.low.iloc[i] * 0.97 if yukari else t.high.iloc[i] * 1.03], mode="markers+text" if son_mu else "markers",
                                     text=["Yükseliş trendi başladı" if yukari else "Düşüş trendi başladı"] if son_mu else None, textposition="bottom center" if yukari else "top center",
                                     textfont=dict(size=11, color=YESIL if yukari else KIRMIZI), name="Trend başlangıcı", showlegend=False,
                                     marker=dict(symbol="triangle-up" if yukari else "triangle-down", size=16, color=YESIL if yukari else KIRMIZI, line=dict(color="white", width=1.5)),
                                     hovertemplate=("Yükseliş" if yukari else "Düşüş") + " trendi başladı: %{x|%d.%m.%Y}<extra></extra>"), row=1, col=1)
            lo, hi = min(lo, float(t.low.iloc[i]) * 0.97), max(hi, float(t.high.iloc[i]) * 1.03)
        if gec or len(yy):
            yon_s = yy[~np.isnan(yy)][-1] if (~np.isnan(yy)).any() else np.nan
            if not np.isnan(yon_s):
                bas = gec[-1] if gec else int(np.argmax(~np.isnan(yy)))
                gun = len(yy) - 1 - bas; getiri = (son / float(t.close.iloc[bas]) - 1) * 100
                birim = "hafta" if haftalik else "gün"
                metin = (f"<b>{'Yükseliş' if yon_s == 1 else 'Düşüş'} trendi</b> · {gun} {birim} önce başladı ({ix[bas].strftime('%d.%m.%Y')}) · sinyalden bugüne %{getiri:+.1f}"
                         if gec else f"<b>{'Yükseliş' if yon_s == 1 else 'Düşüş'} trendi</b> sürüyor (bu dönemde yeni dönüş yok)")
                fig.add_annotation(xref="paper", yref="paper", x=0, y=1.0, yanchor="bottom", xanchor="left", text=metin, showarrow=False, font=dict(size=12, color=YESIL if yon_s == 1 else KIRMIZI))

    if "Bollinger" in secenek and "bb_up" in t:
        fig.add_trace(go.Scatter(x=ix, y=t.bb_lo, mode="lines", line=dict(color="#0ea5e9", width=1.6), name="Bollinger alt", hovertemplate="%{y:.2f}"), row=1, col=1)
        fig.add_trace(go.Scatter(x=ix, y=t.bb_up, mode="lines", line=dict(color="#0ea5e9", width=1.6), fill="tonexty", fillcolor="rgba(14,165,233,0.14)",
                                 name="Bollinger üst", hovertemplate="%{y:.2f}"), row=1, col=1)
        if "bb_mid" in t:
            fig.add_trace(go.Scatter(x=ix, y=t.bb_mid, mode="lines", line=dict(color="#0369a1", width=1.2, dash="dash"), name="Bollinger orta (SMA 20)", hovertemplate="%{y:.2f}"), row=1, col=1)
        lo, hi = min(lo, float(t.bb_lo.min())), max(hi, float(t.bb_up.max()))
    for ad, k, renk, w in [("EMA 20", "ema20", "#f59e0b", 1.6), ("EMA 50", "ema50", "#db2777", 1.6), ("EMA 200", "ema200", "#7c3aed", 2.0)]:
        if ad in secenek and k in t:
            fig.add_trace(go.Scatter(x=ix, y=t[k], name=ad, mode="lines", line=dict(color=renk, width=w), hovertemplate="%{y:.2f}"), row=1, col=1)

    if "Fibonacci" in secenek:
        ih, il = int(np.argmax(t.high.values)), int(np.argmin(t.low.values))
        ph, pl = float(t.high.iloc[ih]), float(t.low.iloc[il])
        yuk = il < ih
        x0 = ix[min(ih, il)]
        if ph > pl:
            def fp(r):
                return ph - r * (ph - pl) if yuk else pl + r * (ph - pl)
            fig.add_shape(type="rect", x0=x0, x1=ix[-1], y0=fp(0.382), y1=fp(0.618), fillcolor="rgba(250,204,21,0.14)", line_width=0, layer="below", row=1, col=1)
            fig.add_trace(go.Scatter(x=[ix[il], ix[ih]], y=[pl, ph], mode="lines", line=dict(color="#a16207", width=1.2, dash="dot"), name="Fibonacci dalgası", showlegend=False, hoverinfo="skip"), row=1, col=1)
            for r in FIB:
                y = fp(r); onem = r in (0.382, 0.5, 0.618)
                fig.add_shape(type="line", x0=x0, x1=ix[-1], y0=y, y1=y, line=dict(color="#ca8a04" if onem else "#9ca3af", width=1.4 if onem else 1, dash="solid" if onem else "dot"), row=1, col=1)
                fig.add_annotation(x=ix[-1], y=y, text=f"{r:g} · {y:.2f}", showarrow=False, xanchor="left", xshift=4, font=dict(size=10, color="#a16207" if onem else "#6b7280"), row=1, col=1)
            lo, hi = min(lo, pl), max(hi, ph)

    if "Destek/Direnç" in secenek:
        for p_, _ in sorted([x for x in (sup or []) if x[0] < son], key=lambda x: -x[0])[:2]:
            fig.add_hline(y=p_, line=dict(color=YESIL, dash="dash", width=1.2), annotation_text=f"Destek {p_:.2f}", annotation_position="bottom left", annotation_font=dict(color=YESIL, size=11), row=1, col=1)
            lo = min(lo, p_)
        for p_, _ in sorted([x for x in (res or []) if x[0] > son], key=lambda x: x[0])[:2]:
            fig.add_hline(y=p_, line=dict(color=KIRMIZI, dash="dash", width=1.2), annotation_text=f"Direnç {p_:.2f}", annotation_position="top left", annotation_font=dict(color=KIRMIZI, size=11), row=1, col=1)
            hi = max(hi, p_)
        if stop and np.isfinite(stop) and stop < son:
            fig.add_hline(y=stop, line=dict(color="#6b7280", dash="dot", width=1.2), annotation_text=f"Zarar-kes {stop:.2f}", annotation_position="bottom right", annotation_font=dict(color="#6b7280", size=11), row=1, col=1)
            lo = min(lo, stop)

    if "Trend içi giriş sinyalleri" in secenek and len(d) > 60:
        sg = sinyaller(d).reindex(ix)
        for ad, kol, sem, renk, ky, kat in [("Trend içi AL (geri çekilme sonrası)", "up_pb", "circle", YESIL, 0.975, 1), ("Trend içi SAT (tepki sonrası)", "dn_pb", "circle", KIRMIZI, 1.025, -1)]:
            m = sg[kol].fillna(False).to_numpy(bool)
            if m.any():
                xs = ix[m]; ys = (t.low[m] * ky) if kat > 0 else (t.high[m] * ky)
                fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=ad, marker=dict(symbol="triangle-up" if kat > 0 else "triangle-down", size=9, color=renk, opacity=0.9),
                                         text=[f"{ad}: genel trendle aynı yönde giriş" for _ in xs], hovertemplate="%{text}<extra></extra>"), row=1, col=1)

    def tarih(i):
        return d.index[i] if 0 <= i < len(d) else None
    gor = lambda dt: dt is not None and dt >= ix[0]
    if analiz is not None and (RADAR_OPS & secenek):
        if "Uyumsuzluk sinyalleri" in secenek:
            try:
                yt = float(supertrend(d).yon.dropna().iloc[-1])
            except Exception:
                yt = 0.0
            say = {1: 0, -1: 0}
            for dv in analiz.get("div", []):
                t1, t2 = tarih(dv["i1"]), tarih(dv["i2"])
                if not (gor(t1) and gor(t2)):
                    continue
                yukari = dv["yon"] > 0
                uyumlu = (yukari and yt == 1) or ((not yukari) and yt == -1)
                renk = (YESIL if yukari else KIRMIZI) if uyumlu else UYARI
                k = "low" if dv["kind"] == "dip" else "high"
                fig.add_trace(go.Scatter(x=[t1, t2], y=[d[k].iloc[dv["i1"]], d[k].iloc[dv["i2"]]], mode="lines", line=dict(color=renk, width=2.2, dash="dot"), showlegend=False, hoverinfo="skip"), row=1, col=1)
                for ri, kk in enumerate(alt, start=2):
                    if kk == dv["ind"]:
                        arr = d.rsi if kk == "RSI" else d.macd
                        fig.add_trace(go.Scatter(x=[t1, t2], y=[arr.iloc[dv["i1"]], arr.iloc[dv["i2"]]], mode="lines+markers", line=dict(color=renk, width=2.2), showlegend=False, hoverinfo="skip"), row=ri, col=1)
                say[dv["yon"]] += 1
                kayma = 0.035 * (say[dv["yon"]] - 1)
                y0 = float(d.low.iloc[dv["i2"]]) * (0.965 - kayma) if yukari else float(d.high.iloc[dv["i2"]]) * (1.035 + kayma)
                etiket = ("Yükseliş" if yukari else "Düşüş") + (" devam sinyali" if uyumlu else " dönüş uyarısı (trend aleyhine, teyit bekle)")
                fig.add_trace(go.Scatter(x=[t2], y=[y0], mode="markers+text", text=[etiket + " · " + dv["tip"]], textposition="bottom center" if yukari else "top center",
                                         textfont=dict(size=10, color=renk), showlegend=False, marker=dict(symbol="triangle-up" if yukari else "triangle-down", size=14, color=renk, line=dict(color="white", width=1.5)),
                                         hovertemplate=dv["ack"] + "<extra></extra>"), row=1, col=1)
                lo, hi = min(lo, y0 * 0.97), max(hi, y0 * 1.03)
        if "Tuzaklar" in secenek:
            for tp in analiz.get("traps", []):
                dt = tarih(tp["idx"])
                if not gor(dt):
                    continue
                yukari = tp["yon"] > 0; j = tp["idx"]
                y0 = float(d.low.iloc[j]) * 0.955 if yukari else float(d.high.iloc[j]) * 1.045
                ad = tp["tip"].split(" (")[0]
                sonuc = "satıcılar tuzağa düştü → yükseliş olasılığı" if yukari else "alıcılar tuzağa düştü → düşüş olasılığı"
                fig.add_shape(type="line", x0=dt, x1=ix[-1], y0=tp["seviye"], y1=tp["seviye"], line=dict(color=YESIL if yukari else TUZAK, width=1.4, dash="dot"), row=1, col=1)
                fig.add_trace(go.Scatter(x=[dt], y=[y0], mode="markers+text", text=[f"{ad}: {sonuc}"],
                                         textposition="bottom center" if yukari else "top center", textfont=dict(size=10, color="#166534" if yukari else "#854d0e"), showlegend=False,
                                         marker=dict(symbol="star", size=18, color=YESIL if yukari else TUZAK, line=dict(color="#166534" if yukari else "#854d0e", width=1.2)), hovertemplate=tp["ack"] + "<extra></extra>"), row=1, col=1)
                lo, hi = min(lo, y0 * 0.97), max(hi, y0 * 1.03)
        if "Mum formasyonları" in secenek:
            for cd in analiz.get("candles", []):
                dt = tarih(cd["idx"])
                if not gor(dt):
                    continue
                renk = YESIL if cd["yon"] > 0 else KIRMIZI if cd["yon"] < 0 else "#6b7280"
                fig.add_trace(go.Scatter(x=[dt], y=[float(d.high.iloc[cd["idx"]]) * 1.02], mode="markers+text", text=[cd["ad"]], textposition="top center",
                                         textfont=dict(size=9, color=renk), marker=dict(size=7, color=renk), showlegend=False, hoverinfo="skip"), row=1, col=1)
        ozet = f"Radar: {analiz.get('sinyal', '')} (puan {analiz.get('puan', 0):+.0f})"
        fig.add_annotation(xref="paper", yref="paper", x=1, y=1.0, yanchor="bottom", xanchor="right", text=ozet, showarrow=False, font=dict(size=12, color="#374151"))
    if "Formasyonlar" in secenek and formasyon:
        fl = sorted(formasyon, key=lambda p: -p.get("Guven", 0))[:2]
        for p in fl:
            renk = YESIL if p["Yon"] == "Yükseliş" else KIRMIZI if p["Yon"] == "Düşüş" else "#6b7280"
            x0 = ix[max(0, len(ix) - 45)]
            for ad_, k_, st_ in [("Seviye", "Seviye", "dash"), ("Hedef", "Hedef", "dot"), ("İptal", "Iptal", "dot")]:
                v_ = p.get(k_)
                if v_ is None or not np.isfinite(v_):
                    continue
                fig.add_shape(type="line", x0=x0, x1=ix[-1], y0=v_, y1=v_, line=dict(color=renk if ad_ != "İptal" else "#6b7280", width=1.3, dash=st_), row=1, col=1)
                fig.add_annotation(x=x0, y=v_, text=f"{p['Formasyon']} {ad_.lower()} {v_:.2f}", showarrow=False, xanchor="left", yanchor="bottom", font=dict(size=10, color=renk if ad_ != "İptal" else "#6b7280"), row=1, col=1)
                if abs(v_ / son - 1) < 0.3:
                    lo, hi = min(lo, v_), max(hi, v_)
        ft = " | ".join(f"{p['Formasyon']} ({p['Yon']}, {p['Durum']}, güven %{p['Guven']})" for p in fl)
        fig.add_annotation(xref="paper", yref="paper", x=0, y=0.0 if False else 1.0, yanchor="top", xanchor="left", yshift=-4, text="Formasyon: " + ft, showarrow=False, font=dict(size=11, color="#374151"), bgcolor="rgba(255,255,255,0.7)")

    fig.add_hline(y=son, line=dict(color="#6b7280", dash="dot", width=1), annotation_text=f"{son:.2f}", annotation_position="top right", annotation_font=dict(size=12), row=1, col=1)
    pad = (hi - lo) * 0.06
    fig.update_yaxes(range=[lo - pad, hi + pad], row=1, col=1)

    for i, k in enumerate(alt, start=2):
        if k == "Hacim":
            renk = np.where(t.close >= t.open, YESIL, KIRMIZI)
            fig.add_trace(go.Bar(x=ix, y=t.volume, marker_color=renk, name="Hacim", showlegend=False, opacity=0.75, hovertemplate="%{y:,.0f}"), row=i, col=1)
            if "volma" in t:
                fig.add_trace(go.Scatter(x=ix, y=t.volma, name="Hacim ort.", line=dict(color="#6b7280", width=1.2), showlegend=False), row=i, col=1)
        if k == "RSI" and "rsi" in t:
            fig.add_trace(go.Scatter(x=ix, y=t.rsi, name="RSI", line=dict(color="#9333ea", width=1.6), showlegend=False), row=i, col=1)
            fig.add_hrect(y0=70, y1=100, fillcolor="rgba(220,38,38,0.08)", line_width=0, row=i, col=1)
            fig.add_hrect(y0=0, y1=30, fillcolor="rgba(22,163,74,0.08)", line_width=0, row=i, col=1)
            fig.update_yaxes(range=[0, 100], tickvals=[30, 50, 70], row=i, col=1)
        if k == "MACD" and "macd" in t:
            fig.add_trace(go.Bar(x=ix, y=t.mhist, marker_color=np.where(t.mhist >= 0, YESIL, KIRMIZI), name="MACD hist.", showlegend=False, opacity=0.7), row=i, col=1)
            fig.add_trace(go.Scatter(x=ix, y=t.macd, name="MACD", line=dict(color="#2563eb", width=1.4), showlegend=False), row=i, col=1)
            fig.add_trace(go.Scatter(x=ix, y=t.msig, name="Sinyal", line=dict(color="#f59e0b", width=1.4), showlegend=False), row=i, col=1)

    fig.update_layout(height=470 + 130 * len(alt), xaxis_rangeslider_visible=False, margin=dict(l=0, r=60 if "Fibonacci" in secenek else 10, t=60, b=0), hovermode="x unified",
                      legend=dict(orientation="h", y=1.09, x=0), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", dragmode="pan",
                      title=dict(text=f"{sym} · {'Haftalık' if haftalik else 'Günlük'} · son {son:.2f} ₺", font=dict(size=15), x=0, y=0.99))
    fig.update_xaxes(showgrid=False, showspikes=True, spikethickness=1)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.18)", zeroline=False)
    fig.update_xaxes(range=[ix[0], ix[-1]])
    if not haftalik:
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    return fig


def ciz_hisse(full, sym, bars, secenek):
    import engine as E
    sup, res = E.sr(full)
    stop = None
    try:
        x = full.iloc[-1]
        stop = float(x.close - 2 * x.atr)
    except Exception:
        pass
    sinyal = None
    try:
        sinyal = E.signals(full)
    except Exception:
        pass
    analiz = formasyon = None
    if RADAR_OPS & set(secenek or []):
        try:
            import radar as RD
            analiz = RD.analyze(full)
        except Exception:
            pass
        try:
            import patterns as PTN
            formasyon = PTN.detect(full)
        except Exception:
            pass
    return ciz(full, sym, bars, secenek, sup, res, stop, False, sinyal, analiz, formasyon)


def temiz(sym, bars=130, freq="D", secenek=None):
    import engine as E
    import radar as RD
    df = E.prices(sym)
    if freq == "W":
        d = RD.haftalik(df); bars = min(bars, 104)
        sup = res = None; stop = None
        try:
            a = RD.analyze(d, (4, 13)); sup, res = a.get("sup"), a.get("res")
            stop = float(d.close.iloc[-1] - 2 * d.atr.iloc[-1])
        except Exception:
            pass
        analiz = None
        if RADAR_OPS & set(secenek or []):
            try:
                analiz = RD.analyze(d, (4, 13))
            except Exception:
                pass
        return ciz(d, sym, bars, secenek, sup, res, stop, True, None, analiz, None)
    return ciz_hisse(E.indicators(df), sym, bars, secenek)
