"""
Adaptive Matchday Starting 11 & Squad Lineup Card Generator.
Renders broadcast-quality matchday program graphics inspired by classic football posters.
Dynamically adapts kit colors, GK kits, mascots, crests, slogans, and chants
to any mentioned world club or custom user-created club.
"""
from __future__ import annotations

import io
import math
import os
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont

from config import SUPPORTED_FORMATIONS, DEFAULT_FORMATION, POSITION_CATEGORIES


def get_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load the cleanest available sans-serif font across macOS, Linux, and container environments."""
    candidates = [
        # macOS
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        # Linux / Render / Debian / Ubuntu
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf" if bold else "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


# Complete, mathematically exact tactical coordinates for all 37 formations.
EXACT_FORMATION_COORDS: Dict[str, List[Tuple[str, float, float]]] = {
    # ── 3-Back ──
    "3-1-4-2": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("CDM", 0.50, 0.63),
        ("LM", 0.13, 0.48), ("CM", 0.38, 0.48), ("CM", 0.62, 0.48), ("RM", 0.87, 0.48),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "3-2-4-1": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("LM", 0.13, 0.44), ("CAM", 0.38, 0.35), ("CAM", 0.62, 0.35), ("RM", 0.87, 0.44),
        ("ST", 0.50, 0.15),
    ],
    "3-4-1-2": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("LM", 0.13, 0.52), ("CM", 0.38, 0.52), ("CM", 0.62, 0.52), ("RM", 0.87, 0.52),
        ("CAM", 0.50, 0.35),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "3-4-2-1": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("LM", 0.13, 0.52), ("CM", 0.38, 0.52), ("CM", 0.62, 0.52), ("RM", 0.87, 0.52),
        ("CAM", 0.34, 0.32), ("CAM", 0.66, 0.32),
        ("ST", 0.50, 0.15),
    ],
    "3-4-3 Diamond": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("CDM", 0.50, 0.63),
        ("LM", 0.13, 0.48), ("RM", 0.87, 0.48),
        ("CAM", 0.50, 0.35),
        ("LW", 0.18, 0.20), ("ST", 0.50, 0.15), ("RW", 0.82, 0.20),
    ],
    "3-4-3 Flat": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("LM", 0.13, 0.48), ("CM", 0.38, 0.48), ("CM", 0.62, 0.48), ("RM", 0.87, 0.48),
        ("LW", 0.18, 0.20), ("ST", 0.50, 0.15), ("RW", 0.82, 0.20),
    ],
    "3-5-1-1": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("LM", 0.13, 0.48), ("CM", 0.50, 0.48), ("RM", 0.87, 0.48),
        ("CF", 0.50, 0.32),
        ("ST", 0.50, 0.15),
    ],
    "3-5-2": [
        ("GK", 0.50, 0.90),
        ("CB", 0.24, 0.77), ("CB", 0.50, 0.78), ("CB", 0.76, 0.77),
        ("CDM", 0.36, 0.64), ("CDM", 0.64, 0.64),
        ("LM", 0.13, 0.48), ("CAM", 0.50, 0.36), ("RM", 0.87, 0.48),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],

    # ── 4-Back ──
    "4-1-2-1-2 Narrow": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.50, 0.63),
        ("CM", 0.32, 0.48), ("CM", 0.68, 0.48),
        ("CAM", 0.50, 0.33),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-1-2-1-2 Wide": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.50, 0.63),
        ("LM", 0.14, 0.46), ("RM", 0.86, 0.46),
        ("CAM", 0.50, 0.33),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-1-3-2": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.50, 0.63),
        ("LM", 0.14, 0.45), ("CM", 0.50, 0.45), ("RM", 0.86, 0.45),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-1-3-2 Attacking": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.50, 0.63),
        ("CAM", 0.24, 0.42), ("CAM", 0.50, 0.38), ("CAM", 0.76, 0.42),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-1-4-1": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.50, 0.63),
        ("LM", 0.14, 0.44), ("CM", 0.38, 0.44), ("CM", 0.62, 0.44), ("RM", 0.86, 0.44),
        ("ST", 0.50, 0.15),
    ],
    "4-2-1-3": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("CAM", 0.50, 0.42),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "4-2-1-3 Attack": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("CAM", 0.50, 0.42),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "4-2-2-2": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("CAM", 0.28, 0.40), ("CAM", 0.72, 0.40),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-2-3-1 Narrow": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("CAM", 0.26, 0.38), ("CAM", 0.50, 0.35), ("CAM", 0.74, 0.38),
        ("ST", 0.50, 0.15),
    ],
    "4-2-3-1 Wide": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("LM", 0.14, 0.42), ("CAM", 0.50, 0.36), ("RM", 0.86, 0.42),
        ("ST", 0.50, 0.15),
    ],
    "4-2-4": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CM", 0.36, 0.52), ("CM", 0.64, 0.52),
        ("LW", 0.16, 0.22), ("ST", 0.38, 0.15), ("ST", 0.62, 0.15), ("RW", 0.84, 0.22),
    ],
    "4-3-1-2": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CM", 0.26, 0.52), ("CM", 0.50, 0.54), ("CM", 0.74, 0.52),
        ("CAM", 0.50, 0.34),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-3-2-1": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CM", 0.26, 0.54), ("CM", 0.50, 0.56), ("CM", 0.74, 0.54),
        ("CAM", 0.35, 0.34), ("CAM", 0.65, 0.34),
        ("ST", 0.50, 0.15),
    ],
    "4-3-3 Attack": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CM", 0.34, 0.54), ("CM", 0.66, 0.54),
        ("CAM", 0.50, 0.38),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "4-3-3 Balanced": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CM", 0.28, 0.50), ("CM", 0.50, 0.52), ("CM", 0.72, 0.50),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "4-3-3 Flat": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CM", 0.28, 0.50), ("CM", 0.50, 0.50), ("CM", 0.72, 0.50),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "4-3-3 Defend": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.36, 0.63), ("CDM", 0.64, 0.63),
        ("CM", 0.50, 0.44),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "4-3-3 False 9": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.50, 0.63),
        ("CM", 0.32, 0.48), ("CM", 0.68, 0.48),
        ("LW", 0.17, 0.20), ("CF", 0.50, 0.25), ("RW", 0.83, 0.20),
    ],
    "4-3-3 Holding": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("CDM", 0.50, 0.63),
        ("CM", 0.32, 0.46), ("CM", 0.68, 0.46),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "4-4-1-1 Attack": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("LM", 0.14, 0.48), ("CM", 0.38, 0.52), ("CM", 0.62, 0.52), ("RM", 0.86, 0.48),
        ("CAM", 0.50, 0.33),
        ("ST", 0.50, 0.15),
    ],
    "4-4-1-1 Midfield": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("LM", 0.14, 0.48), ("CM", 0.38, 0.48), ("CM", 0.62, 0.48), ("RM", 0.86, 0.48),
        ("CAM", 0.50, 0.32),
        ("ST", 0.50, 0.15),
    ],
    "4-4-2 Flat": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("LM", 0.14, 0.46), ("CM", 0.38, 0.46), ("CM", 0.62, 0.46), ("RM", 0.86, 0.46),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-4-2 Holding": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("LM", 0.14, 0.48), ("CDM", 0.36, 0.62), ("CDM", 0.64, 0.62), ("RM", 0.86, 0.48),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "4-5-1 Attack": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("LM", 0.14, 0.40), ("CM", 0.50, 0.56), ("CAM", 0.34, 0.36), ("CAM", 0.66, 0.36), ("RM", 0.86, 0.40),
        ("ST", 0.50, 0.15),
    ],
    "4-5-1 Flat": [
        ("GK", 0.50, 0.90),
        ("LB", 0.14, 0.75), ("CB", 0.38, 0.78), ("CB", 0.62, 0.78), ("RB", 0.86, 0.75),
        ("LM", 0.13, 0.46), ("CM", 0.31, 0.48), ("CM", 0.50, 0.48), ("CM", 0.69, 0.48), ("RM", 0.87, 0.46),
        ("ST", 0.50, 0.15),
    ],

    # ── 5-Back ──
    "5-2-1-2": [
        ("GK", 0.50, 0.90),
        ("LWB", 0.12, 0.68), ("CB", 0.31, 0.78), ("CB", 0.50, 0.79), ("CB", 0.69, 0.78), ("RWB", 0.88, 0.68),
        ("CM", 0.36, 0.50), ("CM", 0.64, 0.50),
        ("CAM", 0.50, 0.34),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "5-2-3": [
        ("GK", 0.50, 0.90),
        ("LWB", 0.12, 0.68), ("CB", 0.31, 0.78), ("CB", 0.50, 0.79), ("CB", 0.69, 0.78), ("RWB", 0.88, 0.68),
        ("CM", 0.36, 0.48), ("CM", 0.64, 0.48),
        ("LW", 0.17, 0.22), ("ST", 0.50, 0.15), ("RW", 0.83, 0.22),
    ],
    "5-3-2": [
        ("GK", 0.50, 0.90),
        ("LWB", 0.12, 0.68), ("CB", 0.31, 0.78), ("CB", 0.50, 0.79), ("CB", 0.69, 0.78), ("RWB", 0.88, 0.68),
        ("CM", 0.28, 0.48), ("CM", 0.50, 0.48), ("CM", 0.72, 0.48),
        ("ST", 0.36, 0.15), ("ST", 0.64, 0.15),
    ],
    "5-4-1 Diamond": [
        ("GK", 0.50, 0.90),
        ("LWB", 0.12, 0.68), ("CB", 0.31, 0.78), ("CB", 0.50, 0.79), ("CB", 0.69, 0.78), ("RWB", 0.88, 0.68),
        ("CDM", 0.50, 0.60),
        ("LM", 0.15, 0.46), ("RM", 0.85, 0.46),
        ("CAM", 0.50, 0.33),
        ("ST", 0.50, 0.15),
    ],
    "5-4-1 Flat": [
        ("GK", 0.50, 0.90),
        ("LWB", 0.12, 0.68), ("CB", 0.31, 0.78), ("CB", 0.50, 0.79), ("CB", 0.69, 0.78), ("RWB", 0.88, 0.68),
        ("LM", 0.15, 0.48), ("CM", 0.38, 0.48), ("CM", 0.62, 0.48), ("RM", 0.85, 0.48),
        ("ST", 0.50, 0.15),
    ],
}


# ==============================================================================
# Comprehensive Global Club Brand Registry
# ==============================================================================
CLUB_PRESETS: Dict[str, Dict[str, Any]] = {
    "manchester united": {
        "display_name": "MANCHESTER UNITED",
        "primary": "#DA291C",
        "secondary": "#FFFFFF",
        "dark": "#0F172A",
        "gk_primary": "#18181B",
        "gk_secondary": "#FFFFFF",
        "accent": "#C70101",
        "slogan_1": "LEAD. ADAPT. WIN.",
        "slogan_2": "UNITED IS THE WAY.",
        "chant": "GLORY GLORY MAN UNITED.",
        "mascot": "devil",
    },
    "real madrid": {
        "display_name": "REAL MADRID",
        "primary": "#FFFFFF",
        "secondary": "#00529F",
        "dark": "#0F172A",
        "border_kit": "#00529F",
        "gk_primary": "#EE9A00",
        "gk_secondary": "#000000",
        "accent": "#00529F",
        "slogan_1": "THE KINGS OF EUROPE.",
        "slogan_2": "¡HALA MADRID Y NADA MÁS!",
        "chant": "HISTORIA QUE TÚ HICISTE, HISTORIA POR HACER.",
        "mascot": "crown",
    },
    "barcelona": {
        "display_name": "FC BARCELONA",
        "primary": "#A50044",
        "secondary": "#EDBB00",
        "dark": "#004D98",
        "gk_primary": "#004D98",
        "gk_secondary": "#EDBB00",
        "accent": "#004D98",
        "slogan_1": "MORE THAN A CLUB.",
        "slogan_2": "MÉS QUE UN CLUB.",
        "chant": "TOTS UNITS FEM FORÇA - FORÇA BARÇA!",
        "mascot": "star",
    },
    "arsenal": {
        "display_name": "ARSENAL FC",
        "primary": "#EF0107",
        "secondary": "#FFFFFF",
        "dark": "#023474",
        "gk_primary": "#023474",
        "gk_secondary": "#FFFFFF",
        "accent": "#EF0107",
        "slogan_1": "VICTORIA CONCORDIA CRESCIT.",
        "slogan_2": "NORTH LONDON IS RED.",
        "chant": "COME ON YOU GUNNERS!",
        "mascot": "cannon",
    },
    "liverpool": {
        "display_name": "LIVERPOOL FC",
        "primary": "#C8102E",
        "secondary": "#FFFFFF",
        "dark": "#00B2A9",
        "gk_primary": "#18181B",
        "gk_secondary": "#FFFFFF",
        "accent": "#C8102E",
        "slogan_1": "THIS IS ANFIELD.",
        "slogan_2": "WE ARE LIVERPOOL.",
        "chant": "YOU'LL NEVER WALK ALONE.",
        "mascot": "bird",
    },
    "chelsea": {
        "display_name": "CHELSEA FC",
        "primary": "#034694",
        "secondary": "#FFFFFF",
        "dark": "#DBA111",
        "gk_primary": "#EE9A00",
        "gk_secondary": "#000000",
        "accent": "#034694",
        "slogan_1": "PRIDE OF LONDON.",
        "slogan_2": "BLUE IS THE COLOUR.",
        "chant": "CARE FREE, WHEREVER YOU MAY BE.",
        "mascot": "lion",
    },
    "manchester city": {
        "display_name": "MANCHESTER CITY",
        "primary": "#6CABDD",
        "secondary": "#1C2C5B",
        "dark": "#1C2C5B",
        "gk_primary": "#1C2C5B",
        "gk_secondary": "#FFFFFF",
        "accent": "#6CABDD",
        "slogan_1": "SUPERBIA IN PROELIO.",
        "slogan_2": "THIS IS OUR CITY.",
        "chant": "BLUE MOON, YOU SAW ME STANDING ALONE.",
        "mascot": "ship",
    },
    "tottenham": {
        "display_name": "TOTTENHAM HOTSPUR",
        "primary": "#FFFFFF",
        "secondary": "#132257",
        "dark": "#132257",
        "border_kit": "#132257",
        "gk_primary": "#FDB913",
        "gk_secondary": "#132257",
        "accent": "#132257",
        "slogan_1": "TO DARE IS TO DO.",
        "slogan_2": "COME ON YOU SPURS.",
        "chant": "GLORY GLORY TOTTENHAM HOTSPUR.",
        "mascot": "bird",
    },
    "bayern munich": {
        "display_name": "FC BAYERN MÜNCHEN",
        "primary": "#DC052D",
        "secondary": "#FFFFFF",
        "dark": "#0066B2",
        "gk_primary": "#18181B",
        "gk_secondary": "#FFFFFF",
        "accent": "#DC052D",
        "slogan_1": "STERN DES SÜDENS.",
        "slogan_2": "MIA SAN MIA.",
        "chant": "FC BAYERN, FOREVER NUMBER ONE!",
        "mascot": "star",
    },
    "borussia dortmund": {
        "display_name": "BORUSSIA DORTMUND",
        "primary": "#FDE100",
        "secondary": "#000000",
        "dark": "#000000",
        "gk_primary": "#334155",
        "gk_secondary": "#FDE100",
        "accent": "#FDE100",
        "slogan_1": "ECHTE LIEBE.",
        "slogan_2": "YELLOW WALL FOREVER.",
        "chant": "HEJA BVB, HEJA BVB!",
        "mascot": "star",
    },
    "bayer leverkusen": {
        "display_name": "BAYER 04 LEVERKUSEN",
        "primary": "#E32221",
        "secondary": "#FFFFFF",
        "dark": "#000000",
        "gk_primary": "#000000",
        "gk_secondary": "#FFFFFF",
        "accent": "#E32221",
        "slogan_1": "WERKSELF INVICTUS.",
        "slogan_2": "DIE WERKSELF SIEGT.",
        "chant": "LEVERKUSEN, UNSER LEBEN!",
        "mascot": "lion",
    },
    "paris saint-germain": {
        "display_name": "PARIS SAINT-GERMAIN",
        "primary": "#004170",
        "secondary": "#DA291C",
        "dark": "#004170",
        "gk_primary": "#00965E",
        "gk_secondary": "#FFFFFF",
        "accent": "#DA291C",
        "slogan_1": "ICI C'EST PARIS.",
        "slogan_2": "PARIS EST MAGIQUE.",
        "chant": "ALLEZ PARIS SAINT-GERMAIN!",
        "mascot": "crest",
    },
    "juventus": {
        "display_name": "JUVENTUS FC",
        "primary": "#000000",
        "secondary": "#FFFFFF",
        "dark": "#000000",
        "border_kit": "#FFFFFF",
        "gk_primary": "#E25822",
        "gk_secondary": "#000000",
        "accent": "#000000",
        "slogan_1": "FINO ALLA FINE.",
        "slogan_2": "FORZA JUVE.",
        "chant": "JUVENTUS, STORIA DI UN GRANDE AMORE.",
        "mascot": "star",
    },
    "ac milan": {
        "display_name": "AC MILAN",
        "primary": "#AC1B24",
        "secondary": "#000000",
        "dark": "#000000",
        "gk_primary": "#008844",
        "gk_secondary": "#FFFFFF",
        "accent": "#AC1B24",
        "slogan_1": "SEMPRE MILAN.",
        "slogan_2": "ROSSONERI NEL CUORE.",
        "chant": "FORZA LOTTA VINCERAI!",
        "mascot": "devil",
    },
    "inter milan": {
        "display_name": "INTER MILANO",
        "primary": "#0068A8",
        "secondary": "#000000",
        "dark": "#000000",
        "gk_primary": "#E25822",
        "gk_secondary": "#000000",
        "accent": "#0068A8",
        "slogan_1": "NOT FOR EVERYONE.",
        "slogan_2": "FORZA INTER.",
        "chant": "C'È SOLO L'INTER, PER SEMPRE.",
        "mascot": "star",
    },
    "atletico madrid": {
        "display_name": "ATLÉTICO DE MADRID",
        "primary": "#CB3524",
        "secondary": "#FFFFFF",
        "dark": "#1A2B4C",
        "gk_primary": "#1A2B4C",
        "gk_secondary": "#FFFFFF",
        "accent": "#CB3524",
        "slogan_1": "CORAJE Y CORAZÓN.",
        "slogan_2": "NUNCA DEJJES DE CREER.",
        "chant": "AÚPA ATLETI, SIEMPRE ADELANTE!",
        "mascot": "crest",
    },
    "napoli": {
        "display_name": "SSC NAPOLI",
        "primary": "#12A0D7",
        "secondary": "#FFFFFF",
        "dark": "#0B3054",
        "gk_primary": "#18181B",
        "gk_secondary": "#FFFFFF",
        "accent": "#12A0D7",
        "slogan_1": "FORZA NAPOLI SEMPRE.",
        "slogan_2": "VESUVIO NEL CUORE.",
        "chant": "UN GIORNO ALL'IMPROVVISO!",
        "mascot": "crest",
    },
    "aston villa": {
        "display_name": "ASTON VILLA FC",
        "primary": "#670E36",
        "secondary": "#95BFE5",
        "dark": "#670E36",
        "gk_primary": "#EAA322",
        "gk_secondary": "#000000",
        "accent": "#670E36",
        "slogan_1": "PREPARED.",
        "slogan_2": "UP THE VILLA.",
        "chant": "VILLA, VILLA, WE LOVE THE VILLA!",
        "mascot": "lion",
    },
    "newcastle": {
        "display_name": "NEWCASTLE UNITED",
        "primary": "#000000",
        "secondary": "#FFFFFF",
        "dark": "#000000",
        "border_kit": "#000000",
        "gk_primary": "#E25822",
        "gk_secondary": "#000000",
        "accent": "#000000",
        "slogan_1": "HOWAY THE LADS.",
        "slogan_2": "GEORDIE NATION.",
        "chant": "TOON TOON, BLACK AND WHITE ARMY!",
        "mascot": "crest",
    },
    "ajax": {
        "display_name": "AFC AJAX",
        "primary": "#D2122E",
        "secondary": "#FFFFFF",
        "dark": "#000000",
        "gk_primary": "#18181B",
        "gk_secondary": "#FFFFFF",
        "accent": "#D2122E",
        "slogan_1": "WIJ ZIJN AJAX.",
        "slogan_2": "DE BESTE VAN DE STAD.",
        "chant": "AJAX AMSTERDAM FOREVER!",
        "mascot": "crest",
    },
    "benfica": {
        "display_name": "SL BENFICA",
        "primary": "#E21B23",
        "secondary": "#FFFFFF",
        "dark": "#1E293B",
        "gk_primary": "#18181B",
        "gk_secondary": "#FFFFFF",
        "accent": "#E21B23",
        "slogan_1": "E PLURIBUS UNUM.",
        "slogan_2": "O GLORIOSO SLB.",
        "chant": "EU AMO O BENFICA!",
        "mascot": "bird",
    },
    "sporting cp": {
        "display_name": "SPORTING CP",
        "primary": "#008050",
        "secondary": "#FFFFFF",
        "dark": "#1E293B",
        "gk_primary": "#18181B",
        "gk_secondary": "#FFFFFF",
        "accent": "#008050",
        "slogan_1": "ESFORÇO, DEDICAÇÃO, DEVOÇÃO E GLÓRIA.",
        "slogan_2": "ONDE VAI UM, VÃO TODOS.",
        "chant": "VIVA O SPORTING CLUBE DE PORTUGAL!",
        "mascot": "lion",
    },
    "porto": {
        "display_name": "FC PORTO",
        "primary": "#003882",
        "secondary": "#FFFFFF",
        "dark": "#003882",
        "gk_primary": "#E25822",
        "gk_secondary": "#000000",
        "accent": "#003882",
        "slogan_1": "SOMOS PORTO.",
        "slogan_2": "A VITÓRIA É O NOSSO DESTINO.",
        "chant": "FORÇA PORTO, ALLEZ!",
        "mascot": "dragon",
    },
    "beastly": {
        "display_name": "BEASTLY FC",
        "primary": "#F59E0B",
        "secondary": "#07110A",
        "dark": "#07110A",
        "gk_primary": "#10B981",
        "gk_secondary": "#07110A",
        "accent": "#F59E0B",
        "slogan_1": "DOMINATE. EMPOWER. CONQUER.",
        "slogan_2": "THE BEAST OF THE PITCH.",
        "chant": "BEASTLY BANK - UNSTOPPABLE DYNASTY!",
        "mascot": "crest",
    },
    "nottingham forest": {
        "display_name": "NOTTINGHAM FOREST",
        "primary": "#DD0000",
        "secondary": "#FFFFFF",
        "dark": "#0E2340",
        "border_kit": "#0E2340",
        "gk_primary": "#FDB913",
        "gk_secondary": "#000000",
        "accent": "#DD0000",
        "slogan_1": "CITY GROUND PRIDE.",
        "slogan_2": "YOU'VE LOST THAT LOVIN' FEELIN'.",
        "chant": "MULL OF KINTYRE, OH MIST ROLLING IN FROM THE TRENT!",
        "mascot": "tree",
    },
    "galatasaray": {
        "display_name": "GALATASARAY SK",
        "primary": "#A90432",
        "secondary": "#FDB913",
        "dark": "#1A050B",
        "border_kit": "#FDB913",
        "gk_primary": "#18181B",
        "gk_secondary": "#FDB913",
        "accent": "#FDB913",
        "slogan_1": "CIMBOM BOM.",
        "slogan_2": "SARAYIN EFENDİLERİ.",
        "chant": "RE RE RE, RA RA RA, GALATASARAY GALATASARAY CİMBOMBOM!",
        "mascot": "lion",
    },
}

# Club alias mappings for robust detection
CLUB_ALIASES: Dict[str, str] = {
    "mufc": "manchester united",
    "man utd": "manchester united",
    "man united": "manchester united",
    "united": "manchester united",
    "rma": "real madrid",
    "madrid": "real madrid",
    "los blancos": "real madrid",
    "barca": "barcelona",
    "barça": "barcelona",
    "fcb": "barcelona",
    "blaugrana": "barcelona",
    "afc": "arsenal",
    "gunners": "arsenal",
    "lfc": "liverpool",
    "reds": "liverpool",
    "cfc": "chelsea",
    "blues": "chelsea",
    "mcfc": "manchester city",
    "man city": "manchester city",
    "city": "manchester city",
    "spurs": "tottenham",
    "thfc": "tottenham",
    "tottenham hotspur": "tottenham",
    "bayern": "bayern munich",
    "fc bayern": "bayern munich",
    "bvb": "borussia dortmund",
    "dortmund": "borussia dortmund",
    "leverkusen": "bayer leverkusen",
    "psg": "paris saint-germain",
    "paris": "paris saint-germain",
    "paris sg": "paris saint-germain",
    "juve": "juventus",
    "bianconeri": "juventus",
    "milan": "ac milan",
    "ac millan": "ac milan",
    "rossoneri": "ac milan",
    "inter": "inter milan",
    "inter millan": "inter milan",
    "internazionale": "inter milan",
    "nerazzurri": "inter milan",
    "atleti": "atletico madrid",
    "atletico": "atletico madrid",
    "athletico madrid": "atletico madrid",
    "colchoneros": "atletico madrid",
    "avfc": "aston villa",
    "villa": "aston villa",
    "nufc": "newcastle",
    "toon": "newcastle",
    "nottingham forrest": "nottingham forest",
    "notts forest": "nottingham forest",
    "nffc": "nottingham forest",
    "forest": "nottingham forest",
    "gala": "galatasaray",
    "cimbom": "galatasaray",
    "gs": "galatasaray",
    "slb": "benfica",
    "sporting": "sporting cp",
    "fcp": "porto",
    "beastlybank": "beastly",
    "beastly fc": "beastly",
}


def get_preset_choices() -> List[str]:
    """Returns canonical list of supported world club presets."""
    return [
        "Aston Villa",
        "Arsenal",
        "Inter Milan",
        "AC Milan",
        "Bayern Munich",
        "Barcelona",
        "Real Madrid",
        "Manchester United",
        "Manchester City",
        "Atlético Madrid",
        "Nottingham Forest",
        "Liverpool",
        "Juventus",
        "Napoli",
        "Newcastle",
        "Borussia Dortmund",
        "Chelsea",
        "Tottenham Hotspur",
        "Paris Saint-Germain (PSG)",
        "Galatasaray",
    ]


def resolve_club_preset(name: str) -> Optional[Dict[str, Any]]:
    """Resolve a club preset dictionary by canonical name, lowercase key, or alias."""
    key = str(name).strip().lower()
    if key in CLUB_PRESETS:
        return dict(CLUB_PRESETS[key])
    target = CLUB_ALIASES.get(key)
    if target and target in CLUB_PRESETS:
        return dict(CLUB_PRESETS[target])
    for k, v in CLUB_PRESETS.items():
        if k in key or key in k:
            return dict(v)
    for alias, target_key in CLUB_ALIASES.items():
        if alias in key and target_key in CLUB_PRESETS:
            return dict(CLUB_PRESETS[target_key])
    return None


def get_club_theme(
    team_name: str,
    role_color: Optional[str] = None,
    custom_branding: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Intelligently resolve the club brand identity.
    Checks:
    1. Custom branding from database (if provided).
    2. Preset registry by exact or alias match.
    3. Custom dynamic theme based on Discord role color, generating harmonized kits & slogans.
    """
    clean_team = team_name.strip()
    key = clean_team.lower()

    # 1. Custom Branding from database
    if custom_branding:
        pri = custom_branding.get("kit_primary")
        if pri:
            sec = custom_branding.get("kit_secondary") or "#FFFFFF"
            return {
                "display_name": clean_team.upper(),
                "primary": pri,
                "secondary": sec,
                "dark": "#0F172A",
                "gk_primary": "#1E293B" if pri.lower() not in ["#1e293b", "#18181b"] else "#F59E0B",
                "gk_secondary": "#FFFFFF",
                "accent": pri,
                "slogan_1": custom_branding.get("slogan_1") or "PASSION. POWER. PRIDE.",
                "slogan_2": custom_branding.get("slogan_2") or "VICTORY IS OUR DESTINY.",
                "chant": custom_branding.get("chant") or f"THE PRIDE OF {clean_team.upper()}.",
                "mascot": "crest",
                "logo_url": custom_branding.get("logo_url"),
            }

    # 2. Check Aliases & Presets
    matched_key = CLUB_ALIASES.get(key)
    if not matched_key:
        for alias, target in CLUB_ALIASES.items():
            if alias in key:
                matched_key = target
                break

    if not matched_key:
        for preset_key in CLUB_PRESETS:
            if preset_key in key or key in preset_key:
                matched_key = preset_key
                break

    if matched_key and matched_key in CLUB_PRESETS:
        theme = dict(CLUB_PRESETS[matched_key])
        theme["display_name"] = clean_team.upper()
        return theme

    # 3. Dynamic Theme for Custom Server Clubs
    primary_color = role_color or "#0F766E"
    if not primary_color.startswith("#"):
        primary_color = f"#{primary_color}"
    if len(primary_color) not in [4, 7]:
        primary_color = "#0F766E"

    return {
        "display_name": clean_team.upper(),
        "primary": primary_color,
        "secondary": "#FFFFFF",
        "dark": "#0F172A",
        "gk_primary": "#1E293B",
        "gk_secondary": "#FFFFFF",
        "accent": primary_color,
        "slogan_1": "PASSION. POWER. PRIDE.",
        "slogan_2": "VICTORY IS OUR DESTINY.",
        "chant": f"THE PRIDE OF {clean_team.upper()}.",
        "mascot": "crest",
    }


