"""
SoFIFA Sep 19, 2025 (EA Sports FC 26) Database Integration Client.
Extracts official launch roster update (r=260004) player profiles, photos,
positions, ratings, market values, and wages.
"""
from __future__ import annotations

import asyncio
import logging
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
import discord

import unicodedata

logger = logging.getLogger("BeastlyBank.SoFIFA")

SOFIFA_ROSTER_VERSION = "260004"  # Sep 19, 2025 update in FC 26
SOFIFA_BASE_URL = "https://sofifa.com/players"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://sofifa.com/",
}


def normalize_text(text: str) -> str:
    """Strip accents, special characters, and lowercase text for robust fuzzy searching (e.g. Mbappé -> mbappe)."""
    if not text:
        return ""
    nfkd = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in nfkd if not unicodedata.combining(c))
    stripped = (
        stripped.replace("ø", "o")
        .replace("Ø", "o")
        .replace("æ", "ae")
        .replace("Æ", "ae")
        .replace("ß", "ss")
    )
    return stripped.lower().strip()


def _parse_sofifa_sync(
    keyword: str = "",
    offset: int = 0,
    timeout: int = 10,
    roster: Optional[str] = SOFIFA_ROSTER_VERSION,
) -> List[Dict[str, Any]]:
    """Synchronous HTTP worker to scrape SoFIFA players."""
    cols = ["pi", "ae", "hi", "wi", "pf", "oa", "pt", "bo", "bp", "vl", "wg", "rc", "cp", "cj"]
    query_params: List[Tuple[str, str]] = [("set", "true"), ("offset", str(offset))]
    if roster:
        query_params.append(("r", roster))
    if keyword:
        query_params.append(("keyword", keyword))
    for c in cols:
        query_params.append(("showCol[]", c))

    url = f"{SOFIFA_BASE_URL}?" + urllib.parse.urlencode(query_params)
    req = urllib.request.Request(url, headers=HEADERS)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        logger.warning("SoFIFA fetch error for keyword '%s': %s", keyword, e)
        return []

    rows = re.findall(r'<tr[^>]*>.*?</tr>', html, re.DOTALL)
    players = []
    for r in rows[1:]:  # Skip header row
        try:
            # Player ID
            pid_m = re.search(r'id="(\d+)" class="player-check"', r) or re.search(r'data-col="pi">(\d+)<', r)
            if not pid_m:
                continue
            pid = int(pid_m.group(1))

            # Avatar URL (high-resolution face photo)
            img_m = re.search(r'data-src="([^"]+players/[^"]+)"', r)
            if img_m:
                avatar = img_m.group(1).replace("26_60.png", "26_120.png")
            else:
                pid_str = str(pid).zfill(6)
                avatar = f"https://cdn.sofifa.net/players/{pid_str[:3]}/{pid_str[3:]}/26_120.png"

            # Robust name and relative link extraction
            name_m = re.search(r'<a href="(/player/\d+/[^/]+/(?:\d+/)?[^"]*)"[^>]*data-tippy-content="([^"]+)">([^<]+)</a>', r)
            if not name_m:
                name_m = re.search(r'<a href="(/player/\d+/[^/]+/(?:\d+/)?[^"]*)"[^>]*>([^<]+)</a>', r)
                if name_m:
                    link = name_m.group(1)
                    short_name = name_m.group(2).strip()
                    full_name = short_name
                else:
                    continue
            else:
                link = name_m.group(1)
                full_name = name_m.group(2).strip()
                short_name = name_m.group(3).strip()

            # Clean full name & short name
            full_name = full_name.strip()
            short_name = short_name.strip()

            # Nationalities
            nats = re.findall(r'<img title="([^"]+)"[^>]*data-src="([^"]+flags/[^"]+)"', r)
            main_nat = nats[0][0] if nats else "Unknown"
            flag_url = nats[0][1] if nats else ""

            # Positions
            pos_list = re.findall(r'<span class="pos pos\d+">([A-Z]+)</span>', r)
            primary_pos = pos_list[0] if pos_list else "ST"
            deduped_pos = list(dict.fromkeys(pos_list))
            positions_str = ", ".join(deduped_pos) if deduped_pos else primary_pos

            # Helper for column data
            def get_col(col_name: str) -> Optional[str]:
                m = re.search(rf'data-col="{col_name}"[^>]*>(?:<em[^>]*>)?([^<]+)', r)
                return m.group(1).strip() if m else None

            age = int(get_col("ae") or 25)
            ovr = int(get_col("oa") or 75)
            pot = int(get_col("pt") or ovr)
            best_pos = get_col("bp") or primary_pos
            value = get_col("vl") or "€0"
            wage = get_col("wg") or "€0"

            # Team
            team_m = re.search(r'<a href="/team/\d+/[^"]+">([^<]+)</a>', r)
            team_name = team_m.group(1).strip() if team_m else "Free Agent"
            team_logo_m = re.search(r'class="team"[^>]*data-src="([^"]+)"', r)
            team_logo = team_logo_m.group(1) if team_logo_m else ""

            players.append({
                "id": pid,
                "name": short_name,
                "full_name": full_name,
                "primary_pos": primary_pos,
                "positions": positions_str,
                "overall_rating": ovr,
                "potential": pot,
                "best_pos": best_pos,
                "age": age,
                "team": team_name,
                "team_logo": team_logo,
                "nationality": main_nat,
                "flag_url": flag_url,
                "value": value,
                "wage": wage,
                "avatar": avatar,
                "url": f"https://sofifa.com{link}",
                "search_text": f"{normalize_text(short_name)} {normalize_text(full_name)}",
            })
        except Exception as e:
            logger.debug("Error parsing row: %s", e)

    return players


