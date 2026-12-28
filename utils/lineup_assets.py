"""
Visual asset primitives for editorial matchday lineup cards.
Pure Pillow (zero external deps): color harmony, font loading, sculpted Bézier
football kits with club-authentic patterns, atmospheric lighting, and turf pitch.
"""
from __future__ import annotations

import math
import os
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Color & contrast utilities
# ---------------------------------------------------------------------------

RGB = Tuple[int, int, int]
RGBA = Tuple[int, int, int, int]


def hex_to_rgb(value: Optional[str], fallback: RGB = (100, 116, 139)) -> RGB:
    """Parse #RGB or #RRGGBB hex string into an (R, G, B) tuple."""
    if not value:
        return fallback
    s = str(value).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def mix_rgb(a: RGB, b: RGB, t: float) -> RGB:
    """Linearly interpolate between two RGB colors by factor t in [0, 1]."""
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def rgba(rgb: RGB, alpha: int) -> RGBA:
    """Attach an alpha channel (0-255) to an RGB tuple."""
    return (rgb[0], rgb[1], rgb[2], max(0, min(255, int(alpha))))


def luminance(rgb: RGB) -> float:
    """WCAG relative luminance for an sRGB color."""
    def chan(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * chan(rgb[0]) + 0.7152 * chan(rgb[1]) + 0.0722 * chan(rgb[2])


def contrast_ratio(a: RGB, b: RGB) -> float:
    """WCAG contrast ratio between two RGB colors."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def pick_readable_accent(primary: RGB, secondary: RGB) -> RGB:
    """Return an editorial UI accent color that stays crisp on dark charcoal."""
    dark_bg: RGB = (12, 15, 20)
    if contrast_ratio(primary, dark_bg) >= 3.2:
        return primary
    if contrast_ratio(secondary, dark_bg) >= 3.2:
        return secondary
    return mix_rgb(primary, (230, 235, 242), 0.55)


def pick_kit_number_color(primary: RGB, secondary: RGB, pattern: str) -> Tuple[RGB, Optional[RGB]]:
    """Choose a guaranteed-readable squad number fill and optional subtle stroke."""
    # Multi-color patterned kits benefit from a crisp thin backing stroke
    if pattern in ("stripes", "hoops", "half", "band"):
        white: RGB = (250, 251, 252)
        dark: RGB = (15, 20, 28)
        # Prefer white with dark outline on darker kits; dark with white outline only if very bright
        avg_lum = (luminance(primary) + luminance(secondary)) / 2
        if avg_lum > 0.52:
            return (dark, white)
        return (white, dark)

    if contrast_ratio(primary, secondary) >= 2.8:
        return (secondary, None)

    return ((248, 250, 252), None) if luminance(primary) < 0.35 else ((17, 24, 39), None)


def rating_tier_color(rating: Optional[int]) -> RGB:
    """Metallic broadcast tier palette for player OVR ratings."""
    if rating is None:
        return (148, 163, 184)
    val = int(rating)
    if val >= 90:
        return (230, 193, 98)   # Champagne gold
    if val >= 85:
        return (214, 224, 236)  # Platinum silver
    if val >= 80:
        return (126, 211, 178)  # Muted emerald
    if val >= 75:
        return (148, 184, 218)  # Cool slate blue
    return (148, 163, 184)      # Neutral slate


# ---------------------------------------------------------------------------
# Typography & exact ink-centered text helpers
# ---------------------------------------------------------------------------

_DISPLAY_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf",
    "/System/Library/Fonts/Supplemental/Impact.ttf",
    "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
    "/usr/share/fonts/truetype/oswald/Oswald-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSansNarrow-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)

_UI_BOLD_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
)

_UI_REG_CANDIDATES = (
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
)


def _find_first_font(candidates: Tuple[str, ...]) -> Optional[str]:
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


@lru_cache(maxsize=64)
def load_display_font(size: int) -> ImageFont.ImageFont:
    """Load bold condensed sports display font."""
    path = _find_first_font(_DISPLAY_CANDIDATES)
    if path:
        try:
            return ImageFont.truetype(path, max(1, int(size)))
        except Exception:
            pass
    return ImageFont.load_default()


@lru_cache(maxsize=64)
def load_ui_font(size: int, bold: bool = True) -> ImageFont.ImageFont:
    """Load clean geometric UI sans font."""
    path = _find_first_font(_UI_BOLD_CANDIDATES if bold else _UI_REG_CANDIDATES)
    if path:
        try:
            return ImageFont.truetype(path, max(1, int(size)))
        except Exception:
            pass
    return ImageFont.load_default()


def measure_text(text: str, font: ImageFont.ImageFont, tracking: float = 0.0) -> float:
    """Measure rendered width including optional positive letter-spacing."""
    if not text:
        return 0.0
    if tracking == 0.0:
        bbox = font.getbbox(text)
        return float(bbox[2] - bbox[0])
    total = 0.0
    for i, ch in enumerate(text):
        total += font.getlength(ch)
        if i < len(text) - 1:
            total += tracking
    return total


def draw_text_ink_centered(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: RGBA,
    tracking: float = 0.0,
    stroke_width: int = 0,
    stroke_fill: Optional[RGBA] = None,
) -> None:
    """Draw text centered on (cx, cy) using its actual visual ink bbox."""
    if not text:
        return
    if tracking == 0.0:
        bbox = font.getbbox(text)
        x = cx - (bbox[0] + bbox[2]) / 2.0
        y = cy - (bbox[1] + bbox[3]) / 2.0
        draw.text(
            (x, y),
            text,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
        )
        return

    ref_bbox = font.getbbox("H")
    y = cy - (ref_bbox[1] + ref_bbox[3]) / 2.0
    w = measure_text(text, font, tracking=tracking)
    cur_x = cx - w / 2.0
    for ch in text:
        draw.text(
            (cur_x, y),
            ch,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
        )
        cur_x += font.getlength(ch) + tracking


def draw_text_ink_left(
    draw: ImageDraw.ImageDraw,
    x: float,
    cy: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: RGBA,
    tracking: float = 0.0,
) -> float:
    """Draw left-aligned text vertically centered on cy; returns end x."""
    if not text:
        return x
    ref_bbox = font.getbbox("H" if text.isupper() else text)
    y = cy - (ref_bbox[1] + ref_bbox[3]) / 2.0
    if tracking == 0.0:
        bbox = font.getbbox(text)
        draw.text((x - bbox[0], y), text, font=font, fill=fill)
        return x + (bbox[2] - bbox[0])
    cur_x = x
    for ch in text:
        draw.text((cur_x, y), ch, font=font, fill=fill)
        cur_x += font.getlength(ch) + tracking
    return cur_x - tracking


def draw_text_ink_right(
    draw: ImageDraw.ImageDraw,
    right_x: float,
    cy: float,
    text: str,
    font: ImageFont.ImageFont,
    fill: RGBA,
    tracking: float = 0.0,
) -> None:
    """Draw right-aligned text vertically centered on cy."""
    if not text:
        return
    w = measure_text(text, font, tracking=tracking)
    draw_text_ink_left(draw, right_x - w, cy, text, font, fill, tracking=tracking)


# ---------------------------------------------------------------------------
# Smart club & player name formatting
# ---------------------------------------------------------------------------

_NAME_PARTICLES = {"DA", "DE", "DEL", "DER", "DI", "DOS", "DO", "DU", "EL", "AL", "LA", "LE", "MAC", "MC", "SAN", "VAN", "VON"}


def parse_club_title(team_name: str) -> Tuple[Optional[str], str]:
    """Split '[MC] Man City' into ('MC', 'MAN CITY'); derive subtle monogram if untagged."""
    raw = str(team_name).strip()
    if raw.startswith("[") and "]" in raw:
        tag_part, rest = raw[1:].split("]", 1)
        tag = tag_part.strip().upper()[:4]
        clean = rest.strip().upper()
        if clean:
            return (tag or None, clean)
    return (None, raw.upper())


def derive_monogram(club_name: str) -> str:
    """Create a clean 2-3 letter typographic monogram for untagged clubs."""
    ignore = {"FC", "CF", "AC", "SC", "SK", "AFC", "SSC", "SL", "DE", "THE"}
    words = [w for w in club_name.replace("-", " ").split() if w.upper() not in ignore]
    if not words:
        words = club_name.split()
    if len(words) == 1:
        return words[0][:3].upper()
    return "".join(w[0] for w in words[:3]).upper()


def _extract_surname(upper_name: str) -> str:
    """Extract recognizable surname keeping European/Latin connectors intact."""
    parts = [p for p in upper_name.split() if p]
    if len(parts) <= 1:
        return upper_name
    if len(parts) >= 3 and parts[-2] in _NAME_PARTICLES:
        return f"{parts[-2]} {parts[-1]}"
    return parts[-1]


def format_pitch_name(
    raw_name: str,
    font: ImageFont.ImageFont,
    max_width: float,
    duplicate_surnames: set[str],
) -> Tuple[str, ImageFont.ImageFont]:
    """Choose the cleanest recognizable broadcast name that fits max_width without ugly truncation."""
    clean = " ".join(str(raw_name or "PLAYER").strip().split()).upper()
    parts = clean.split()

    # 1. Keep full name if it already fits cleanly
    if measure_text(clean, font, tracking=0.6) <= max_width:
        return (clean, font)

    surname = _extract_surname(clean)
    initial_form = f"{parts[0][0]}. {surname}" if len(parts) >= 2 else clean

    # 2. If another starter shares this surname, prefer initial + surname
    candidates = [initial_form, surname] if surname in duplicate_surnames else [surname, initial_form]
    # Also try keeping short two-word names (e.g. "ROBERTO CARLOS") at slightly tighter size
    if len(parts) == 2 and len(clean) <= 16:
        candidates.insert(0, clean)

    for cand in candidates:
        if measure_text(cand, font, tracking=0.6) <= max_width:
            return (cand, font)

    # 3. Gently step down display font size before ever ellipsizing
    base_size = getattr(font, "size", 36)
    for shrink in (0.90, 0.82, 0.74):
        small_font = load_display_font(int(base_size * shrink))
        for cand in (surname, initial_form):
            if measure_text(cand, small_font, tracking=0.4) <= max_width:
                return (cand, small_font)

    # 4. Last-resort clean single-glyph ellipsis
    smallest = load_display_font(int(base_size * 0.74))
    text = surname
    while len(text) > 2 and measure_text(text + "…", smallest, tracking=0.4) > max_width:
        text = text[:-1].rstrip()
    return (text + "…", smallest)


def fit_text_width(text: str, font: ImageFont.ImageFont, max_width: float, tracking: float = 0.0) -> str:
    """Trim text cleanly with a single ellipsis only when strictly wider than max_width."""
    if measure_text(text, font, tracking=tracking) <= max_width:
        return text
    out = text
    while len(out) > 1 and measure_text(out + "…", font, tracking=tracking) > max_width:
        out = out[:-1].rstrip()
    return out + "…"


# ---------------------------------------------------------------------------
# Club-authentic kit pattern registry
# ---------------------------------------------------------------------------

def detect_kit_pattern(team_name: str, preset_key: Optional[str] = None) -> str:
    """Return an iconic jersey pattern identifier for a given club."""
    key = (preset_key or team_name).strip().lower()
    checks = [
        ("stripes", ("inter", "nerazzurri", "ac milan", "milan", "rossoneri", "juve", "juventus", "newcastle", "atletico", "athletico", "porto", "barcelona", "barca", "barça")),
        ("hoops", ("sporting",)),
        ("band", ("ajax", "paris saint", "psg", "paris sg")),
        ("half", ("galatasaray", "cimbom", "gala")),
        ("sleeves", ("arsenal", "gunners", "aston villa", "villa")),
    ]
    for pattern, tokens in checks:
        if any(tok in key for tok in tokens):
            return pattern
    return "solid"


# ---------------------------------------------------------------------------
# Sculpted 4x supersampled football jersey sprite generator
# ---------------------------------------------------------------------------

def _cubic_bezier(p0: Tuple[float, float], p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], steps: int = 16) -> List[Tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _jersey_polygon(size: int) -> List[Tuple[float, float]]:
    """Build a natural, athletic football shirt outline in normalized [0..size] space."""
    s = size / 280.0
    def pt(x: float, y: float) -> Tuple[float, float]:
        return (x * s, y * s)

    pts: List[Tuple[float, float]] = []
    # Right shoulder from collar out to sleeve top
    pts += _cubic_bezier(pt(108, 38), pt(120, 32), pt(160, 32), pt(172, 38), 10)
    pts += _cubic_bezier(pt(172, 38), pt(194, 42), pt(214, 52), pt(230, 68), 12)
    # Right sleeve outer curve -> cuff
    pts += _cubic_bezier(pt(230, 68), pt(244, 86), pt(254, 108), pt(260, 128), 10)
    pts.append(pt(218, 144))
    # Right armpit into tapered waist and curved hem
    pts += _cubic_bezier(pt(218, 144), pt(210, 129), pt(204, 122), pt(202, 118), 6)
    pts += _cubic_bezier(pt(202, 118), pt(198, 168), pt(198, 210), pt(203, 250), 12)
    # Gently curved bottom hem
    pts += _cubic_bezier(pt(203, 250), pt(164, 258), pt(116, 258), pt(77, 250), 12)
    # Left waist back up to armpit
    pts += _cubic_bezier(pt(77, 250), pt(82, 210), pt(82, 168), pt(78, 118), 12)
    pts += _cubic_bezier(pt(78, 118), pt(76, 122), pt(70, 129), pt(62, 144), 6)
    # Left cuff -> left sleeve outer curve -> left shoulder
    pts.append(pt(20, 128))
    pts += _cubic_bezier(pt(20, 128), pt(26, 108), pt(36, 86), pt(50, 68), 10)
    pts += _cubic_bezier(pt(50, 68), pt(66, 52), pt(86, 42), pt(108, 38), 12)
    return pts


@lru_cache(maxsize=64)
def build_jersey_sprite(
    primary_rgb: RGB,
    secondary_rgb: RGB,
    pattern: str,
    size: int = 280,
    stripe_rgb: Optional[RGB] = None,
) -> Image.Image:
    """Render a sculpted, shaded, anti-aliased RGBA football jersey sprite (cached)."""
    s = size / 280.0
    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    outline_pts = _jersey_polygon(size)
    mdraw.polygon(outline_pts, fill=255)

    # Base fabric layer
    base = Image.new("RGBA", (size, size), rgba(primary_rgb, 255))
    bdraw = ImageDraw.Draw(base)
    pat_col = stripe_rgb or secondary_rgb

    # Authentic club pattern artwork (clipped later by shirt mask)
    if pattern == "stripes":
        stripe_w = int(28 * s)
        start_x = int(size / 2 - stripe_w * 4.5)
        for i in range(9):
            if i % 2 == 1:
                x0 = start_x + i * stripe_w
                bdraw.rectangle([x0, 0, x0 + stripe_w, size], fill=rgba(pat_col, 255))
    elif pattern == "hoops":
        hoop_h = int(26 * s)
        for i in range(11):
            if i % 2 == 1:
                y0 = int(32 * s) + i * hoop_h
                bdraw.rectangle([0, y0, size, y0 + hoop_h], fill=rgba(secondary_rgb, 255))
    elif pattern == "band":
        cx = size // 2
        bw = int(32 * s)
        bdraw.rectangle([cx - bw, 0, cx + bw, size], fill=rgba(pat_col, 255))
        # Subtle pin-edge framing on central band
        edge = mix_rgb(primary_rgb, (255, 255, 255), 0.35)
        bdraw.rectangle([cx - bw - int(3 * s), 0, cx - bw, size], fill=rgba(edge, 180))
        bdraw.rectangle([cx + bw, 0, cx + bw + int(3 * s), size], fill=rgba(edge, 180))
    elif pattern == "half":
        bdraw.rectangle([size // 2, 0, size, size], fill=rgba(secondary_rgb, 255))
    elif pattern == "sleeves":
        # Natural raglan sleeves following shoulder-to-armpit seams
        left_sleeve = (
            [(0, 0), (int(94 * s), 0)]
            + _cubic_bezier((94 * s, 0), (92 * s, 44 * s), (86 * s, 82 * s), (77 * s, 120 * s), 10)
            + [(int(74 * s), size), (0, size)]
        )
        right_sleeve = (
            [(size, 0), (int(186 * s), 0)]
            + _cubic_bezier((186 * s, 0), (188 * s, 44 * s), (194 * s, 82 * s), (203 * s, 120 * s), 10)
            + [(int(206 * s), size), (size, size)]
        )
        bdraw.polygon(left_sleeve, fill=rgba(secondary_rgb, 255))
        bdraw.polygon(right_sleeve, fill=rgba(secondary_rgb, 255))
    else:
        # Modern solid kit with subtle tonal side panels
        panel_col = mix_rgb(primary_rgb, secondary_rgb, 0.20)
        bdraw.polygon([(0, int(116 * s)), (int(90 * s), int(116 * s)), (int(86 * s), size), (0, size)], fill=rgba(panel_col, 95))
        bdraw.polygon([(int(190 * s), int(116 * s)), (size, int(116 * s)), (size, size), (int(194 * s), size)], fill=rgba(panel_col, 95))

    # Cuff trims on both sleeves
    cuff_col = secondary_rgb if pattern not in ("sleeves", "half") else primary_rgb
    bdraw.line([(int(20 * s), int(128 * s)), (int(62 * s), int(144 * s))], fill=rgba(cuff_col, 235), width=max(2, int(8 * s)))
    bdraw.line([(int(260 * s), int(128 * s)), (int(218 * s), int(144 * s))], fill=rgba(cuff_col, 235), width=max(2, int(8 * s)))

    # Bottom hem trim (subtle)
    hem_col = mix_rgb(primary_rgb, (0, 0, 0), 0.24)
    hem_pts = _cubic_bezier((76 * s, 246 * s), (116 * s, 254 * s), (164 * s, 254 * s), (204 * s, 246 * s), 12)
    bdraw.line(hem_pts, fill=rgba(hem_col, 160), width=max(2, int(5 * s)))

    # Procedural 3D fabric shading: soft key-light on upper-left chest, side torso folds
    shade = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shade)
    # Left/right cylindrical shadow strips along torso edges
    sdraw.ellipse([int(-18 * s), int(75 * s), int(102 * s), int(275 * s)], fill=(0, 0, 0, 62))
    sdraw.ellipse([int(178 * s), int(75 * s), int(298 * s), int(275 * s)], fill=(0, 0, 0, 74))
    # Sleeve separation fold creases
    sdraw.line([(int(78 * s), int(118 * s)), (int(94 * s), int(48 * s))], fill=(0, 0, 0, 48), width=max(2, int(5 * s)))
    sdraw.line([(int(202 * s), int(118 * s)), (int(186 * s), int(48 * s))], fill=(0, 0, 0, 56), width=max(2, int(5 * s)))
    # Upper-chest specular soft highlight
    sdraw.ellipse([int(82 * s), int(42 * s), int(184 * s), int(164 * s)], fill=(255, 255, 255, 34))
    # Hem vertical falloff shadow
    for i in range(4):
        yy = int((192 + i * 16) * s)
        sdraw.rectangle([0, yy, size, size], fill=(0, 0, 0, 14))
    shade = shade.filter(ImageFilter.GaussianBlur(radius=max(2, int(11 * s))))
    base = Image.alpha_composite(base, shade)

    # Ribbed crew collar + dark recessed inner-neck curve
    collar_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(collar_layer)
    # Inner dark neck hole (gives instant realistic shirt depth)
    neck_pts = (
        _cubic_bezier((110 * s, 35 * s), (126 * s, 26 * s), (154 * s, 26 * s), (170 * s, 35 * s), 8)
        + _cubic_bezier((170 * s, 35 * s), (158 * s, 56 * s), (122 * s, 56 * s), (110 * s, 35 * s), 8)
    )
    inner_neck = mix_rgb(primary_rgb, (10, 12, 16), 0.72)
    cdraw.polygon(neck_pts, fill=rgba(inner_neck, 255))
    # Ribbed collar outer band
    collar_band = _cubic_bezier((105 * s, 38 * s), (122 * s, 63 * s), (158 * s, 63 * s), (175 * s, 38 * s), 12)
    collar_color = secondary_rgb if contrast_ratio(primary_rgb, secondary_rgb) >= 1.8 else mix_rgb(primary_rgb, (255, 255, 255), 0.25)
    cdraw.line(collar_band, fill=rgba(collar_color, 255), width=max(2, int(7 * s)), joint="curve")
    # Crisp thin rim on neck back
    back_neck = _cubic_bezier((112 * s, 35 * s), (128 * s, 29 * s), (152 * s, 29 * s), (168 * s, 35 * s), 8)
    cdraw.line(back_neck, fill=rgba(collar_color, 190), width=max(1, int(3 * s)))
    base = Image.alpha_composite(base, collar_layer)

    # Apply crisp jersey silhouette mask
    result = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    result.paste(base, (0, 0), mask)

    # Subtle outer contour stroke so dark kits stand cleanly off dark grass
    edge_col = mix_rgb(primary_rgb, (255, 255, 255), 0.28) if luminance(primary_rgb) < 0.08 else mix_rgb(primary_rgb, (0, 0, 0), 0.35)
    edraw = ImageDraw.Draw(result)
    edraw.polygon(outline_pts, outline=rgba(edge_col, 155), width=max(1, int(2.2 * s)))

    return result


# ---------------------------------------------------------------------------
# Atmospheric background & realistic stadium turf pitch
# ---------------------------------------------------------------------------

def build_atmosphere_bg(width: int, height: int, primary: RGB, accent: RGB) -> Image.Image:
    """Create a rich, tactile stadium-night charcoal background with subtle floodlight glow."""
    # Compose at half resolution for speed, then smoothly upscale
    lw, lh = max(1, width // 2), max(1, height // 2)
    base_dark = mix_rgb((11, 14, 20), primary, 0.06)
    img = Image.new("RGBA", (lw, lh), rgba(base_dark, 255))

    grad = Image.linear_gradient("L").resize((lw, lh), Image.Resampling.BILINEAR)
    lift = mix_rgb(base_dark, accent, 0.10)
    top_layer = Image.new("RGBA", (lw, lh), rgba(lift, 255))
    top_mask = grad.transpose(Image.Transpose.FLIP_TOP_BOTTOM).point(lambda v: int(v * 0.55))
    img.paste(top_layer, (0, 0), top_mask)

    # Smooth radial overhead floodlight bloom (clamped softly so no hard seam at any aspect ratio)
    rad_w, rad_h = int(lw * 1.40), int(lh * 1.05)
    rad = Image.radial_gradient("L").resize((rad_w, rad_h), Image.Resampling.BILINEAR)
    rad_inv = rad.point(lambda v: int(((max(0, 255 - v) / 255.0) ** 1.6) * 42))
    bloom_col = mix_rgb(accent, (220, 232, 248), 0.35)
    bloom_layer = Image.new("RGBA", rad_inv.size, rgba(bloom_col, 255))
    img.paste(bloom_layer, ((lw - rad_w) // 2, int(lh * -0.22)), rad_inv)

    noise = Image.effect_noise((max(1, lw // 2), max(1, lh // 2)), 14).resize((lw, lh), Image.Resampling.NEAREST)
    noise_rgba = Image.merge("RGBA", (noise, noise, noise, Image.new("L", (lw, lh), 9)))
    img = Image.alpha_composite(img, noise_rgba)
    return img.resize((width, height), Image.Resampling.BILINEAR)


def draw_stadium_pitch(
    canvas: Image.Image,
    x_center: float,
    top_y: float,
    bottom_y: float,
    top_w: float,
    bottom_w: float,
    accent_rgb: RGB,
    scale: int = 2,
) -> None:
    """Render an anti-aliased twilight broadcast pitch with mowed turf, grain, goals, and chalk lines."""
    S = scale
    cx = x_center * S
    ty, by = top_y * S, bottom_y * S
    tw, bw = top_w * S, bottom_w * S
    ph = by - ty

    def px(norm_x: float, y: float) -> float:
        t = (y - ty) / ph
        w = tw + t * (bw - tw)
        return cx + (norm_x - 0.5) * w

    # 1. Outer recessed apron / run-off surround + grounded soft shadow
    apron_top = ty - 34 * S
    apron_bot = by + 30 * S
    apron_tw = tw + 68 * S
    apron_bw = bw + 66 * S
    apron_poly = [
        (cx - apron_tw / 2, apron_top),
        (cx + apron_tw / 2, apron_top),
        (cx + apron_bw / 2, apron_bot),
        (cx - apron_bw / 2, apron_bot),
    ]

    # Soft drop shadow under pitch panel (blurred at quarter res for speed)
    sh_small = Image.new("RGBA", (canvas.width // 4, canvas.height // 4), (0, 0, 0, 0))
    sh_pts = [(x / 4, (y + 10 * S) / 4) for (x, y) in apron_poly]
    ImageDraw.Draw(sh_small).polygon(sh_pts, fill=(0, 0, 0, 150))
    sh_small = sh_small.filter(ImageFilter.GaussianBlur(radius=max(1, int(3.5 * S))))
    canvas.alpha_composite(sh_small.resize(canvas.size, Image.Resampling.BILINEAR))

    # Dark stadium turf apron
    apron_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    adraw = ImageDraw.Draw(apron_layer)
    adraw.polygon(apron_poly, fill=(17, 32, 23, 255), outline=(255, 255, 255, 28), width=S)
    canvas.alpha_composite(apron_layer)

    # 2. Main mowed grass stripes masked to trapezoid (drawn inside compact pitch box for speed)
    box_x0 = int(cx - bw / 2)
    box_y0 = int(ty)
    box_w = int(bw)
    box_h = int(ph)
    pitch_patch = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(pitch_patch)
    num_stripes = 12
    stripe_h = ph / num_stripes
    turf_dark: RGB = (23, 56, 35)
    turf_light: RGB = (29, 68, 43)

    for i in range(num_stripes):
        sy0 = ty + i * stripe_h
        sy1 = ty + (i + 1) * stripe_h
        col = turf_dark if i % 2 == 0 else turf_light
        pdraw.polygon(
            [
                (px(0, sy0) - box_x0, sy0 - box_y0),
                (px(1, sy0) - box_x0, sy0 - box_y0),
                (px(1, sy1) - box_x0, sy1 - box_y0),
                (px(0, sy1) - box_x0, sy1 - box_y0),
            ],
            fill=rgba(col, 255),
        )

    pitch_mask = Image.new("L", (box_w, box_h), 0)
    ImageDraw.Draw(pitch_mask).polygon(
        [(cx - tw / 2 - box_x0, 0), (cx + tw / 2 - box_x0, 0), (box_w, box_h), (0, box_h)],
        fill=255,
    )

    turf_noise = Image.effect_noise((max(1, box_w // (3 * S)), max(1, box_h // (3 * S))), 22).resize(
        (box_w, box_h), Image.Resampling.BILINEAR
    )
    n_patch = Image.merge("RGBA", (turf_noise, turf_noise, turf_noise, Image.new("L", (box_w, box_h), 18)))
    pitch_patch = Image.alpha_composite(pitch_patch, n_patch)

    # Subtle center floodlight sheen
    spot = Image.radial_gradient("L").resize((box_w, box_h), Image.Resampling.BILINEAR)
    spot_inv = spot.point(lambda v: int(max(0, 255 - v) * 0.22))
    pitch_patch.paste(Image.new("RGBA", (box_w, box_h), (225, 245, 228, 255)), (0, 0), spot_inv)

    # Subtle dark edge vignette inside touchlines
    vig_alpha = spot.point(lambda v: int((v / 255.0) ** 1.8 * 105))
    pitch_patch.paste(Image.new("RGBA", (box_w, box_h), (6, 14, 9, 255)), (0, 0), vig_alpha)

    canvas.paste(pitch_patch, (box_x0, box_y0), pitch_mask)

    # 3. Crisp translucent chalk markings + goal frames & cross-hatched nets on dedicated overlay
    line_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(line_layer)
    line_col: RGBA = (240, 244, 241, 182)
    thin_col: RGBA = (240, 244, 241, 132)
    net_col: RGBA = (240, 244, 241, 46)
    lw_main = max(2, int(2.6 * S))
    lw_sub = max(1, int(1.9 * S))

    # Goal nets (top & bottom) for subtle authentic stadium depth
    def draw_goal(goal_y: float, depth: float, width_norm: float, direction: int) -> None:
        gx0 = px(0.5 - width_norm / 2, goal_y)
        gx1 = px(0.5 + width_norm / 2, goal_y)
        back_y = goal_y + direction * depth
        bx0 = px(0.5 - width_norm / 2, back_y) if direction > 0 else gx0 + 3 * S
        bx1 = px(0.5 + width_norm / 2, back_y) if direction > 0 else gx1 - 3 * S
        ldraw.polygon([(gx0, goal_y), (gx1, goal_y), (bx1, back_y), (bx0, back_y)], fill=(255, 255, 255, 16), outline=thin_col, width=lw_sub)
        # Fine net mesh
        cols = 8
        for k in range(1, cols):
            f = k / cols
            ldraw.line([(gx0 + (gx1 - gx0) * f, goal_y), (bx0 + (bx1 - bx0) * f, back_y)], fill=net_col, width=max(1, S // 2))
        for r in (0.33, 0.66):
            ry = goal_y + direction * depth * r
            rx0 = gx0 + (bx0 - gx0) * r
            rx1 = gx1 + (bx1 - gx1) * r
            ldraw.line([(rx0, ry), (rx1, ry)], fill=net_col, width=max(1, S // 2))

    draw_goal(ty, 22 * S, 0.145, -1)
    draw_goal(by, 18 * S, 0.145, +1)

    # Outer touchline & goal lines
    ldraw.polygon([(cx - tw / 2, ty), (cx + tw / 2, ty), (cx + bw / 2, by), (cx - bw / 2, by)], outline=line_col, width=lw_main)

    # Halfway line, center circle, center spot
    mid_y = (ty + by) / 2
    ldraw.line([(px(0, mid_y), mid_y), (px(1, mid_y), mid_y)], fill=line_col, width=lw_sub)
    cw = (tw + bw) * 0.5 * 0.25
    ch = ph * 0.155
    ldraw.ellipse([cx - cw / 2, mid_y - ch / 2, cx + cw / 2, mid_y + ch / 2], outline=line_col, width=lw_sub)
    ldraw.ellipse([cx - 4.5 * S, mid_y - 3.5 * S, cx + 4.5 * S, mid_y + 3.5 * S], fill=line_col)

    # Top (opponent) penalty area + 6-yard box + spot + arc
    t_box_y = ty + ph * 0.175
    t_bw = 0.50
    ldraw.line([(px(0.5 - t_bw / 2, ty), ty), (px(0.5 - t_bw / 2, t_box_y), t_box_y)], fill=line_col, width=lw_sub)
    ldraw.line([(px(0.5 + t_bw / 2, ty), ty), (px(0.5 + t_bw / 2, t_box_y), t_box_y)], fill=line_col, width=lw_sub)
    ldraw.line([(px(0.5 - t_bw / 2, t_box_y), t_box_y), (px(0.5 + t_bw / 2, t_box_y), t_box_y)], fill=line_col, width=lw_sub)

    t_six_y = ty + ph * 0.068
    t_sw = 0.25
    ldraw.line([(px(0.5 - t_sw / 2, ty), ty), (px(0.5 - t_sw / 2, t_six_y), t_six_y)], fill=thin_col, width=lw_sub)
    ldraw.line([(px(0.5 + t_sw / 2, ty), ty), (px(0.5 + t_sw / 2, t_six_y), t_six_y)], fill=thin_col, width=lw_sub)
    ldraw.line([(px(0.5 - t_sw / 2, t_six_y), t_six_y), (px(0.5 + t_sw / 2, t_six_y), t_six_y)], fill=thin_col, width=lw_sub)

    t_spot_y = ty + ph * 0.118
    ldraw.ellipse([cx - 3.2 * S, t_spot_y - 2.6 * S, cx + 3.2 * S, t_spot_y + 2.6 * S], fill=line_col)
    t_aw, t_ah = cw * 0.56, ch * 0.62
    ldraw.arc([cx - t_aw / 2, t_box_y - t_ah / 2, cx + t_aw / 2, t_box_y + t_ah / 2], start=0, end=180, fill=line_col, width=lw_sub)

    # Bottom (home) penalty area + 6-yard box + spot + arc
    b_box_y = by - ph * 0.195
    b_bw = 0.54
    ldraw.line([(px(0.5 - b_bw / 2, b_box_y), b_box_y), (px(0.5 - b_bw / 2, by), by)], fill=line_col, width=lw_sub)
    ldraw.line([(px(0.5 + b_bw / 2, b_box_y), b_box_y), (px(0.5 + b_bw / 2, by), by)], fill=line_col, width=lw_sub)
    ldraw.line([(px(0.5 - b_bw / 2, b_box_y), b_box_y), (px(0.5 + b_bw / 2, b_box_y), b_box_y)], fill=line_col, width=lw_sub)

    b_six_y = by - ph * 0.075
    b_sw = 0.26
    ldraw.line([(px(0.5 - b_sw / 2, b_six_y), b_six_y), (px(0.5 - b_sw / 2, by), by)], fill=thin_col, width=lw_sub)
    ldraw.line([(px(0.5 + b_sw / 2, b_six_y), b_six_y), (px(0.5 + b_sw / 2, by), by)], fill=thin_col, width=lw_sub)
    ldraw.line([(px(0.5 - b_sw / 2, b_six_y), b_six_y), (px(0.5 + b_sw / 2, b_six_y), b_six_y)], fill=thin_col, width=lw_sub)

    b_spot_y = by - ph * 0.130
    ldraw.ellipse([cx - 3.6 * S, b_spot_y - 3.0 * S, cx + 3.6 * S, b_spot_y + 3.0 * S], fill=line_col)
    b_aw, b_ah = cw * 0.66, ch * 0.72
    ldraw.arc([cx - b_aw / 2, b_box_y - b_ah / 2, cx + b_aw / 2, b_box_y + b_ah / 2], start=180, end=360, fill=line_col, width=lw_sub)

    # 4 corner arcs
    cr = 18 * S
    ldraw.arc([cx - tw / 2 - cr, ty - cr, cx - tw / 2 + cr, ty + cr], start=0, end=90, fill=line_col, width=lw_sub)
    ldraw.arc([cx + tw / 2 - cr, ty - cr, cx + tw / 2 + cr, ty + cr], start=90, end=180, fill=line_col, width=lw_sub)
    ldraw.arc([cx + bw / 2 - cr, by - cr, cx + bw / 2 + cr, by + cr], start=180, end=270, fill=line_col, width=lw_sub)
    ldraw.arc([cx - bw / 2 - cr, by - cr, cx - bw / 2 + cr, by + cr], start=270, end=360, fill=line_col, width=lw_sub)

    # Tiny subtle club-colored pitch side accent markers at halfway line
    ldraw.rectangle([px(0, mid_y) - 10 * S, mid_y - 2 * S, px(0, mid_y) - 4 * S, mid_y + 2 * S], fill=rgba(accent_rgb, 210))
    ldraw.rectangle([px(1, mid_y) + 4 * S, mid_y - 2 * S, px(1, mid_y) + 10 * S, mid_y + 2 * S], fill=rgba(accent_rgb, 210))
    canvas.alpha_composite(line_layer)


def paste_turf_shadow(canvas: Image.Image, cx: float, cy: float, rx: float, ry: float) -> None:
    """Paste a soft elliptical contact shadow under a player jersey."""
    pad = int(max(rx, ry) * 0.7)
    w = int(rx * 2 + pad * 2)
    h = int(ry * 2 + pad * 2)
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([pad, pad, w - pad, h - pad], fill=(5, 10, 7, 138))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(2, int(ry * 0.55))))
    canvas.alpha_composite(sh, (int(cx - w / 2), int(cy - h / 2)))