def draw_mascot(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    mascot_type: str,
    color: str,
    size: float = 24.0,
) -> None:
    """Draw an iconic vector mascot / emblem for the club."""
    s = size / 24.0
    if mascot_type == "devil":
        draw.line([(cx, cy - 8 * s), (cx, cy + 14 * s)], fill=color, width=max(1, int(2.5 * s)))
        draw.line([(cx - 9 * s, cy - 2 * s), (cx + 9 * s, cy - 2 * s)], fill=color, width=max(1, int(2.5 * s)))
        draw.line([(cx - 9 * s, cy - 2 * s), (cx - 9 * s, cy - 10 * s)], fill=color, width=max(1, int(2.5 * s)))
        draw.polygon([(cx - 11 * s, cy - 8 * s), (cx - 9 * s, cy - 14 * s), (cx - 7 * s, cy - 8 * s)], fill=color)
        draw.line([(cx + 9 * s, cy - 2 * s), (cx + 9 * s, cy - 10 * s)], fill=color, width=max(1, int(2.5 * s)))
        draw.polygon([(cx + 7 * s, cy - 8 * s), (cx + 9 * s, cy - 14 * s), (cx + 11 * s, cy - 8 * s)], fill=color)
        draw.polygon([(cx - 3 * s, cy - 6 * s), (cx, cy - 14 * s), (cx + 3 * s, cy - 6 * s)], fill=color)
    elif mascot_type == "crown":
        pts = [
            (cx - 11 * s, cy + 7 * s), (cx + 11 * s, cy + 7 * s),
            (cx + 10 * s, cy - 5 * s), (cx + 4 * s, cy), (cx, cy - 9 * s),
            (cx - 4 * s, cy), (cx - 10 * s, cy - 5 * s)
        ]
        draw.polygon(pts, fill=color)
        draw.line([(cx - 11 * s, cy + 9 * s), (cx + 11 * s, cy + 9 * s)], fill=color, width=max(1, int(2.5 * s)))
    elif mascot_type == "cannon":
        draw.rounded_rectangle([cx - 11 * s, cy - 5 * s, cx + 9 * s, cy], radius=2, fill=color)
        draw.ellipse([cx - 5 * s, cy - 2 * s, cx + 7 * s, cy + 9 * s], outline=color, width=max(1, int(2.5 * s)))
    elif mascot_type == "lion":
        pts = [
            (cx - 5 * s, cy + 9 * s), (cx + 7 * s, cy + 9 * s),
            (cx + 6 * s, cy + 2 * s), (cx + 9 * s, cy - 2 * s),
            (cx + 5 * s, cy - 8 * s), (cx, cy - 10 * s),
            (cx - 5 * s, cy - 5 * s), (cx - 3 * s, cy + 2 * s)
        ]
        draw.polygon(pts, fill=color)
    elif mascot_type == "bird":
        pts = [
            (cx, cy - 11 * s), (cx + 8 * s, cy - 3 * s), (cx + 5 * s, cy + 4 * s),
            (cx + 2 * s, cy + 9 * s), (cx - 2 * s, cy + 9 * s),
            (cx - 5 * s, cy + 4 * s), (cx - 8 * s, cy - 3 * s)
        ]
        draw.polygon(pts, fill=color)
    elif mascot_type == "ship":
        draw.polygon([(cx - 10 * s, cy), (cx + 10 * s, cy), (cx + 6 * s, cy + 6 * s), (cx - 6 * s, cy + 6 * s)], fill=color)
        draw.line([(cx, cy), (cx, cy - 9 * s)], fill=color, width=max(1, int(2 * s)))
        draw.polygon([(cx, cy - 8 * s), (cx + 7 * s, cy - 4 * s), (cx, cy)], fill=color)
    elif mascot_type == "star":
        pts = []
        for i in range(10):
            r = (12 * s) if i % 2 == 0 else (5 * s)
            angle = i * math.pi / 5 - math.pi / 2
            pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
        draw.polygon(pts, fill=color)
    elif mascot_type == "dragon":
        draw.polygon([(cx - 7 * s, cy + 8 * s), (cx + 7 * s, cy + 8 * s), (cx + 9 * s, cy - 2 * s), (cx, cy - 10 * s), (cx - 9 * s, cy - 2 * s)], fill=color)
    elif mascot_type == "tree":
        draw.rectangle([cx - 2 * s, cy + 3 * s, cx + 2 * s, cy + 11 * s], fill=color)
        draw.polygon([(cx, cy - 11 * s), (cx + 9 * s, cy - 1 * s), (cx - 9 * s, cy - 1 * s)], fill=color)
        draw.polygon([(cx, cy - 4 * s), (cx + 12 * s, cy + 4 * s), (cx - 12 * s, cy + 4 * s)], fill=color)
    else:
        shield = [
            (cx - 9 * s, cy - 10 * s), (cx + 9 * s, cy - 10 * s),
            (cx + 9 * s, cy), (cx, cy + 11 * s), (cx - 9 * s, cy)
        ]
        draw.polygon(shield, fill=color)
        draw.polygon([(cx - 6 * s, cy - 7 * s), (cx + 6 * s, cy - 7 * s), (cx + 6 * s, cy), (cx, cy + 8 * s), (cx - 6 * s, cy)], fill="#FFFFFF")
        draw.polygon([(cx - 3 * s, cy - 4 * s), (cx + 3 * s, cy - 4 * s), (cx + 3 * s, cy), (cx, cy + 5 * s), (cx - 3 * s, cy)], fill=color)


