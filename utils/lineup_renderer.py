"""
Editorial Matchday Lineup Card Renderer.
Composes a clean, broadcast-grade 1200x1720 PNG (rendered at 2x supersample)
inspired by real club/league matchday team sheets — zero clip-art, zero clutter.
"""
from __future__ import annotations

import io
from collections import Counter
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
    draw_stadium_pitch,
    draw_text_ink_centered,
    draw_text_ink_left,
    draw_text_ink_right,
    fit_text_width,
    format_pitch_name,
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

# Logical canvas dimensions; rendered internally at S = 2x for crisp anti-aliasing
W = 1200
H = 1720
S = 2
MARGIN = 56


def _compute_team_stats(
    slots: List[Tuple[str, float, float]],
    assigned: List[Optional[Dict[str, Any]]],
) -> Tuple[Optional[int], Dict[str, Optional[int]]]:
    """Compute overall XI average rating and ATT/MID/DEF department averages."""
    all_rats: List[int] = []
    buckets: Dict[str, List[int]] = {"ATT": [], "MID": [], "DEF": []}
    for (slot_pos, _, _), player in zip(slots, assigned):
        if not player:
            continue
        raw = player.get("rating")
        if raw is None:
            continue
        try:
            r = int(raw)
        except (TypeError, ValueError):
            continue
        if r <= 0:
            continue
        all_rats.append(r)
        cat = str(POSITION_CATEGORIES.get(slot_pos.upper(), "Midfield")).lower()
        if "att" in cat or "fwd" in cat or "forw" in cat:
            buckets["ATT"].append(r)
        elif "mid" in cat:
            buckets["MID"].append(r)
        else:
            buckets["DEF"].append(r)

    avg = round(sum(all_rats) / len(all_rats)) if all_rats else None
    dept = {k: (round(sum(v) / len(v)) if v else None) for k, v in buckets.items()}
    return (avg, dept)