async def fetch_sofifa_players(
    keyword: str = "",
    offset: int = 0,
    timeout: int = 10,
    roster: Optional[str] = SOFIFA_ROSTER_VERSION,
) -> List[Dict[str, Any]]:
    """
    Asynchronously fetch and parse SoFIFA players with multi-word fallbacks and intelligent ranking.
    Defaults to the official Sep 19, 2025 FC 26 launch database (r=260004).
    """
    clean = keyword.strip()
    # Primary search
    results = await asyncio.to_thread(
        _parse_sofifa_sync, keyword=clean, offset=offset, timeout=timeout, roster=roster
    )

    # Multi-word fallback: if compound name (e.g. "Vinicius Jr", "Son Heung-min") returns 0, try individual words
    if not results and clean and " " in clean:
        words = clean.split()
        for w in [words[-1], words[0]]:
            if len(w) >= 3 and w.lower() not in ("jr", "sr", "de", "da", "van", "von", "del"):
                fallback_res = await asyncio.to_thread(
                    _parse_sofifa_sync, keyword=w, offset=0, timeout=timeout, roster=roster
                )
                if fallback_res:
                    results = fallback_res
                    break

    # If no results with Sep 19 2025 roster, try without roster restriction (e.g. for free agents or late-added stars)
    if not results and clean and roster == SOFIFA_ROSTER_VERSION:
        results = await asyncio.to_thread(
            _parse_sofifa_sync, keyword=clean, offset=offset, timeout=timeout, roster=None
        )

    # If multiple candidates and keyword provided, rank matching candidate highest
    if results and len(results) > 1 and clean:
        try:
            from utils.name_matcher import match_player_name
            candidate_names = [p["full_name"] for p in results]
            best_name, score, _ = match_player_name(clean, candidate_names)
            if best_name:
                idx = next((i for i, p in enumerate(results) if p["full_name"] == best_name), None)
                if idx is not None and idx > 0:
                    matched_p = results.pop(idx)
                    results.insert(0, matched_p)
        except Exception as e:
            logger.debug("Ranking error in fetch_sofifa_players: %s", e)

    return results


def build_sofifa_filter_url(
    keyword: str = "",
    position: Optional[str] = None,
    min_ovr: Optional[int] = None,
    max_ovr: Optional[int] = None,
    min_pot: Optional[int] = None,
    max_pot: Optional[int] = None,
    min_age: Optional[int] = None,
    max_age: Optional[int] = None,
    sort: str = "ovr_desc",
    roster: str = SOFIFA_ROSTER_VERSION,
) -> str:
    """Build a direct SoFIFA website filter URL pinned to the Sep 19, 2025 roster (r=260004)."""
    params: List[Tuple[str, str]] = [("r", roster), ("set", "true")]
    if keyword:
        params.append(("keyword", keyword))
    pos_map = {
        "DEF": ["CB", "LB", "RB", "LWB", "RWB"],
        "MID": ["CDM", "CM", "CAM", "LM", "RM"],
        "ATT": ["LW", "RW", "ST", "CF"],
    }
    if position and position.upper() != "ALL":
        for p in pos_map.get(position.upper(), [position.upper()]):
            params.append(("pn[]", p))
    if min_ovr is not None:
        params.append(("oal", str(min_ovr)))
    if max_ovr is not None:
        params.append(("oah", str(max_ovr)))
    if min_pot is not None:
        params.append(("ptl", str(min_pot)))
    if max_pot is not None:
        params.append(("pth", str(max_pot)))
    if min_age is not None:
        params.append(("ael", str(min_age)))
    if max_age is not None:
        params.append(("aeh", str(max_age)))
    sort_map = {
        "ovr_desc": ("oa", "desc"),
        "pot_desc": ("pt", "desc"),
        "age_asc": ("ae", "asc"),
        "age_desc": ("ae", "desc"),
        "value_desc": ("vl", "desc"),
        "wage_desc": ("wg", "desc"),
    }
    col, direction = sort_map.get(sort, ("oa", "desc"))
    params.append(("col", col))
    params.append(("sort", direction))
    return f"{SOFIFA_BASE_URL}?" + urllib.parse.urlencode(params)