def draw_jersey_kit(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    primary_color: str,
    secondary_color: str,
    number: Optional[int] = None,
    scale: float = 1.0,
    is_gk: bool = False,
    border_col: Optional[str] = None,
) -> None:
    """Draw an authentic 2D vector football jersey with sleeves, collar, drop shadow, and squad number."""
    s = scale
    body_half_w = 23 * s
    sleeve_w = 34 * s
    sleeve_bottom_y = cy - 4 * s
    top_y = cy - 27 * s
    bottom_y = cy + 25 * s

    shirt_pts = [
        (cx - 12 * s, top_y + 3 * s),
        (cx - 23 * s, top_y + 5 * s),
        (cx - sleeve_w, top_y + 17 * s),
        (cx - sleeve_w + 3 * s, sleeve_bottom_y),
        (cx - body_half_w, sleeve_bottom_y - 5 * s),
        (cx - body_half_w, bottom_y),
        (cx + body_half_w, bottom_y),
        (cx + body_half_w, sleeve_bottom_y - 5 * s),
        (cx + sleeve_w - 3 * s, sleeve_bottom_y),
        (cx + sleeve_w, top_y + 17 * s),
        (cx + 23 * s, top_y + 5 * s),
        (cx + 12 * s, top_y + 3 * s),
    ]

    # Drop shadow
    shadow_pts = [(x + 1.5 * s, y + 2.5 * s) for (x, y) in shirt_pts]
    draw.polygon(shadow_pts, fill="#CBD5E1")

    # Main shirt body
    outline_col = border_col or ("#334155" if primary_color.lower() in ["#ffffff", "#fff"] else "#1E293B")
    draw.polygon(shirt_pts, fill=primary_color, outline=outline_col, width=1)

    # Sleeve cuff trims
    draw.line([(cx - sleeve_w, top_y + 17 * s), (cx - sleeve_w + 3 * s, sleeve_bottom_y)], fill=secondary_color, width=max(1, int(2.5 * s)))
    draw.line([(cx + sleeve_w, top_y + 17 * s), (cx + sleeve_w - 3 * s, sleeve_bottom_y)], fill=secondary_color, width=max(1, int(2.5 * s)))

    # Collar (crew or V-neck)
    collar_pts = [(cx - 12 * s, top_y + 3 * s), (cx, top_y + 10 * s), (cx + 12 * s, top_y + 3 * s)]
    draw.line(collar_pts, fill=secondary_color, width=max(1, int(2.5 * s)))

    # Squad number on the back
    if number is not None:
        font_num = get_font(int(21 * s), bold=True)
        draw.text((cx, cy + 2 * s), str(number), fill=secondary_color, font=font_num, anchor="mm")


