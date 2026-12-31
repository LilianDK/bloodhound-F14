"""Page frame: dark/light navy-cyan theme and the navy sidebar (animated logo, views)."""

from __future__ import annotations

import streamlit as st

from bloodhound_f14 import theme
from bloodhound_f14.config import settings
from bloodhound_f14.llm import PROVIDERS
from bloodhound_f14.logo import logo_data_uri, pose_data_uri
from bloodhound_f14.ui import scope
from bloodhound_f14.ui.language import language_button, t

SIDEBAR_BLUE = theme.NAVY_DEEP
SIDEBAR_CSS = f"""
<style>
  [data-testid="stSidebar"] {{ background-color: {SIDEBAR_BLUE}; }}
  [data-testid="stSidebar"] * {{ color: {theme.WHITE}; }}
  [data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div,
  [data-testid="stSidebar"] [data-testid="stSelectbox"] [role="group"],
  [data-testid="stSidebar"] [data-testid="stSelectbox"] input {{ background-color: {theme.NAVY}; }}
  [data-testid="stSidebar"] hr {{ border-color: {theme.rgba(theme.ICE, 0.3)}; }}
  [data-testid="stSidebar"] code {{ background: {theme.rgba(theme.CYAN, 0.18)}; color: {theme.ICE}; }}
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
    """True if the dark mode toggle is on (the default)."""
    return st.session_state.get("dark_mode", True)


def apply_theme() -> None:
    """Follow the "Dark mode" toggle: set the navy (dark) or white (light) scheme of theme.py
    and rerun once if anything changed."""
    changed = False
    for key, value in theme.STREAMLIT["dark" if is_dark() else "light"].items():
        if st.get_option(key) != value:
            st._config.set_option(key, value)
            changed = True
    if changed:
        st.rerun()


def sidebar(views: list[str]) -> str:
    """Logo, project, view switch and dark mode toggle. Returns the chosen view."""
    st.markdown(SIDEBAR_CSS, unsafe_allow_html=True)
    st.sidebar.markdown(LOGO_CSS + logo_html(), unsafe_allow_html=True)
    scope.project_select()
    view = st.sidebar.radio(t("View"), views, format_func=t, key="view")
    st.sidebar.divider()
    st.sidebar.toggle(t("Dark mode"), value=True, key="dark_mode")
    language_button()
    return view


# Shown on every view. Remove banner() once the user tests are over.
BANNER_TEXT = (
    "THIS IS A PROTOTYPE AND NOT A FULL APPLICATION. WE ARE CURRENTLY RUNNING USER-CENTRED TESTS."
)


def banner() -> None:
    """Amber prototype notice at the top of every view."""
    st.markdown(
        f'<div class="bh-banner" role="note" style="background:{theme.AMBER};color:{theme.BLACK};'
        f'margin-bottom:0.75rem;padding:6px 16px;font-size:0.85rem;font-weight:700;line-height:1.4;text-align:center">{t(BANNER_TEXT)}</div>',
        unsafe_allow_html=True,
    )


INTRO_TEXT = (
    "bloodhound helps you keep track of meeting results. It reads meeting minutes and finds what was "
    "decided, assumed, risked, required, assigned and left open. It sorts the results into topics and shows "
    "how each topic develops over time, with contradictions and repeated discussions highlighted. "
    "The analysis is done by the language model {model}, which runs locally via {backend} ({host}), not with a "
    "cloud AI service. bloodhound is a prototype. Features and stored data may still change, so long-term "
    "stable operation is not guaranteed. The application runs on our internal infrastructure and is therefore "
    "subject to the same information security approvals as our other internal applications. There is no "
    "connection to a public cloud, such as Copilot."
)


def intro() -> None:
    """Short description above every view: purpose, how it works, prototype, local LLM, no public cloud."""
    cfg = settings()
    backend = PROVIDERS.get(cfg.llm_provider, cfg.llm_provider)
    text = t(INTRO_TEXT, model=cfg.llm_model, backend=backend, host=cfg.llm_url)
    color = theme.STEEL if is_dark() else theme.STEEL_DARK
    st.markdown(
        f'<p class="bh-intro" style="color:{color};font-size:0.85rem;line-height:1.5;margin:0 0 0.5rem 0">'
        f"{text}</p>",
        unsafe_allow_html=True,
    )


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
