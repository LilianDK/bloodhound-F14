"""The colour scheme of the UI: navy, blue, cyan and white, in a dark and a light variant.

Dark: deep navy background, cyan accents, white text. Light: white background, navy text,
blue/cyan accents. Every colour the UI uses comes from here (Streamlit theme, sidebar, tables,
timeline, logo).
"""

NAVY_DEEP = "#001244"  # sidebar, darkest areas
NAVY = "#043566"  # page background
NAVY_LIGHT = "#0A3C6F"  # cards, boxes, secondary background
NAVY_LINE = "#174F84"  # grid lines, borders
BLUE = "#1975B8"  # mid blue
CYAN = "#4AAFE7"  # primary accent
CYAN_BRIGHT = "#12ABE5"  # time axis, highlights
AQUA = "#5EE6F2"
STEEL = "#9DB8D9"
STEEL_DARK = "#4F6F99"
TEAL = "#0E8FB5"
ICE = "#B9E4FB"  # muted text, light accents
ICE_LIGHT = "#E8F5FD"  # light mode: cards, secondary background
WHITE = "#FFFFFF"  # text
AMBER = "#FFD54A"  # prototype banner
BLACK = "#1A1A1A"  # text on amber


def rgba(hex_color: str, alpha: float) -> str:
    """CSS rgba() of a scheme colour with transparency."""
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


# Streamlit theme options per mode (the sidebar stays navy in both).
STREAMLIT = {
    "dark": {
        "theme.base": "dark",
        "theme.primaryColor": CYAN,
        "theme.backgroundColor": NAVY,
        "theme.secondaryBackgroundColor": NAVY_LIGHT,
        "theme.textColor": WHITE,
    },
    "light": {
        "theme.base": "light",
        "theme.primaryColor": BLUE,
        "theme.backgroundColor": WHITE,
        "theme.secondaryBackgroundColor": ICE_LIGHT,
        "theme.textColor": NAVY_DEEP,
    },
}