def draw_perspective_pitch(
    draw: ImageDraw.ImageDraw,
    x_center: float,
    top_y: float,
    bottom_y: float,
    top_w: float,
    bottom_w: float,
    line_color: str = "#FFFFFF",
) -> None:
    """Render lush green grass perspective pitch with alternating mowing stripes and authentic markings."""
    tl_x = x_center - top_w / 2
    tr_x = x_center + top_w / 2
    bl_x = x_center - bottom_w / 2
    br_x = x_center + bottom_w / 2

    def get_x(norm_x: float, y: float) -> float:
        t = (y - top_y) / (bottom_y - top_y)
        w = top_w + t * (bottom_w - top_w)
        return x_center + (norm_x - 0.5) * w

    # 1. Alternating horizontal lawn mowing stripes (vibrant rich grass)
    num_stripes = 10
    stripe_h = (bottom_y - top_y) / num_stripes
    col_grass_a = "#166534"  # rich dark emerald
    col_grass_b = "#15803D"  # vibrant emerald
    for i in range(num_stripes):
        sy0 = top_y + i * stripe_h
        sy1 = top_y + (i + 1) * stripe_h
        s_col = col_grass_a if i % 2 == 0 else col_grass_b
        stripe_poly = [
            (get_x(0, sy0), sy0),
            (get_x(1, sy0), sy0),
            (get_x(1, sy1), sy1),
            (get_x(0, sy1), sy1),
        ]
        draw.polygon(stripe_poly, fill=s_col)

    # Outer pitch boundary border
    draw.polygon([(tl_x, top_y), (tr_x, top_y), (br_x, bottom_y), (bl_x, bottom_y)], outline=line_color, width=3)

    # 2. Halfway line
    mid_y = (top_y + bottom_y) / 2
    draw.line([(get_x(0, mid_y), mid_y), (get_x(1, mid_y), mid_y)], fill=line_color, width=2)

    # Center circle (perspective ellipse) & center spot
    c_w = (top_w + (bottom_w - top_w) * 0.5) * 0.30
    c_h = (bottom_y - top_y) * 0.16
    draw.ellipse([x_center - c_w / 2, mid_y - c_h / 2, x_center + c_w / 2, mid_y + c_h / 2], outline=line_color, width=2)
    draw.ellipse([x_center - 4, mid_y - 4, x_center + 4, mid_y + 4], fill=line_color)

    # 3. Opponent penalty area (top)
    box_top_y = top_y
    box_bot_y = top_y + (bottom_y - top_y) * 0.18
    box_w_top = 0.54
    draw.line([(get_x(0.5 - box_w_top / 2, box_bot_y), box_bot_y), (get_x(0.5 + box_w_top / 2, box_bot_y), box_bot_y)], fill=line_color, width=2)
    draw.line([(get_x(0.5 - box_w_top / 2, box_top_y), box_top_y), (get_x(0.5 - box_w_top / 2, box_bot_y), box_bot_y)], fill=line_color, width=2)
    draw.line([(get_x(0.5 + box_w_top / 2, box_top_y), box_top_y), (get_x(0.5 + box_w_top / 2, box_bot_y), box_bot_y)], fill=line_color, width=2)

    # Opponent 6-yard box
    six_top_box_y = top_y + (bottom_y - top_y) * 0.07
    draw.line([(get_x(0.36, six_top_box_y), six_top_box_y), (get_x(0.64, six_top_box_y), six_top_box_y)], fill=line_color, width=1)
    draw.line([(get_x(0.36, box_top_y), box_top_y), (get_x(0.36, six_top_box_y), six_top_box_y)], fill=line_color, width=1)
    draw.line([(get_x(0.64, box_top_y), box_top_y), (get_x(0.64, six_top_box_y), six_top_box_y)], fill=line_color, width=1)

    # Opponent penalty spot & arc
    top_pen_spot_y = top_y + (bottom_y - top_y) * 0.12
    draw.ellipse([x_center - 3, top_pen_spot_y - 3, x_center + 3, top_pen_spot_y + 3], fill=line_color)
    arc_w_top = c_w * 0.55
    arc_h_top = c_h * 0.65
    draw.arc([x_center - arc_w_top / 2, box_bot_y - arc_h_top / 2, x_center + arc_w_top / 2, box_bot_y + arc_h_top / 2], start=0, end=180, fill=line_color, width=2)

    # 4. Home penalty area (bottom)
    h_box_bot_y = bottom_y
    h_box_top_y = bottom_y - (bottom_y - top_y) * 0.20
    h_box_w = 0.58
    draw.line([(get_x(0.5 - h_box_w / 2, h_box_top_y), h_box_top_y), (get_x(0.5 + h_box_w / 2, h_box_top_y), h_box_top_y)], fill=line_color, width=2)
    draw.line([(get_x(0.5 - h_box_w / 2, h_box_top_y), h_box_top_y), (get_x(0.5 - h_box_w / 2, h_box_bot_y), h_box_bot_y)], fill=line_color, width=2)
    draw.line([(get_x(0.5 + h_box_w / 2, h_box_top_y), h_box_top_y), (get_x(0.5 + h_box_w / 2, h_box_bot_y), h_box_bot_y)], fill=line_color, width=2)

    # Home 6-yard box
    six_top_y = bottom_y - (bottom_y - top_y) * 0.08
    six_w = 0.28
    draw.line([(get_x(0.5 - six_w / 2, six_top_y), six_top_y), (get_x(0.5 + six_w / 2, six_top_y), six_top_y)], fill=line_color, width=1)
    draw.line([(get_x(0.5 - six_w / 2, six_top_y), six_top_y), (get_x(0.5 - six_w / 2, h_box_bot_y), h_box_bot_y)], fill=line_color, width=1)
    draw.line([(get_x(0.5 + six_w / 2, six_top_y), six_top_y), (get_x(0.5 + six_w / 2, h_box_bot_y), h_box_bot_y)], fill=line_color, width=1)

    # Home penalty spot & arc (the 'D')
    bot_pen_spot_y = bottom_y - (bottom_y - top_y) * 0.13
    draw.ellipse([x_center - 3, bot_pen_spot_y - 3, x_center + 3, bot_pen_spot_y + 3], fill=line_color)
    arc_w_bot = c_w * 0.65
    arc_h_bot = c_h * 0.75
    draw.arc([x_center - arc_w_bot / 2, h_box_top_y - arc_h_bot / 2, x_center + arc_w_bot / 2, h_box_top_y + arc_h_bot / 2], start=180, end=360, fill=line_color, width=2)

    # 4 corner arcs
    c_r = 18
    draw.arc([tl_x - c_r, top_y - c_r, tl_x + c_r, top_y + c_r], start=0, end=90, fill=line_color, width=2)
    draw.arc([tr_x - c_r, top_y - c_r, tr_x + c_r, top_y + c_r], start=90, end=180, fill=line_color, width=2)
    draw.arc([br_x - c_r, bottom_y - c_r, br_x + c_r, bottom_y + c_r], start=180, end=270, fill=line_color, width=2)
    draw.arc([bl_x - c_r, bottom_y - c_r, bl_x + c_r, bottom_y + c_r], start=270, end=360, fill=line_color, width=2)


