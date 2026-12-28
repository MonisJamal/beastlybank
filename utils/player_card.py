"""
Editorial Player Info Card Generator.
Renders a broadcast-grade 920x540 PNG (at 2x supersample) matching the lineup
card visual system — sculpted club kit, giant number watermark, metallic OVR/POT,
positions, wage, status, and club branding.
"""
from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from config import POSITION_CATEGORIES
from utils.lineup_assets import (
    RGB,
    build_atmosphere_bg,
    build_jersey_sprite,
    contrast_ratio,
    derive_monogram,
    detect_kit_pattern,
    draw_text_ink_centered,
    draw_text_ink_left,
    draw_text_ink_right,
    fit_text_width,
    hex_to_rgb,
    load_display_font,
    load_ui_font,
    luminance,
    measure_text,
    mix_rgb,
    paste_turf_shadow,
    pick_kit_number_color,
    pick_readable_accent,
    rating_tier_color,
    rgba,
)
from utils.lineup_image import get_club_theme

W = 920
H = 540
S = 2


def _format_wage_short(wage: Any) -> str:
    """Compact currency formatting (e.g. 250000 -> '$250K', 1500000 -> '$1.5M')."""
    try:
        val = int(wage or 0)
    except (TypeError, ValueError):
        return "—"
    if val <= 0:
        return "—"
    if val >= 1_000_000:
        s = f"{val / 1_000_000:.2f}".rstrip("0").rstrip(".")
        return f"${s}M"
    if val >= 1_000:
        s = f"{val / 1_000:.1f}".rstrip("0").rstrip(".")
        return f"${s}K"
    return f"${val}"


def _status_meta(status: Optional[str], has_club: bool) -> Tuple[str, RGB]:
    if not has_club:
        return ("FREE AGENT", (148, 163, 184))
    st = str(status or "starting").strip().lower()
    if st == "starting":
        return ("STARTING XI", (110, 231, 183))
    if st == "bench":
        return ("SUBSTITUTE", (230, 193, 98))
    if st == "reserve":
        return ("RESERVE", (148, 163, 184))
    return (st.upper()[:12], (148, 163, 184))