def _draw_header(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    team_name: str,
    formation_name: str,
    team_ovr: Optional[int],
    dept: Dict[str, Optional[int]],
    xi_count: int,
    sub_count: int,
    primary: RGB,
    secondary: RGB,
    accent: RGB,
) -> None:
    """Render editorial top bar, subtle club watermark, title lockup, and stat rail."""
    tag, clean_name = _split_title(team_name)
    monogram = tag or derive_monogram(clean_name)

    # Top dual-stripe club ribbon
    bar_h = 8 * S
    draw.rectangle([0, 0, W * S, bar_h], fill=rgba(primary, 255))
    split_w = int(W * 0.24) * S
    sec_bar = secondary if contrast_ratio(primary, secondary) >= 1.4 else mix_rgb(primary, (255, 255, 255), 0.35)
    draw.rectangle([W * S - split_w, 0, W * S, bar_h], fill=rgba(sec_bar, 255))

    # Giant ultra-subtle watermark monogram bleeding on the right side of the header
    wm_font = load_display_font(230 * S)
    wm_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    wm_draw = ImageDraw.Draw(wm_layer)
    draw_text_ink_right(wm_draw, (W - 28) * S, 118 * S, monogram, wm_font, rgba((255, 255, 255), 11), tracking=4 * S)
    canvas.alpha_composite(wm_layer)

    # Top micro-rail metadata (use vector dot separator to avoid missing-glyph box)
    rail_y = 36 * S
    micro_font = load_ui_font(16 * S, bold=True)
    # Crisp accent indicator square
    draw.rectangle([MARGIN * S, rail_y - 5 * S, (MARGIN + 10) * S, rail_y + 5 * S], fill=rgba(accent, 255))
    end_left = draw_text_ink_left(draw, (MARGIN + 22) * S, rail_y, "MATCHDAY LINEUP", micro_font, rgba((203, 213, 225), 230), tracking=2.0 * S)
    dot_x = end_left + 16 * S
    draw.ellipse([dot_x - 2.5 * S, rail_y - 2.5 * S, dot_x + 2.5 * S, rail_y + 2.5 * S], fill=rgba(accent, 230))
    draw_text_ink_left(draw, dot_x + 16 * S, rail_y, "STARTING XI", micro_font, rgba((203, 213, 225), 230), tracking=2.0 * S)
    draw_text_ink_right(draw, (W - MARGIN) * S, rail_y, "BEASTLY LEAGUE", micro_font, rgba((168, 180, 198), 215), tracking=2.0 * S)

    # Club badge stamp (clean typographic box — no clip-art!) + massive condensed title
    title_y = 104 * S
    badge_size = 68 * S
    bx0 = MARGIN * S
    by0 = title_y - badge_size // 2
    badge_fill = primary if luminance(primary) >= 0.04 else secondary
    badge_ink = (15, 20, 28) if luminance(badge_fill) > 0.42 else (248, 250, 252)
    draw.rounded_rectangle([bx0, by0, bx0 + badge_size, by0 + badge_size], radius=8 * S, fill=rgba(badge_fill, 255))
    # Subtle inner edge line
    draw.rounded_rectangle(
        [bx0 + 3 * S, by0 + 3 * S, bx0 + badge_size - 3 * S, by0 + badge_size - 3 * S],
        radius=6 * S,
        outline=rgba(badge_ink, 62),
        width=max(1, int(1.2 * S)),
    )
    badge_font_sz = 34 if len(monogram) <= 2 else (28 if len(monogram) == 3 else 22)
    draw_text_ink_centered(draw, bx0 + badge_size / 2, title_y, monogram, load_display_font(badge_font_sz * S), rgba(badge_ink, 255), tracking=1.0 * S)

    # Main Club Title auto-scaled so it never clips
    title_x = bx0 + badge_size + 22 * S
    avail_w = (W - MARGIN) * S - title_x - 16 * S
    title_px = 88
    while title_px > 48:
        tfont = load_display_font(title_px * S)
        if measure_text(clean_name, tfont, tracking=1.5 * S) <= avail_w:
            break
        title_px -= 4
    tfont = load_display_font(title_px * S)
    draw_text_ink_left(draw, title_x, title_y + 2 * S, fit_text_width(clean_name, tfont, avail_w, tracking=1.5 * S), tfont, rgba((248, 250, 252), 255), tracking=1.5 * S)

    # Hairline-ruled editorial stat bar (FORMATION | TEAM OVR | ATT / MID / DEF | SQUAD)
    bar_top = 160 * S
    bar_bot = 240 * S
    draw.line([(MARGIN * S, bar_top), ((W - MARGIN) * S, bar_top)], fill=rgba((255, 255, 255), 34), width=max(1, S))
    draw.line([(MARGIN * S, bar_bot), ((W - MARGIN) * S, bar_bot)], fill=rgba((255, 255, 255), 34), width=max(1, S))

    lbl_font = load_ui_font(14 * S, bold=True)
    val_font = load_display_font(36 * S)

    # Column 1: Formation (emphasized with subtle accent underline)
    col_xs = [MARGIN, 412, 650, 956]
    draw_text_ink_left(draw, col_xs[0] * S, bar_top + 20 * S, "FORMATION", lbl_font, rgba((168, 180, 198), 225), tracking=1.5 * S)
    form_txt = formation_name.upper()
    form_end_x = draw_text_ink_left(draw, col_xs[0] * S, bar_top + 53 * S, form_txt, val_font, rgba((248, 250, 252), 255), tracking=0.8 * S)
    draw.line([(col_xs[0] * S, bar_bot - 2 * S), (min(form_end_x + 4 * S, 372 * S), bar_bot - 2 * S)], fill=rgba(accent, 255), width=3 * S)

    # Vertical hairline dividers between columns
    for dx in (384, 622, 928):
        draw.line([(dx * S, bar_top + 14 * S), (dx * S, bar_bot - 14 * S)], fill=rgba((255, 255, 255), 24), width=max(1, S))

    # Column 2: Team OVR
    draw_text_ink_left(draw, col_xs[1] * S, bar_top + 20 * S, "TEAM OVR", lbl_font, rgba((168, 180, 198), 225), tracking=1.5 * S)
    ovr_txt = str(team_ovr) if team_ovr is not None else "—"
    ovr_col = rating_tier_color(team_ovr) if team_ovr is not None else (148, 163, 184)
    ovr_end = draw_text_ink_left(draw, col_xs[1] * S, bar_top + 53 * S, ovr_txt, val_font, rgba(ovr_col, 255), tracking=0.8 * S)
    if team_ovr is not None:
        draw_text_ink_left(draw, ovr_end + 12 * S, bar_top + 56 * S, "AVG XI", load_ui_font(12 * S, bold=True), rgba((168, 180, 198), 185), tracking=1.2 * S)

    # Column 3: ATT / MID / DEF
    draw_text_ink_left(draw, col_xs[2] * S, bar_top + 20 * S, "ATT  /  MID  /  DEF", lbl_font, rgba((168, 180, 198), 225), tracking=1.5 * S)
    att_s = str(dept["ATT"]) if dept["ATT"] is not None else "—"
    mid_s = str(dept["MID"]) if dept["MID"] is not None else "—"
    def_s = str(dept["DEF"]) if dept["DEF"] is not None else "—"
    draw_text_ink_left(draw, col_xs[2] * S, bar_top + 53 * S, f"{att_s}  /  {mid_s}  /  {def_s}", val_font, rgba((226, 232, 240), 255), tracking=0.5 * S)

    # Column 4: Squad count
    draw_text_ink_left(draw, col_xs[3] * S, bar_top + 20 * S, "MATCHDAY SQUAD", lbl_font, rgba((168, 180, 198), 225), tracking=1.5 * S)
    draw_text_ink_left(draw, col_xs[3] * S, bar_top + 53 * S, f"{xi_count} XI  ·  {sub_count} SUBS", val_font, rgba((226, 232, 240), 255), tracking=0.6 * S)


