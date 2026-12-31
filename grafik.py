import numpy as np, pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

YESIL, KIRMIZI = "#16a34a", "#dc2626"


def ciz(d, sym, bars=130, sup=None, res=None, stop=None, rsi=False, haftalik=False, seviye=True):
    d = d.dropna(subset=["close"])
    t = d.iloc[-bars:]
    ix = t.index
    satir = 3 if rsi else 2
    oran = [0.62, 0.18, 0.20] if rsi else [0.78, 0.22]
    fig = make_subplots(rows=satir, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=oran)
    fig.add_trace(go.Candlestick(x=ix, open=t.open, high=t.high, low=t.low, close=t.close, name="Fiyat",
                                 increasing=dict(line=dict(color=YESIL, width=1), fillcolor=YESIL),
                                 decreasing=dict(line=dict(color=KIRMIZI, width=1), fillcolor=KIRMIZI), showlegend=False), row=1, col=1)
    for ad, k, renk, w in [("EMA 20", "ema20", "#f59e0b", 1.6), ("EMA 50", "ema50", "#2563eb", 1.6), ("EMA 200", "ema200", "#7c3aed", 2.0)]:
        if k in t:
            fig.add_trace(go.Scatter(x=ix, y=t[k], name=ad, mode="lines", line=dict(color=renk, width=w), hovertemplate="%{y:.2f}"), row=1, col=1)
    son = float(t.close.iloc[-1])
    lo, hi = float(t.low.min()), float(t.high.max())
    if seviye:
        if sup:
            s_ = max([p for p, _ in sup if p < son], default=None)
            if s_ is not None:
                fig.add_hline(y=s_, line=dict(color=YESIL, dash="dash", width=1.2), annotation_text=f"Destek {s_:.2f}", annotation_position="bottom left", annotation_font=dict(color=YESIL, size=11), row=1, col=1)
                lo = min(lo, s_)
        if res:
            r_ = min([p for p, _ in res if p > son], default=None)
            if r_ is not None:
                fig.add_hline(y=r_, line=dict(color=KIRMIZI, dash="dash", width=1.2), annotation_text=f"Direnç {r_:.2f}", annotation_position="top left", annotation_font=dict(color=KIRMIZI, size=11), row=1, col=1)
                hi = max(hi, r_)
        if stop and np.isfinite(stop) and stop < son:
            fig.add_hline(y=stop, line=dict(color="#6b7280", dash="dot", width=1.2), annotation_text=f"Zarar-kes {stop:.2f}", annotation_position="bottom right", annotation_font=dict(color="#6b7280", size=11), row=1, col=1)
            lo = min(lo, stop)
    fig.add_hline(y=son, line=dict(color="#111827", dash="dot", width=1), annotation_text=f"{son:.2f}", annotation_position="top right", annotation_font=dict(size=12), row=1, col=1)
    pad = (hi - lo) * 0.06
    fig.update_yaxes(range=[lo - pad, hi + pad], row=1, col=1)
    renk = np.where(t.close >= t.open, YESIL, KIRMIZI)
    fig.add_trace(go.Bar(x=ix, y=t.volume, marker_color=renk, name="Hacim", showlegend=False, opacity=0.75, hovertemplate="%{y:,.0f}"), row=2, col=1)
    if "volma" in t:
        fig.add_trace(go.Scatter(x=ix, y=t.volma, name="Hacim ort.", line=dict(color="#6b7280", width=1.2), showlegend=False), row=2, col=1)
    if rsi and "rsi" in t:
        fig.add_trace(go.Scatter(x=ix, y=t.rsi, name="RSI", line=dict(color="#9333ea", width=1.6), showlegend=False), row=3, col=1)
        fig.add_hrect(y0=70, y1=100, fillcolor="rgba(220,38,38,0.08)", line_width=0, row=3, col=1)
        fig.add_hrect(y0=0, y1=30, fillcolor="rgba(22,163,74,0.08)", line_width=0, row=3, col=1)
        fig.update_yaxes(range=[0, 100], tickvals=[30, 50, 70], row=3, col=1)
    fig.update_layout(height=620 if rsi else 540, xaxis_rangeslider_visible=False, margin=dict(l=0, r=10, t=30, b=0), hovermode="x unified",
                      legend=dict(orientation="h", y=1.04, x=0), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", dragmode="pan",
                      title=dict(text=f"{sym} · {'Haftalık' if haftalik else 'Günlük'} · son {son:.2f} ₺", font=dict(size=15), x=0))
    fig.update_xaxes(showgrid=False, showspikes=True, spikethickness=1)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.18)", zeroline=False)
    fig.update_xaxes(range=[ix[0], ix[-1]])
    if not haftalik:
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    return fig


def temiz(sym, bars=130, freq="D", rsi=False, seviye=True):
    import engine as E
    import radar as RD
    df = E.prices(sym)
    if freq == "W":
        d = RD.haftalik(df); bars = min(bars, 104)
    else:
        d = E.indicators(df)
    sup = res = None; stop = None
    try:
        a = RD.analyze(d, (4, 13) if freq == "W" else (5, 21))
        sup, res = a.get("sup"), a.get("res")
        x = d.iloc[-1]
        if "atr" in d and np.isfinite(x.atr):
            stop = float(x.close - 2 * x.atr)
    except Exception:
        pass
    return ciz(d, sym, bars, sup, res, stop, rsi, freq == "W", seviye)
