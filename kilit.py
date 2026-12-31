import streamlit as st
from streamlit.delta_generator import DeltaGenerator

_ADLAR = ["slider", "number_input", "selectbox", "multiselect", "checkbox", "radio", "toggle",
          "text_input", "select_slider", "data_editor", "file_uploader", "text_area"]
_ANAHTAR = "genel_kilit"


def _sar(fn):
    if getattr(fn, "_kilitli", False):
        return fn

    def w(*a, **k):
        if k.get("key") != _ANAHTAR and st.session_state.get(_ANAHTAR, False):
            k["disabled"] = True
        return fn(*a, **k)
    w._kilitli = True
    return w


def kur():
    for ad in _ADLAR:
        try:
            if hasattr(DeltaGenerator, ad):
                setattr(DeltaGenerator, ad, _sar(getattr(DeltaGenerator, ad)))
            if hasattr(st, ad):
                setattr(st, ad, _sar(getattr(st, ad)))
        except Exception:
            pass
    with st.sidebar:
        st.checkbox("🔒 Tüm ayarları kilitle", key=_ANAHTAR,
                    help="Açıkken tüm sayfalardaki çubuk ve kutular değişmez. Yanlışlıkla dokunmayı önler.")
    return st.session_state.get(_ANAHTAR, False)