def _split_title(team_name: str) -> Tuple[Optional[str], str]:
    raw = str(team_name).strip()
    if raw.startswith("[") and "]" in raw:
        tag_part, rest = raw[1:].split("]", 1)
        tag = tag_part.strip().upper()[:4]
        clean = rest.strip().upper()
        if clean:
            return (tag or None, clean)
    return (None, raw.upper())


def _draw_players_on_pitch(
    canvas: Image.Image,
    slots: List[Tuple[str, float, float]],
    assigned: List[Optional[Dict[str, Any]]],
    theme: Dict[str, Any],
    pattern: str,
    accent: RGB,
    pitch_top_y: float,
    pitch_bot_y: float,
    pitch_top_w: float,
    pitch_bot_w: float,
) -> None:
    """Render sculpted jerseys, soft shadows, and crisp two-tier broadcast nameplates."""
    plate_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(plate_layer)
    pri = hex_to_rgb(theme.get("primary"), (200, 30, 40))
    sec = hex_to_rgb(theme.get("secondary"), (255, 255, 255))
    gk_pri = hex_to_rgb(theme.get("gk_primary"), (24, 24, 27))
    gk_sec = hex_to_rgb(theme.get("gk_secondary"), (255, 255, 255))

    # Barcelona default stripes use Blaugrana blue (#004D98) with gold trim/numbers
    stripe_override: Optional[RGB] = None
    if pattern == "stripes" and pri == (165, 0, 68) and sec == (237, 187, 0):
        stripe_override = hex_to_rgb(theme.get("dark"), (0, 77, 152))

    # Pre-cache outfield & GK sprites at high resolution
    outfield_sprite = build_jersey_sprite(pri, sec, pattern, size=280, stripe_rgb=stripe_override)
    gk_sprite = build_jersey_sprite(gk_pri, gk_sec, "solid", size=280)
    out_num_col, out_num_stroke = (
        (sec, (15, 20, 28)) if stripe_override else pick_kit_number_color(pri, sec, pattern)
    )
    gk_num_col, gk_num_stroke = pick_kit_number_color(gk_pri, gk_sec, "solid")

    # Detect duplicate surnames so teammates never collide ambiguously
    surname_counts: Counter[str] = Counter()
    for p in assigned:
        if p and p.get("player_name"):
            parts = str(p["player_name"]).strip().upper().split()
            if parts:
                surname_counts[parts[-1]] += 1
    dup_surnames = {k for k, v in surname_counts.items() if v > 1}

    base_name_font = load_display_font(27 * S)
    num_font_lg = load_display_font(46 * S)
    num_font_sm = load_display_font(40 * S)
    meta_font = load_display_font(19 * S)
    vacant_font = load_display_font(17 * S)

    for idx, (slot_pos, norm_x, norm_y) in enumerate(slots):
        py = pitch_top_y + norm_y * (pitch_bot_y - pitch_top_y)
        t = (py - pitch_top_y) / (pitch_bot_y - pitch_top_y)
        w_at_y = pitch_top_w + t * (pitch_bot_w - pitch_top_w)
        px = (W / 2.0) + (norm_x - 0.5) * w_at_y

        # Subtle depth perspective scaling: defenders/GK slightly larger than forwards
        depth_scale = 0.90 + 0.11 * t
        jersey_px = int(86 * depth_scale * S)
        cx_s = px * S
        cy_s = (py - 28 * depth_scale) * S

        player = assigned[idx]
        is_gk = slot_pos.upper() == "GK"

        if not player:
            # Tasteful minimal ring vacant marker
            r = int(26 * depth_scale * S)
            paste_turf_shadow(canvas, cx_s, cy_s + r + 4 * S, r * 0.72, 6 * S)
            draw.ellipse([cx_s - r, cy_s - r, cx_s + r, cy_s + r], fill=rgba((10, 18, 13), 145), outline=rgba((226, 232, 240), 165), width=max(2, int(1.8 * S)))
            draw_text_ink_centered(draw, cx_s, cy_s, slot_pos.upper(), load_display_font(21 * S), rgba((240, 244, 248), 235), tracking=0.8 * S)
            plate_y = (py + 9 * depth_scale) * S
            draw.rounded_rectangle([cx_s - 46 * S, plate_y, cx_s + 46 * S, plate_y + 26 * S], radius=4 * S, fill=rgba((10, 14, 19), 200))
            draw_text_ink_centered(draw, cx_s, plate_y + 13 * S, "OPEN", vacant_font, rgba((168, 180, 198), 230), tracking=1.6 * S)
            continue

        # Soft grounded turf contact shadow directly under the jersey
        paste_turf_shadow(canvas, cx_s, cy_s + jersey_px * 0.44, jersey_px * 0.34, 7.5 * S * depth_scale)

        # Crisp scaled jersey sprite
        sprite = (gk_sprite if is_gk else outfield_sprite).resize((jersey_px, jersey_px), Image.Resampling.LANCZOS)
        canvas.alpha_composite(sprite, (int(cx_s - jersey_px / 2), int(cy_s - jersey_px / 2)))

        # Crisp squad number on jersey back
        number = player.get("number")
        num_str = str(number) if number is not None else str(idx + 1)
        n_font = num_font_sm if len(num_str) >= 2 else num_font_lg
        if abs(depth_scale - 1.0) > 0.03:
            n_font = load_display_font(int(getattr(n_font, "size", 40 * S) * depth_scale))
        n_col, n_stroke = (gk_num_col, gk_num_stroke) if is_gk else (out_num_col, out_num_stroke)
        draw_text_ink_centered(
            draw,
            cx_s,
            cy_s + jersey_px * 0.068,
            num_str,
            n_font,
            rgba(n_col, 255),
            stroke_width=(int(2.6 * S) if n_stroke else 0),
            stroke_fill=(rgba(n_stroke, 225) if n_stroke else None),
        )

        # Clean, highly legible two-tier broadcast nameplate directly below jersey
        raw_name = player.get("player_name") or f"Player {idx + 1}"
        max_name_w = 152 * S
        disp_name, name_font = format_pitch_name(raw_name, base_name_font, max_name_w, dup_surnames)
        name_w = measure_text(disp_name, name_font, tracking=0.5 * S)
        plate_w = max(name_w + 26 * S, 108 * S)
        plate_top_h = 30 * S
        plate_bot_h = 22 * S
        plate_h = plate_top_h + plate_bot_h
        plate_y0 = (py + 9 * depth_scale) * S
        plate_x0 = cx_s - plate_w / 2
        plate_x1 = cx_s + plate_w / 2
        plate_y1 = plate_y0 + plate_h

        # Plate subtle dark frosted fill + shadow
        draw.rounded_rectangle([plate_x0 + S, plate_y0 + 2 * S, plate_x1 + S, plate_y1 + 2 * S], radius=5 * S, fill=(0, 0, 0, 125))
        draw.rounded_rectangle([plate_x0, plate_y0, plate_x1, plate_y1], radius=5 * S, fill=(10, 13, 19, 240), outline=(255, 255, 255, 42), width=max(1, S))
        # Fine club-colored top accent line on each player plate
        draw.rectangle([plate_x0 + 5 * S, plate_y0, plate_x1 - 5 * S, plate_y0 + 2.6 * S], fill=rgba(accent if not is_gk else rating_tier_color(player.get("rating")), 245))

        # Top tier: Player Name (crisp condensed bold, big & readable on mobile!)
        draw_text_ink_centered(draw, cx_s, plate_y0 + plate_top_h / 2 + 1.5 * S, disp_name, name_font, rgba((250, 251, 252), 255), tracking=0.5 * S)

        # Divider inside plate
        draw.line([(plate_x0 + 7 * S, plate_y0 + plate_top_h), (plate_x1 - 7 * S, plate_y0 + plate_top_h)], fill=(255, 255, 255, 28), width=max(1, S))

        # Bottom tier: Position left · Rating right (bold condensed for crisp phone legibility)
        pos_label = (player.get("position") or slot_pos).upper()[:4]
        rating = player.get("rating")
        meta_cy = plate_y0 + plate_top_h + plate_bot_h / 2
        if rating is not None:
            try:
                rat_int = int(rating)
            except (TypeError, ValueError):
                rat_int = None
            r_col = rating_tier_color(rat_int)
            draw_text_ink_left(draw, plate_x0 + 11 * S, meta_cy, pos_label, meta_font, rgba((190, 202, 218), 245), tracking=0.6 * S)
            draw_text_ink_right(draw, plate_x1 - 11 * S, meta_cy, str(rating), meta_font, rgba(r_col, 255), tracking=0.4 * S)
        else:
            draw_text_ink_centered(draw, cx_s, meta_cy, pos_label, meta_font, rgba((190, 202, 218), 245), tracking=0.8 * S)

    canvas.alpha_composite(plate_layer)


