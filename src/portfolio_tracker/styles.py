"""Jarvis look: fonts, colours and card styles shared by every page."""

import streamlit as st
from PIL import Image, ImageDraw

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');

/* Fonts: Inter for everything, Space Grotesk for headings */
html, body, .stApp, button, input, textarea, select {
    font-family: 'Inter', system-ui, sans-serif;
}
h1, h2, h3, h4, h5, h6 {
    font-family: 'Space Grotesk', 'Inter', sans-serif !important;
    font-weight: 600 !important;
    letter-spacing: -0.01em;
}

/* Page width and the empty bar Streamlit puts on top */
.block-container { max-width: 1360px; padding-top: 3.25rem; }
/* Streamlit's see-through top strip covers our page bar: let clicks pass through it,
   except on its own buttons (Deploy and the menu) */
header[data-testid="stHeader"], header[data-testid="stHeader"] * { background: transparent; pointer-events: none; }
header[data-testid="stHeader"] button, header[data-testid="stHeader"] a { pointer-events: auto; }

/* Numbers: small grey label, big number, digits that line up */
[data-testid="stMetricLabel"] p { font-size: 0.78rem; color: #8A96AD; }
[data-testid="stMetricValue"] {
    font-size: 1.7rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
}

/* Cards: any st.container whose key starts with "card" */
[class*="st-key-card"] {
    background: #0E1524;
    border: 1px solid #1C2638;
    border-radius: 14px;
    padding: 18px 20px;
}

/* Softer captions and buttons */
[data-testid="stCaptionContainer"] { color: #8A96AD; }
.stButton button, [data-testid="stPopover"] button { border-radius: 10px; font-weight: 500; }
/* Buy button green, Sell button red */
.st-key-submit_BUY button { background: #16A34A !important; border-color: #16A34A !important; color: #FFFFFF !important; }
.st-key-submit_SELL button { background: #DC2626 !important; border-color: #DC2626 !important; color: #FFFFFF !important; }
.st-key-stock_buy button { background: #16A34A !important; border-color: #16A34A !important; color: #FFFFFF !important; }
.st-key-stock_sell button { border-color: #DC2626 !important; color: #FCA5A5 !important; }
.st-key-landing_login button { background: #E6EBF2 !important; color: #070B14 !important; border-color: #E6EBF2 !important; font-weight: 600 !important; }
.st-key-top_login button { background: #E6EBF2 !important; color: #070B14 !important; border-color: #E6EBF2 !important; }
.st-key-landing_login button, .st-key-landing_demo button { padding: 0.7rem 1rem; }
</style>
"""


def inject_styles() -> None:
    """Add the Jarvis CSS to the page. Call once, right after st.set_page_config."""
    st.html(CSS)



def jarvis_icon(size: int = 128) -> Image.Image:
    """The Jarvis 'J' mark (white J, blue dot) on a dark rounded square, for the browser tab."""
    big = size * 4  # draw large, then shrink, for smooth edges
    s = big / 64
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, big - 1, big - 1], radius=int(14 * s), fill="#0E1524")

    def curve(p0, p1, p2, steps=24):
        return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1])
                for t in (i / steps for i in range(steps + 1))]

    # Same J shape as the logo, moved to sit in the middle of the square.
    points = curve((14, 34), (14, 52), (27, 52)) + curve((27, 52), (39, 52), (42, 40)) + [(49, 16)]
    points = [(x * s, y * s) for x, y in points]
    # Paint the J as many overlapping round dots along the path: smooth, even thickness.
    radius = 4 * s
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        steps = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 / 2))
        for i in range(steps + 1):
            x, y = x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps
            draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill="white")
    cx, cy, r = 51 * s, 10 * s, 6 * s
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#3B82F6")
    return img.resize((size, size), Image.LANCZOS)