def sofifa_player_embed(player: Dict[str, Any]) -> discord.Embed:
    """
    Generate a clean, focused, broadcast-style player card embed.
    Handles both men (SoFIFA Sep 19, 2025 r=260004) and women (EA FC 26 Sep 2025 launch ratings).
    """
    ovr = player.get("overall_rating", 75)
    raw_pot = player.get("potential")
    pot = int(raw_pot) if raw_pot not in (None, 0, "") else None
    full_name = player.get("full_name") or player.get("name", "Unknown Player")
    team = player.get("team") or "Free Agent"
    nat = player.get("nationality") or "Unknown"
    positions = player.get("positions") or player.get("primary_pos", "ST")
    raw_age = player.get("age")
    age = int(raw_age) if raw_age not in (None, 0, "") else None
    value = player.get("value") or ""
    wage = player.get("wage") or ""
    is_female = str(player.get("gender") or "male").lower() == "female"
    sofifa_url = player.get("url") or (
        "https://www.ea.com/games/ea-sports-fc/ratings" if is_female else f"https://sofifa.com/player/{player.get('id', '')}"
    )
    avatar = player.get("avatar") or player.get("avatar_url") or ""

    # Dynamic Card Color by OVR
    if ovr >= 90:
        color = 0xF59E0B  # Elite Gold
    elif ovr >= 85:
        color = 0x10B981  # Master Emerald
    elif ovr >= 80:
        color = 0x06B6D4  # Star Cyan
    elif ovr >= 75:
        color = 0x94A3B8  # Silver
    else:
        color = 0xB45309  # Bronze

    is_cr7 = (not is_female) and (player.get("id") == 20801 or "cristiano ronaldo" in full_name.lower() or "c. ronaldo" in full_name.lower())
    goat_tag = " 🐐" if is_cr7 else ""
    gender_tag = " [Women]" if is_female else ""
    display_title_name = "Cristiano Ronaldo" if is_cr7 else full_name

    embed = discord.Embed(
        title=f"⭐ [{ovr}] {display_title_name}{goat_tag}{gender_tag}",
        url=sofifa_url,
        description=f"🏛️ **{team}**  •  🌍 **{nat}**",
        color=color,
    )

    if avatar:
        embed.set_thumbnail(url=avatar)

    pot_str = f" (Potential: **{pot}**)" if pot is not None else ""
    embed.add_field(
        name="📊 Rating & Potential",
        value=f"**{ovr} OVR**{pot_str}",
        inline=True,
    )
    embed.add_field(
        name="🎯 Positions",
        value=f"**{positions}**",
        inline=True,
    )
    embed.add_field(
        name="🎂 Age",
        value=(f"**{age}** years old" if age is not None else "—"),
        inline=True,
    )
    if value or not is_female:
        embed.add_field(
            name="💰 Market Value",
            value=(f"**{value}**" if value else "—"),
            inline=True,
        )
    if wage or not is_female:
        embed.add_field(
            name="💵 Weekly Wage",
            value=(f"**{wage}** / week" if wage else "—"),
            inline=True,
        )
    embed.add_field(
        name=("🔗 Official Ratings" if is_female else "🔗 SoFIFA Profile"),
        value=f"[{'View on EA FC' if is_female else 'View on SoFIFA'}]({sofifa_url})",
        inline=True,
    )

    if is_female:
        footer_text = "EA Sports FC 26 • Sep 2025 Launch Women's Ratings (Top 26) • SoFIFA doesn't list women"
    else:
        footer_text = "EA Sports FC 26 Database • Sep 19, 2025 Update (r=260004)"
        if is_cr7:
            footer_text += " • SIUUU! 🐐"
    embed.set_footer(
        text=footer_text,
        icon_url="https://cdn.sofifa.net/favicon.ico",
    )
    return embed