def _draw_bench_section(
    draw: ImageDraw.ImageDraw,
    bench_players: List[Dict[str, Any]],
    reserves: List[Dict[str, Any]],
    primary: RGB,
    gk_pri: RGB,
    accent: RGB,
    top_y: float,
) -> float:
    """Render an architectural 3x3 substitutes team sheet and optional reserves strip."""
    y = top_y * S
    hdr_font = load_ui_font(16 * S, bold=True)
    count_font = load_display_font(26 * S)

    draw.rectangle([MARGIN * S, y - 5 * S, (MARGIN + 10) * S, y + 5 * S], fill=rgba(accent, 255))
    draw_text_ink_left(draw, (MARGIN + 22) * S, y, "SUBSTITUTES", hdr_font, rgba((226, 232, 240), 240), tracking=2.0 * S)
    draw_text_ink_right(draw, (W - MARGIN) * S, y, f"{len(bench_players)} / 9", count_font, rgba((180, 192, 210), 235), tracking=1.0 * S)
    draw.line([(MARGIN * S, y + 18 * S), ((W - MARGIN) * S, y + 18 * S)], fill=(255, 255, 255, 28), width=max(1, S))

    grid_top = y + 32 * S
    if not bench_players:
        draw.rounded_rectangle(
            [MARGIN * S, grid_top + 14 * S, (W - MARGIN) * S, grid_top + 106 * S],
            radius=8 * S,
            fill=(255, 255, 255, 7),
            outline=(255, 255, 255, 18),
            width=max(1, S),
        )
        draw_text_ink_centered(draw, (W / 2) * S, grid_top + 60 * S, "NO SUBSTITUTES REGISTERED", load_ui_font(16 * S, bold=True), rgba((168, 180, 198), 220), tracking=2.0 * S)
        bottom_y = grid_top + 124 * S
    else:
        cols = 3
        gap_x = 12 * S
        gap_y = 10 * S
        total_w = (W - 2 * MARGIN) * S
        cell_w = (total_w - (cols - 1) * gap_x) / cols
        cell_h = 64 * S

        pos_font = load_display_font(20 * S)
        name_font = load_display_font(31 * S)
        rat_font = load_display_font(34 * S)

        num_rows = (len(bench_players) + cols - 1) // cols
        for idx, sp in enumerate(bench_players):
            row = idx // cols
            col = idx % cols
            x0 = MARGIN * S + col * (cell_w + gap_x)
            y0 = grid_top + row * (cell_h + gap_y)
            x1 = x0 + cell_w
            y1 = y0 + cell_h
            cy = (y0 + y1) / 2

            pos_code = (sp.get("position") or "SUB").upper()
            is_gk = pos_code == "GK"
            strip_col = gk_pri if is_gk else primary
            if luminance(strip_col) < 0.06:
                strip_col = accent

            # Matte dark tile with subtle left kit accent bar
            draw.rounded_rectangle([x0, y0, x1, y1], radius=6 * S, fill=(255, 255, 255, 11), outline=(255, 255, 255, 24), width=max(1, S))
            draw.rounded_rectangle([x0, y0 + 8 * S, x0 + 5 * S, y1 - 8 * S], radius=2 * S, fill=rgba(strip_col, 245))

            # Clean position pill
            pw = 54 * S
            ph = 34 * S
            px0 = x0 + 13 * S
            draw.rounded_rectangle([px0, cy - ph / 2, px0 + pw, cy + ph / 2], radius=4 * S, fill=(0, 0, 0, 120), outline=(255, 255, 255, 28), width=max(1, S))
            draw_text_ink_centered(draw, px0 + pw / 2, cy, pos_code[:4], pos_font, rgba((220, 228, 238), 245), tracking=0.4 * S)

            # Full readable name (generous width!)
            name_x = px0 + pw + 12 * S
            s_rat = sp.get("rating")
            max_name_w = (x1 - 58 * S if s_rat is not None else x1 - 14 * S) - name_x
            raw_name = " ".join(str(sp.get("player_name") or "Sub").strip().split()).upper()
            draw_text_ink_left(draw, name_x, cy + 1 * S, fit_text_width(raw_name, name_font, max_name_w, tracking=0.3 * S), name_font, rgba((248, 250, 252), 255), tracking=0.3 * S)

            # Right-aligned tier-colored rating
            if s_rat is not None:
                try:
                    ri = int(s_rat)
                except (TypeError, ValueError):
                    ri = None
                draw_text_ink_right(draw, x1 - 14 * S, cy + 1 * S, str(s_rat), rat_font, rgba(rating_tier_color(ri), 255))

        bottom_y = grid_top + num_rows * cell_h + max(0, num_rows - 1) * gap_y

    # Reserves editorial strip (wrapped gracefully, max 2 lines)
    if reserves:
        ry = bottom_y + 28 * S
        label = f"RESERVES ({len(reserves)})"
        lbl_f = load_ui_font(15 * S, bold=True)
        txt_f = load_ui_font(17 * S, bold=False)
        lbl_end = draw_text_ink_left(draw, MARGIN * S, ry, label, lbl_f, rgba(accent, 240), tracking=1.4 * S)

        items = []
        for r in reserves[:10]:
            rn = str(r.get("player_name") or "Player").strip()
            rr = r.get("rating")
            items.append(f"{rn} ({rr})" if rr else rn)
        if len(reserves) > 10:
            items.append(f"+{len(reserves) - 10} more")

        max_w = (W - MARGIN) * S - (lbl_end + 18 * S)
        line1_parts: List[str] = []
        line2_parts: List[str] = []
        cur = line1_parts
        for item in items:
            trial = "  ·  ".join(cur + [item])
            if cur and measure_text(trial, txt_f) > max_w:
                if cur is line1_parts:
                    cur = line2_parts
                else:
                    line2_parts.append("…")
                    break
            cur.append(item)
        draw_text_ink_left(draw, lbl_end + 18 * S, ry, "  ·  ".join(line1_parts), txt_f, rgba((196, 206, 220), 235))
        if line2_parts:
            draw_text_ink_left(draw, lbl_end + 18 * S, ry + 24 * S, "  ·  ".join(line2_parts), txt_f, rgba((172, 184, 200), 220))
            return (ry + 40 * S) / S
        return (ry + 20 * S) / S

    return bottom_y / S


