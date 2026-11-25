"""Page frame: light/dark theme and the blue sidebar (animated logo, views, LLM status)."""

from __future__ import annotations

import streamlit as st

from bloodhound_f14.llm import LLMStatus, llm_status
from bloodhound_f14.logo import logo_data_uri, pose_data_uri

SIDEBAR_BLUE = "#36488B"
SIDEBAR_CSS = f"""
<style>
  [data-testid="stSidebar"] {{ background-color: {SIDEBAR_BLUE}; }}
  [data-testid="stSidebar"] * {{ color: #F8FAFC; }}
  [data-testid="stSidebar"] hr {{ border-color: rgba(248,250,252,.3); }}
  [data-testid="stSidebar"] code {{ background: rgba(248,250,252,.16); color: #FDE68A; }}
</style>
"""

# The logo dog lives on a 150 s cycle: wagging and panting most of the time; at ~15 s it runs
# a lap around the "bloodhound" name; at ~75 s it sits down, falls asleep (~30 s) and wakes up.
# The poses are three stacked images whose opacity is switched by CSS keyframes. Sizes are for
# the sidebar logo (pixel size 3: the dog is 78 x 57 px, the name about 150 px wide).
LOGO_CYCLE = "150s"
LOGO_CSS = """
<style>
  .bh-logo { position: relative; display: flex; align-items: center; gap: 12px;
             margin: -8px 0 20px 0; padding: 22px 0 22px 0; }
  .bh-dog { position: relative; width: 78px; height: 57px; flex: none; z-index: 2;
            animation: bh-lap CYCLE linear infinite; transform-origin: 50% 50%; }
  .bh-dog img { position: absolute; left: 0; top: 0; image-rendering: pixelated; }
  .bh-dog .awake { animation: bh-awake CYCLE step-end infinite; }
  .bh-dog .sit { opacity: 0; animation: bh-sit CYCLE step-end infinite; }
  .bh-dog .sleep { opacity: 0; animation: bh-sleep CYCLE step-end infinite; }
  .bh-word { font-size: 1.7rem; font-weight: 800; letter-spacing: .02em; line-height: 1; }
  @keyframes bh-lap {
    0%, 10% { transform: translate(0, 0) scale(1, 1); }
    10.6% { transform: translate(50px, -34px) scale(.55, .55); }
    11.8% { transform: translate(200px, -34px) scale(.55, .55); }
    12.3% { transform: translate(235px, 0) scale(.55, .55); }
    12.8% { transform: translate(200px, 34px) scale(-.55, .55); }
    14.0% { transform: translate(50px, 34px) scale(-.55, .55); }
    14.6% { transform: translate(0, 0) scale(-1, 1); }
    15.2%, 100% { transform: translate(0, 0) scale(1, 1); }
  }
  /* awake -> sit (2 s) -> sleep (~30 s) -> sit (1.5 s) -> awake */
  @keyframes bh-awake { 0% { opacity: 1; } 50% { opacity: 0; } 72.5% { opacity: 1; } }
  @keyframes bh-sit { 0% { opacity: 0; } 50% { opacity: 1; } 51.4% { opacity: 0; }
                      71.5% { opacity: 1; } 72.5% { opacity: 0; } }
  @keyframes bh-sleep { 0% { opacity: 0; } 51.4% { opacity: 1; } 71.5% { opacity: 0; } }
  @media (prefers-reduced-motion: reduce) {
    .bh-dog, .bh-dog img { animation: none !important; }
    .bh-dog .sit, .bh-dog .sleep { opacity: 0; }
  }
</style>
""".replace("CYCLE", LOGO_CYCLE)


def is_dark() -> bool:
    """True if the dark mode toggle is on."""
    return st.session_state.get("dark_mode", False)


def apply_theme() -> None:
    """Follow the "Dark mode" toggle: switch the Streamlit theme and rerun once."""
    wanted = "dark" if is_dark() else "light"
    if st.get_option("theme.base") != wanted:
        st._config.set_option("theme.base", wanted)
        st.rerun()


@st.cache_data(ttl=30, show_spinner=False)
def _cached_llm_status() -> LLMStatus:
    return llm_status()


def llm_badge(status: LLMStatus) -> str:
    """Markdown for the sidebar: which model, and whether it can be used right now."""
    if not status.reachable:
        state = "🔴 Ollama not reachable"
    elif not status.model_available:
        state = "🟡 model not pulled yet"
    else:
        state = "🟢 ready"
    return f"**LLM:** `{status.model}` via Ollama  \n{state}"


def sidebar(views: list[str]) -> str:
    """Logo, view switch, dark mode toggle and LLM status. Returns the chosen view."""
    st.markdown(SIDEBAR_CSS, unsafe_allow_html=True)
    st.sidebar.markdown(LOGO_CSS + logo_html(), unsafe_allow_html=True)
    view = st.sidebar.radio("View", views)
    st.sidebar.divider()
    st.sidebar.toggle("Dark mode", key="dark_mode")
    st.sidebar.divider()
    status = _cached_llm_status()
    st.sidebar.markdown(llm_badge(status), help=status.error or f"Ollama at {status.host}")
    return view


def logo_html(pixel: int = 3) -> str:
    """App name with the pixel dog (awake, sitting and sleeping pose stacked)."""
    return f"""
<div class="bh-logo">
  <div class="bh-dog">
    <img class="awake" src="{logo_data_uri(pixel)}" alt="bloodhound logo">
    <img class="sit" src="{pose_data_uri("sit", pixel)}" alt="">
    <img class="sleep" src="{pose_data_uri("sleep", pixel)}" alt="">
  </div>
  <span class="bh-word">bloodhound</span>
</div>
"""