def compute_formation_coords(formation_name: str) -> List[Tuple[str, float, float]]:
    """Return the exact 11 tactical coordinates for the given formation."""
    if formation_name in EXACT_FORMATION_COORDS:
        return EXACT_FORMATION_COORDS[formation_name]

    clean = str(formation_name).strip().lower().replace("-", "").replace(" ", "")
    for k, v in EXACT_FORMATION_COORDS.items():
        k_clean = k.lower().replace("-", "").replace(" ", "")
        if k.lower() == str(formation_name).lower() or k_clean == clean:
            return v

    if clean in ("4213", "4213attack", "4231attack"):
        return EXACT_FORMATION_COORDS["4-2-1-3"]

    return EXACT_FORMATION_COORDS[DEFAULT_FORMATION]


def assign_players_to_formation_slots(
    formation_slots: List[Tuple[str, float, float]],
    players: List[Dict[str, Any]],
) -> List[Optional[Dict[str, Any]]]:
    """
    Intelligently assign available squad players to tactical formation slots.
    Uses 5-stage priority matching:
    1. Exact position
    2. Alternate registered positions
    3. Close tactical role (LWB <-> LB, CDM <-> CM, CAM <-> CM, LM <-> LW, CF <-> ST)
    4. Category match (Goalkeeper in GK, Defender in Def, Midfielder in Mid, Attacker in Att)
    5. Fallback for unassigned players
    """
    assignments: List[Optional[Dict[str, Any]]] = [None] * len(formation_slots)
    used_ids = set()
    available = list(players)

    # Pass 1: Exact position match
    for idx, (slot_pos, _, _) in enumerate(formation_slots):
        for p in available:
            pid = p.get("id") or id(p)
            if pid in used_ids:
                continue
            if (p.get("position") or "").upper() == slot_pos.upper():
                assignments[idx] = p
                used_ids.add(pid)
                break

    # Pass 2: Alternate registered position match
    for idx, (slot_pos, _, _) in enumerate(formation_slots):
        if assignments[idx] is not None:
            continue
        for p in available:
            pid = p.get("id") or id(p)
            if pid in used_ids:
                continue
            alt_raw = p.get("alt_positions") or ""
            alts = [a.strip().upper() for a in alt_raw.replace("/", ",").split(",") if a.strip()]
            if slot_pos.upper() in alts:
                assignments[idx] = p
                used_ids.add(pid)
                break

    # Pass 3: Close tactical role match
    role_substitutes = {
        "GK": [],
        "CB": ["LB", "RB", "SW", "CDM"],
        "LB": ["LWB", "CB", "LM"],
        "RB": ["RWB", "CB", "RM"],
        "LWB": ["LB", "LM"],
        "RWB": ["RB", "RM"],
        "CDM": ["CM", "CB"],
        "CM": ["CAM", "CDM", "LM", "RM"],
        "CAM": ["CM", "CF", "SS", "LW", "RW"],
        "LM": ["LW", "CM", "LWB", "LB"],
        "RM": ["RW", "CM", "RWB", "RB"],
        "LW": ["LM", "RW", "ST", "CF"],
        "RW": ["RM", "LW", "ST", "CF"],
        "CF": ["ST", "CAM", "SS"],
        "ST": ["CF", "LW", "RW", "CAM"],
    }
    for idx, (slot_pos, _, _) in enumerate(formation_slots):
        if assignments[idx] is not None:
            continue
        subs = role_substitutes.get(slot_pos.upper(), [])
        for p in available:
            pid = p.get("id") or id(p)
            if pid in used_ids:
                continue
            pos = (p.get("position") or "").upper()
            if pos in subs:
                assignments[idx] = p
                used_ids.add(pid)
                break

    # Pass 4: Broad positional category match
    for idx, (slot_pos, _, _) in enumerate(formation_slots):
        if assignments[idx] is not None:
            continue
        slot_cat = POSITION_CATEGORIES.get(slot_pos.upper())
        for p in available:
            pid = p.get("id") or id(p)
            if pid in used_ids:
                continue
            pos = (p.get("position") or "").upper()
            if POSITION_CATEGORIES.get(pos) == slot_cat:
                assignments[idx] = p
                used_ids.add(pid)
                break

    # Pass 5: Fallback for any remaining unassigned players
    for idx in range(len(formation_slots)):
        if assignments[idx] is None:
            for p in available:
                pid = p.get("id") or id(p)
                if pid not in used_ids:
                    assignments[idx] = p
                    used_ids.add(pid)
                    break

    return assignments