def _draw_footer(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    manager_name: str,
    manager_avatar_bytes: Optional[bytes],
    theme: Dict[str, Any],
    accent: RGB,
    tag: str,
) -> None:
    """Render clean manager identity strip and bottom chant anchor bar."""
    mgr_top = 1468 * S
    draw.line([(MARGIN * S, mgr_top), ((W - MARGIN) * S, mgr_top)], fill=(255, 255, 255, 32), width=max(1, S))

    cy = 1546 * S
    av_size = 78 * S
    ax0 = MARGIN * S
    ay0 = cy - av_size // 2

    # Crisp square-rounded avatar with subtle border
    pasted = False
    if manager_avatar_bytes:
        try:
            av = Image.open(io.BytesIO(manager_avatar_bytes)).convert("RGBA")
            av = av.resize((av_size, av_size), Image.Resampling.LANCZOS)
            mask = Image.new("L", (av_size, av_size), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, av_size, av_size], radius=10 * S, fill=255)
            canvas.paste(av, (int(ax0), int(ay0)), mask)
            pasted = True
        except Exception:
            pass

    if not pasted:
        draw.rounded_rectangle([ax0, ay0, ax0 + av_size, ay0 + av_size], radius=10 * S, fill=(255, 255, 255, 14))
        mcx = ax0 + av_size / 2
        draw.ellipse([mcx - 14 * S, ay0 + 18 * S, mcx + 14 * S, ay0 + 46 * S], fill=(100, 116, 139, 200))
        draw.pieslice([mcx - 26 * S, ay0 + 50 * S, mcx + 26 * S, ay0 + 102 * S], start=180, end=360, fill=(100, 116, 139, 200))

    draw.rounded_rectangle([ax0, ay0, ax0 + av_size, ay0 + av_size], radius=10 * S, outline=rgba(accent, 140), width=max(2, int(1.6 * S)))

    # Manager label & name
    tx = ax0 + av_size + 22 * S
    draw_text_ink_left(draw, tx, cy - 19 * S, "HEAD COACH  /  MANAGER", load_ui_font(15 * S, bold=True), rgba(accent, 240), tracking=1.8 * S)
    clean_mgr = str(manager_name or "MANAGER").strip().upper()
    mgr_font = load_display_font(46 * S if len(clean_mgr) <= 18 else 36 * S)
    draw_text_ink_left(draw, tx, cy + 17 * S, fit_text_width(clean_mgr, mgr_font, 480 * S, tracking=0.8 * S), mgr_font, rgba((248, 250, 252), 255), tracking=0.8 * S)

    # Right-aligned editorial club motto (clean typography — no clipboard clip-art!)
    s1 = str(theme.get("slogan_1") or "").strip().upper()
    s2 = str(theme.get("slogan_2") or "").strip().upper()
    if s1:
        draw_text_ink_right(draw, (W - MARGIN) * S, cy - 15 * S, s1, load_ui_font(16 * S, bold=True), rgba((180, 192, 210), 230), tracking=1.5 * S)
    if s2:
        draw_text_ink_right(draw, (W - MARGIN) * S, cy + 16 * S, s2, load_display_font(30 * S), rgba((248, 250, 252), 245), tracking=1.0 * S)

    # Bottom anchor bar with club chant
    strip_y = 1628 * S
    draw.rectangle([0, strip_y, W * S, H * S], fill=(0, 0, 0, 96))
    draw.line([(0, strip_y), (W * S, strip_y)], fill=(255, 255, 255, 22), width=max(1, S))
    fy = (strip_y + H * S) / 2
    chant = str(theme.get("chant") or "").strip().upper()
    draw_text_ink_left(
        draw,
        MARGIN * S,
        fy,
        fit_text_width(chant, load_ui_font(16 * S, bold=True), 860 * S, tracking=1.6 * S),
        load_ui_font(16 * S, bold=True),
        rgba((214, 222, 232), 235),
        tracking=1.6 * S,
    )
    # Minimal right-hand club/league stamp
    stamp_font = load_display_font(24 * S)
    draw_text_ink_right(draw, (W - MARGIN) * S, fy, f"{tag}  ·  MATCHDAY", stamp_font, rgba(accent, 225), tracking=1.4 * S)