def generate_player_card(
    player: Dict[str, Any],
    club: Optional[Dict[str, Any]] = None,
    role_color: Optional[str] = None,
) -> io.BytesIO:
    """Render an editorial player profile card PNG into an in-memory BytesIO buffer."""
    club_name = (club or {}).get("name") or "Free Agent"
    club_tag = (club or {}).get("tag")
    branding = None
    if club:
        branding = {
            "kit_primary": club.get("kit_primary"),
            "kit_secondary": club.get("kit_secondary"),
            "slogan_1": club.get("slogan_1"),
            "slogan_2": club.get("slogan_2"),
            "chant": club.get("chant"),
        }

    theme = get_club_theme(club_name, role_color=role_color, custom_branding=branding)
    if not club:
        theme = dict(theme, primary="#334155", secondary="#F8FAFC", accent="#94A3B8", gk_primary="#1E293B", gk_secondary="#F8FAFC")

    primary = hex_to_rgb(theme.get("primary"), (15, 118, 110))
    secondary = hex_to_rgb(theme.get("secondary"), (255, 255, 255))
    accent = pick_readable_accent(primary, secondary)
    pattern = detect_kit_pattern(club_name) if club else "solid"

    pos = str(player.get("position") or "ST").upper()
    cat = POSITION_CATEGORIES.get(pos, "Player").upper()
    is_gk = pos == "GK"
    kit_pri = hex_to_rgb(theme.get("gk_primary"), (24, 24, 27)) if is_gk else primary
    kit_sec = hex_to_rgb(theme.get("gk_secondary"), (255, 255, 255)) if is_gk else secondary
    kit_pat = "solid" if is_gk else pattern

    # Barcelona default stripes use Blaugrana blue + gold trim/numbers
    stripe_override: Optional[RGB] = None
    if kit_pat == "stripes" and kit_pri == (165, 0, 68) and kit_sec == (237, 187, 0):
        stripe_override = hex_to_rgb(theme.get("dark"), (0, 77, 152))

    canvas = build_atmosphere_bg(W * S, H * S, primary, accent)

    # Top dual-stripe club bar
    top_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(top_layer)
    bar_h = 8 * S
    tdraw.rectangle([0, 0, W * S, bar_h], fill=rgba(primary, 255))
    sec_bar = secondary if contrast_ratio(primary, secondary) >= 1.4 else mix_rgb(primary, (255, 255, 255), 0.35)
    tdraw.rectangle([int(W * 0.74) * S, 0, W * S, bar_h], fill=rgba(sec_bar, 255))

    # Left showcase panel
    split_x = 328 * S
    tdraw.rectangle([0, bar_h, split_x, H * S], fill=(0, 0, 0, 64))
    tdraw.line([(split_x, bar_h), (split_x, H * S)], fill=(255, 255, 255, 24), width=max(1, S))

    # Giant subtle watermark squad number in left panel
    num_val = player.get("number")
    num_str = str(num_val) if num_val is not None else "—"
    wm_num = num_str if num_val is not None else pos[:2]
    draw_text_ink_centered(
        tdraw,
        split_x / 2,
        240 * S,
        wm_num,
        load_display_font(290 * S),
        rgba((255, 255, 255), 14),
    )
    canvas.alpha_composite(top_layer)

    # Sculpted jersey sprite inside left showcase panel
    jersey_px = 236 * S
    jcx = split_x / 2
    jcy = 248 * S
    paste_turf_shadow(canvas, jcx, jcy + 126 * S, 78 * S, 12 * S)
    sprite = build_jersey_sprite(kit_pri, kit_sec, kit_pat, size=320, stripe_rgb=stripe_override).resize(
        (jersey_px, jersey_px), Image.Resampling.LANCZOS
    )
    canvas.alpha_composite(sprite, (int(jcx - jersey_px / 2), int(jcy - jersey_px / 2)))

    # Overlay layer for squad number, status pill, and right-side typography
    ui = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ui)

    if num_val is not None:
        n_col, n_stroke = (
            (kit_sec, (15, 20, 28)) if stripe_override else pick_kit_number_color(kit_pri, kit_sec, kit_pat)
        )
        n_font = load_display_font((92 if len(num_str) == 1 else 78) * S)
        draw_text_ink_centered(
            draw,
            jcx,
            jcy + jersey_px * 0.068,
            num_str,
            n_font,
            rgba(n_col, 255),
            stroke_width=(int(3.2 * S) if n_stroke else 0),
            stroke_fill=(rgba(n_stroke, 225) if n_stroke else None),
        )

    # Left panel micro-label & status pill
    draw_text_ink_centered(
        draw,
        jcx,
        52 * S,
        f"NO. {num_str}" if num_val is not None else "UNASSIGNED",
        load_ui_font(12 * S, bold=True),
        rgba((148, 163, 184), 215),
        tracking=2.4 * S,
    )
    st_label, st_col = _status_meta(player.get("status"), club is not None)
    pill_w = 186 * S
    pill_h = 34 * S
    pill_y = 456 * S
    draw.rounded_rectangle(
        [jcx - pill_w / 2, pill_y - pill_h / 2, jcx + pill_w / 2, pill_y + pill_h / 2],
        radius=6 * S,
        fill=(255, 255, 255, 10),
        outline=rgba(st_col, 140),
        width=max(1, int(1.4 * S)),
    )
    dot_x = jcx - measure_text(st_label, load_ui_font(11 * S, bold=True), tracking=2.0 * S) / 2 - 12 * S
    draw.ellipse([dot_x - 3.5 * S, pill_y - 3.5 * S, dot_x + 3.5 * S, pill_y + 3.5 * S], fill=rgba(st_col, 255))
    draw_text_ink_centered(
        draw,
        jcx + 6 * S,
        pill_y,
        st_label,
        load_ui_font(11 * S, bold=True),
        rgba(st_col, 245),
        tracking=2.0 * S,
    )

    # Right editorial info panel
    rx = split_x + 42 * S
    right_edge = (W - 40) * S
    avail_w = right_edge - rx

    # Club badge + club name + PLAYER PROFILE
    monogram = (club_tag or derive_monogram(club_name)).upper()[:4] if club else "FA"
    bsize = 40 * S
    by0 = 36 * S
    badge_fill = primary if luminance(primary) >= 0.04 else secondary
    badge_ink = (15, 20, 28) if luminance(badge_fill) > 0.42 else (248, 250, 252)
    draw.rounded_rectangle([rx, by0, rx + bsize, by0 + bsize], radius=6 * S, fill=rgba(badge_fill, 255))
    draw_text_ink_centered(
        draw,
        rx + bsize / 2,
        by0 + bsize / 2,
        monogram,
        load_display_font((20 if len(monogram) <= 3 else 16) * S),
        rgba(badge_ink, 255),
        tracking=0.8 * S,
    )
    draw_text_ink_left(
        draw,
        rx + bsize + 14 * S,
        by0 + 13 * S,
        fit_text_width(club_name.upper(), load_display_font(20 * S), 320 * S, tracking=1.0 * S),
        load_display_font(20 * S),
        rgba((226, 232, 240), 240),
        tracking=1.0 * S,
    )
    draw_text_ink_left(
        draw,
        rx + bsize + 14 * S,
        by0 + 31 * S,
        "PLAYER PROFILE",
        load_ui_font(10 * S, bold=True),
        rgba(accent, 230),
        tracking=2.0 * S,
    )

    # Player name (huge condensed uppercase, auto-scaled cleanly)
    raw_name = " ".join(str(player.get("player_name") or "PLAYER").strip().split()).upper()
    name_px = 64
    while name_px > 34:
        nf = load_display_font(name_px * S)
        if measure_text(raw_name, nf, tracking=1.2 * S) <= avail_w:
            break
        name_px -= 4
    nf = load_display_font(name_px * S)
    draw_text_ink_left(
        draw,
        rx,
        142 * S,
        fit_text_width(raw_name, nf, avail_w, tracking=1.2 * S),
        nf,
        rgba((248, 250, 252), 255),
        tracking=1.2 * S,
    )

    # Primary position + alt position pills
    py_pill = 204 * S
    cx_cur = rx
    pfont = load_ui_font(12 * S, bold=True)
    prim_txt = f"{pos}  {cat}"
    pw = measure_text(prim_txt, pfont, tracking=1.4 * S) + 26 * S
    draw.rounded_rectangle([cx_cur, py_pill - 16 * S, cx_cur + pw, py_pill + 16 * S], radius=5 * S, fill=rgba(accent, 42), outline=rgba(accent, 185), width=max(1, int(1.4 * S)))
    draw_text_ink_centered(draw, cx_cur + pw / 2, py_pill, prim_txt, pfont, rgba((248, 250, 252), 250), tracking=1.4 * S)
    cx_cur += pw + 10 * S

    alt_raw = str(player.get("alt_positions") or "").strip()
    alts: List[str] = [a.strip().upper() for a in alt_raw.replace("/", ",").split(",") if a.strip() and a.strip().upper() != pos]
    alt_font = load_ui_font(11 * S, bold=True)
    for ap in alts[:4]:
        aw = measure_text(ap, alt_font, tracking=1.2 * S) + 20 * S
        if cx_cur + aw > right_edge:
            break
        draw.rounded_rectangle([cx_cur, py_pill - 14 * S, cx_cur + aw, py_pill + 14 * S], radius=5 * S, fill=(255, 255, 255, 10), outline=(255, 255, 255, 34), width=max(1, S))
        draw_text_ink_centered(draw, cx_cur + aw / 2, py_pill, ap, alt_font, rgba((203, 213, 225), 235), tracking=1.2 * S)
        cx_cur += aw + 8 * S

    # Hairline-ruled 3-stat showcase: OVR | POT | WAGE
    s_top = 258 * S
    s_bot = 382 * S
    draw.line([(rx, s_top), (right_edge, s_top)], fill=(255, 255, 255, 30), width=max(1, S))
    draw.line([(rx, s_bot), (right_edge, s_bot)], fill=(255, 255, 255, 30), width=max(1, S))

    col_w = avail_w / 3.0
    lbl_f = load_ui_font(11 * S, bold=True)
    big_f = load_display_font(62 * S)

    rating = player.get("rating")
    potential = player.get("potential")
    try:
        r_int = int(rating) if rating is not None else None
    except (TypeError, ValueError):
        r_int = None
    try:
        p_int = int(potential) if potential is not None else None
    except (TypeError, ValueError):
        p_int = None

    # Col 1: OVR
    c0x = rx
    draw_text_ink_left(draw, c0x, s_top + 22 * S, "OVERALL", lbl_f, rgba((148, 163, 184), 215), tracking=2.0 * S)
    draw_text_ink_left(draw, c0x, s_top + 74 * S, str(r_int) if r_int is not None else "—", big_f, rgba(rating_tier_color(r_int), 255))
    draw.line([(c0x, s_bot - 2 * S), (c0x + 76 * S, s_bot - 2 * S)], fill=rgba(rating_tier_color(r_int), 240), width=3 * S)

    # Dividers
    draw.line([(rx + col_w - 10 * S, s_top + 20 * S), (rx + col_w - 10 * S, s_bot - 20 * S)], fill=(255, 255, 255, 22), width=max(1, S))
    draw.line([(rx + col_w * 2 - 10 * S, s_top + 20 * S), (rx + col_w * 2 - 10 * S, s_bot - 20 * S)], fill=(255, 255, 255, 22), width=max(1, S))

    # Col 2: POT (+delta if higher)
    c1x = rx + col_w + 8 * S
    draw_text_ink_left(draw, c1x, s_top + 22 * S, "POTENTIAL", lbl_f, rgba((148, 163, 184), 215), tracking=2.0 * S)
    pot_end = draw_text_ink_left(draw, c1x, s_top + 74 * S, str(p_int) if p_int is not None else "—", big_f, rgba((241, 245, 249), 255))
    if r_int is not None and p_int is not None and p_int > r_int:
        draw_text_ink_left(
            draw,
            pot_end + 10 * S,
            s_top + 60 * S,
            f"+{p_int - r_int}",
            load_display_font(26 * S),
            rgba((110, 231, 183), 245),
        )

    # Col 3: WAGE / MD
    c2x = rx + col_w * 2 + 8 * S
    draw_text_ink_left(draw, c2x, s_top + 22 * S, "WAGE / MD", lbl_f, rgba((148, 163, 184), 215), tracking=2.0 * S)
    wage_txt = _format_wage_short(player.get("wage"))
    draw_text_ink_left(draw, c2x, s_top + 74 * S, wage_txt, load_display_font(50 * S), rgba((226, 232, 240), 255))

    # Bottom metadata strip
    meta_y = 434 * S
    role_raw = str(player.get("role") or "").strip()
    joined = str(player.get("transferred_at") or player.get("joined_at") or "")[:10]
    info_parts: List[str] = []
    if role_raw and role_raw.lower() not in ("player", "none"):
        info_parts.append(("ROLE", role_raw.upper()))
    if joined:
        info_parts.append(("REGISTERED", joined))
    if player.get("display_name"):
        info_parts.append(("MEMBER", str(player["display_name"]).upper()))

    mx = rx
    for idx, (k, v) in enumerate(info_parts[:3]):
        draw_text_ink_left(draw, mx, meta_y - 11 * S, k, load_ui_font(9 * S, bold=True), rgba((148, 163, 184), 195), tracking=1.8 * S)
        draw_text_ink_left(draw, mx, meta_y + 12 * S, fit_text_width(v, load_display_font(21 * S), 160 * S, tracking=0.8 * S), load_display_font(21 * S), rgba((226, 232, 240), 240), tracking=0.8 * S)
        mx += 172 * S

    # Bottom subtle footer strip
    foot_y = 492 * S
    draw.rectangle([split_x + 1, foot_y, W * S, H * S], fill=(0, 0, 0, 76))
    draw.line([(split_x + 1, foot_y), (W * S, foot_y)], fill=(255, 255, 255, 20), width=max(1, S))
    fy = (foot_y + H * S) / 2
    motto = str(theme.get("slogan_2") or theme.get("slogan_1") or "").strip().upper()
    if motto:
        draw_text_ink_left(draw, rx, fy, fit_text_width(motto, load_ui_font(10 * S, bold=True), 360 * S, tracking=1.8 * S), load_ui_font(10 * S, bold=True), rgba((148, 163, 184), 215), tracking=1.8 * S)
    draw_text_ink_right(draw, right_edge, fy, "BEASTLYFC", load_display_font(17 * S), rgba(accent, 215), tracking=1.8 * S)

    canvas.alpha_composite(ui)
    final = canvas.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    buf = io.BytesIO()
    final.save(buf, format="PNG", compress_level=4)
    buf.seek(0)
    return buf