# ==============================================================================
# MAIN EXPORTED FUNCTION: GENERATE ADAPTIVE LINEUP CARD
# ==============================================================================

def generate_lineup_image(
    team_name: str,
    manager_name: str,
    formation_name: str,
    starting_players: Optional[List[Dict[str, Any]]] = None,
    bench_players: Optional[List[Dict[str, Any]]] = None,
    reserves: Optional[List[Dict[str, Any]]] = None,
    role_color: Optional[str] = None,
    custom_branding: Optional[Dict[str, Any]] = None,
    manager_avatar_bytes: Optional[bytes] = None,
) -> io.BytesIO:
    """
    Generate an editorial, broadcast-grade matchday Starting 11 & Bench PNG.
    Adapts colors, kit patterns, GK kit, slogans, and chant to any world or custom club.
    Returns in-memory PNG BytesIO buffer.
    """
    from utils.lineup_renderer import render_lineup_card

    theme = get_club_theme(team_name, role_color=role_color, custom_branding=custom_branding)
    formation_slots = compute_formation_coords(formation_name)
    slot_assignments = assign_players_to_formation_slots(formation_slots, starting_players or [])

    return render_lineup_card(
        team_name=team_name,
        manager_name=manager_name,
        formation_name=formation_name,
        formation_slots=formation_slots,
        slot_assignments=slot_assignments,
        bench_players=list(bench_players or []),
        reserves=list(reserves or []),
        theme=theme,
        manager_avatar_bytes=manager_avatar_bytes,
    )