def render_lineup_card(
    team_name: str,
    manager_name: str,
    formation_name: str,
    formation_slots: List[Tuple[str, float, float]],
    slot_assignments: List[Optional[Dict[str, Any]]],
    bench_players: List[Dict[str, Any]],
    reserves: List[Dict[str, Any]],
    theme: Dict[str, Any],
    manager_avatar_bytes: Optional[bytes] = None,
    preset_key: Optional[str] = None,
) -> io.BytesIO:
    """Render the complete editorial matchday lineup PNG into an in-memory BytesIO buffer."""
    primary = hex_to_rgb(theme.get("primary"), (15, 118, 110))
    secondary = hex_to_rgb(theme.get("secondary"), (255, 255, 255))
    gk_pri = hex_to_rgb(theme.get("gk_primary"), (24, 24, 27))
    accent = pick_readable_accent(primary, secondary)
    pattern = detect_kit_pattern(team_name, preset_key=preset_key)

    tag, clean_name = _split_title(team_name)
    monogram = tag or derive_monogram(clean_name)

    subs_list = list(bench_players[:9])
    all_reserves = list(bench_players[9:]) + list(reserves)

    team_ovr, dept = _compute_team_stats(formation_slots, slot_assignments)
    xi_count = sum(1 for p in slot_assignments if p is not None)

    # Render at 2x supersample for smooth curves, crisp text, and razor-sharp pitch chalk
    canvas = build_atmosphere_bg(W * S, H * S, primary, accent)

    # Render UI layers on a dedicated transparent overlay so RGBA alpha blends properly
    ui_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ui_draw = ImageDraw.Draw(ui_layer)

    _draw_header(
        canvas=canvas,
        draw=ui_draw,
        team_name=team_name,
        formation_name=formation_name,
        team_ovr=team_ovr,
        dept=dept,
        xi_count=xi_count,
        sub_count=len(subs_list),
        primary=primary,
        secondary=secondary,
        accent=accent,
    )
    canvas.alpha_composite(ui_layer)

    pitch_top_y = 290.0
    pitch_bot_y = 1076.0
    pitch_top_w = 884.0
    pitch_bot_w = 1068.0
    draw_stadium_pitch(
        canvas=canvas,
        x_center=W / 2.0,
        top_y=pitch_top_y,
        bottom_y=pitch_bot_y,
        top_w=pitch_top_w,
        bottom_w=pitch_bot_w,
        accent_rgb=accent,
        scale=S,
    )

    _draw_players_on_pitch(
        canvas=canvas,
        slots=formation_slots,
        assigned=slot_assignments,
        theme=theme,
        pattern=pattern,
        accent=accent,
        pitch_top_y=pitch_top_y,
        pitch_bot_y=pitch_bot_y,
        pitch_top_w=pitch_top_w,
        pitch_bot_w=pitch_bot_w,
    )

    # Bench + Footer drawn onto dedicated transparent RGBA overlay for true translucency
    lower_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    lower_draw = ImageDraw.Draw(lower_layer)
    _draw_bench_section(
        draw=lower_draw,
        bench_players=subs_list,
        reserves=all_reserves,
        primary=primary,
        gk_pri=gk_pri,
        accent=accent,
        top_y=1142.0,
    )
    _draw_footer(
        canvas=lower_layer,
        draw=lower_draw,
        manager_name=manager_name,
        manager_avatar_bytes=manager_avatar_bytes,
        theme=theme,
        accent=accent,
        tag=monogram,
    )
    canvas.alpha_composite(lower_layer)

    # Downsample to crisp final 1200x1720 PNG
    final = canvas.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    buf = io.BytesIO()
    final.save(buf, format="PNG", compress_level=4)
    buf.seek(0)
    return buf
