"""
SoFIFA Cog: FC 26 Sep 19, 2025 Database integration.
Provides player lookups with instant Discord keystroke autocomplete,
displaying photo, OVR, positions, age, market value, weekly wages, and direct links.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Literal, Optional
import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils.checks import is_banker_or_admin
from utils.embeds import error_embed, send_msg
from utils.sofifa import fetch_sofifa_players, sofifa_player_embed
from utils.sofifa_views import SoFIFABrowserView, SoFIFAFilters

logger = logging.getLogger("BeastlyBank.SoFIFA")


class SoFIFAView(discord.ui.View):
    """Interactive action row providing direct link to the player on SoFIFA."""

    def __init__(self, url: str):
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Button(
                label="View on SoFIFA",
                url=url,
                emoji="🌐",
                style=discord.ButtonStyle.link,
            )
        )


async def sofifa_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> List[app_commands.Choice[str]]:
    """
    Live Discord keystroke autocomplete matching FC 26 players.
    Searches local SQLite cache (<5ms response time).
    If few matches are found and user typed >=3 characters, performs quick background fetch.
    """
    from utils.name_matcher import normalize_text as nm_normalize_text
    clean = current.strip()
    norm_q = nm_normalize_text(clean) if clean else ""
    is_goat_alias = norm_q in ("goat", "the goat", "cr7", "siu", "siuu", "siuuu") or norm_q.startswith("goat")
    search_term = "Cristiano Ronaldo" if is_goat_alias else clean

    db = interaction.client.db  # type: ignore

    # Fast cache search
    results = await db.search_cached_sofifa_players(search_term, limit=25)

    # If no results found in cache and user typed >= 3 chars, attempt live fetch with strict 1.2s timeout
    if not results and len(search_term) >= 3:
        try:
            fetched = await asyncio.wait_for(
                fetch_sofifa_players(keyword=search_term, timeout=2),
                timeout=1.2,
            )
            if fetched:
                await db.cache_sofifa_players(fetched)
                results = await db.search_cached_sofifa_players(search_term, limit=25)
        except Exception:
            pass

    choices: List[app_commands.Choice[str]] = []
    for p in results:
        g_tag = " [F]" if str(p.get("gender") or "male").lower() == "female" else ""
        label = f"{p['name']}{g_tag} ({p['overall_rating']} {p['primary_pos']}) • {p['team']}"
        if is_goat_alias and (p.get("id") == 20801 or "ronaldo" in p.get("name", "").lower()):
            label = f"🐐 {p['name']} ({p['overall_rating']} {p['primary_pos']}) • {p['team']} [GOAT]"
        if len(label) > 100:
            label = label[:97] + "..."
        # Value passed to command handler
        choices.append(app_commands.Choice(name=label, value=str(p["id"])))

    return choices[:25]


class SoFIFACog(commands.Cog, name="SoFIFA FC 26"):
    """Search official EA Sports FC 26 player database (Sep 19, 2025 update)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._seeder_task: Optional[asyncio.Task] = None

    async def cog_load(self):
        """Start pre-seeding top players safely in the background."""
        self._seeder_task = asyncio.create_task(self._safe_seed_top_players())

    def cog_unload(self):
        if self._seeder_task and not self._seeder_task.done():
            self._seeder_task.cancel()

    @property
    def db(self):
        return self.bot.db  # type: ignore

    # ------------------ Background Top Players Seeder ------------------ #

    async def _safe_seed_top_players(self):
        """Pre-seed top players on startup so autocomplete is populated immediately."""
        try:
            # Safely wait for client to establish connection
            while not self.bot.is_ready():
                await asyncio.sleep(2)

            await self.db.ensure_sofifa_women_seeded()
            cnt = await self.db.get_cached_sofifa_player_count()
            if cnt < 200:
                logger.info("Pre-seeding top SoFIFA FC 26 players (current count: %d)...", cnt)
                for offset in (0, 60, 120, 180):
                    players = await fetch_sofifa_players(offset=offset, timeout=10)
                    if players:
                        await self.db.cache_sofifa_players(players)
                        logger.info("Cached %d players from offset %d", len(players), offset)
                    await asyncio.sleep(1)
                final_cnt = await self.db.get_cached_sofifa_player_count()
                logger.info("SoFIFA pre-seeding complete! Total cached: %d", final_cnt)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.warning("Error pre-seeding SoFIFA players: %s", e)

    # ------------------ Common Lookup Handler ------------------ #

    async def _lookup_and_send(
        self,
        target: discord.Interaction | commands.Context,
        query: str,
    ):
        """Resolve player from ID, name, or live scraper and send player card."""
        clean = query.strip()
        if not clean:
            await send_msg(
                target,
                embed=error_embed("Missing Player", "Please provide a player name or choose from autocomplete!"),
                ephemeral=True,
            )
            return

        is_interaction = isinstance(target, discord.Interaction)
        if is_interaction and not target.response.is_done():
            await target.response.defer()

        from utils.name_matcher import normalize_text as nm_normalize_text
        norm_q = nm_normalize_text(clean)
        is_goat = norm_q in ("goat", "the goat", "cr7", "siu", "siuu", "siuuu") or norm_q.startswith("goat")

        player_data: Optional[Dict[str, Any]] = None

        # GOAT easter egg: shortcut directly to Cristiano Ronaldo (CR7, id 20801)
        if is_goat:
            player_data = await self.db.get_cached_sofifa_player("20801")
            if not player_data:
                player_data = await self.db.get_cached_sofifa_player("Cristiano Ronaldo")
            if not player_data:
                clean = "Cristiano Ronaldo"

        # Check by numeric ID first (sent by autocomplete selection)
        if not player_data:
            if clean.isdigit():
                player_data = await self.db.get_cached_sofifa_player(clean)
            elif ":" in clean and clean.split(":")[0].isdigit():
                player_data = await self.db.get_cached_sofifa_player(clean.split(":")[0])

        # If not found by ID, search cache by name
        if not player_data:
            player_data = await self.db.get_cached_sofifa_player(clean)

        # If still not found, fetch live from SoFIFA
        if not player_data:
            results = await fetch_sofifa_players(keyword=clean, timeout=8)
            if results:
                await self.db.cache_sofifa_players(results)
                clean_lower = clean.lower()
                for r in results:
                    if clean_lower in r["name"].lower() or clean_lower in r["full_name"].lower():
                        player_data = r
                        break
                if not player_data:
                    player_data = results[0]

        if not player_data:
            await send_msg(
                target,
                embed=error_embed(
                    "Player Not Found",
                    f"No player found matching **{clean}** in the SoFIFA Sep 19, 2025 FC 26 database.",
                ),
                ephemeral=True,
            )
            return

        embed = sofifa_player_embed(player_data)
        url = player_data.get("url") or f"https://sofifa.com/player/{player_data.get('id', '')}"
        view = SoFIFAView(url)
        await send_msg(target, embed=embed, view=view)

    # ------------------ Slash Command ------------------ #

    @app_commands.command(
        name="sofifa",
        description="Search or filter FC 26 players (Sep 19, 2025) — men & women, website-style filters.",
    )
    @app_commands.describe(
        player="Optional player name (leave blank to open the interactive filter browser)",
        gender="Filter by Men, Women, or All",
        position="Position or group (GK, CB, LB, RB, CDM, CM, CAM, LM, RM, LW, RW, ST, DEF, MID, ATT)",
        min_ovr="Minimum OVR (40-99)",
        max_ovr="Maximum OVR (40-99)",
        min_pot="Minimum Potential (40-99)",
        min_age="Minimum Age (15-45)",
        max_age="Maximum Age (15-45)",
        nationality="Country name filter (e.g. Spain, France, England)",
        team="Club name filter (e.g. Barcelona, Real Madrid, Arsenal)",
        sort="Sort order for filter results",
    )
    @app_commands.autocomplete(player=sofifa_autocomplete)
    async def sofifa_slash(
        self,
        interaction: discord.Interaction,
        player: Optional[str] = None,
        gender: Literal["all", "male", "female"] = "all",
        position: Optional[str] = None,
        min_ovr: Optional[app_commands.Range[int, 40, 99]] = None,
        max_ovr: Optional[app_commands.Range[int, 40, 99]] = None,
        min_pot: Optional[app_commands.Range[int, 40, 99]] = None,
        min_age: Optional[app_commands.Range[int, 15, 45]] = None,
        max_age: Optional[app_commands.Range[int, 15, 45]] = None,
        nationality: Optional[str] = None,
        team: Optional[str] = None,
        sort: Literal["ovr_desc", "pot_desc", "growth_desc", "age_asc", "age_desc", "value_desc", "wage_desc"] = "ovr_desc",
    ):
        """Slash command supporting instant player lookup OR full website-style filtering."""
        await self.db.ensure_sofifa_women_seeded()
        has_filters = any([
            gender != "all",
            position,
            min_ovr is not None,
            max_ovr is not None,
            min_pot is not None,
            min_age is not None,
            max_age is not None,
            nationality,
            team,
            sort != "ovr_desc",
        ])

        # Direct single-player lookup when player is chosen without extra filters
        if player and not has_filters:
            await self._lookup_and_send(interaction, player)
            return

        await interaction.response.defer()
        filters = SoFIFAFilters(
            query=(player or "").strip(),
            gender=gender,
            position=(position or "ALL").strip().upper(),
            min_ovr=min_ovr,
            max_ovr=max_ovr,
            min_pot=min_pot,
            min_age=min_age,
            max_age=max_age,
            nationality=(nationality or "").strip(),
            team=(team or "").strip(),
            sort=sort,
            page=0,
        )
        view = SoFIFABrowserView(db=self.db, filters=filters)
        embed = await view.load()
        await send_msg(interaction, embed=embed, view=view)

    # ------------------ Prefix Command ------------------ #

    @commands.command(name="sofifa", aliases=["sofifaplayer", "fut", "fc26", "futplayer"])
    async def sofifa_prefix(self, ctx: commands.Context, *, player: Optional[str] = None):
        """Prefix command: `bb!sofifa` (browser), `bb!sofifa women`, or `bb!sofifa <player_name>`."""
        await self.db.ensure_sofifa_women_seeded()
        clean = (player or "").strip()
        low = clean.lower()
        if not clean or low in ("all", "men", "male", "women", "female", "browse", "filter"):
            g = "female" if low in ("women", "female") else ("male" if low in ("men", "male") else "all")
            view = SoFIFABrowserView(db=self.db, filters=SoFIFAFilters(gender=g))
            embed = await view.load()
            await ctx.send(embed=embed, view=view)
            return
        await self._lookup_and_send(ctx, clean)

    # ------------------ Banker Pre-seeding Command ------------------ #

    @commands.command(name="sofifaseed")
    async def sofifaseed(self, ctx: commands.Context, pages: int = 5):
        """Banker command to populate/update the local cache from SoFIFA (Sep 19, 2025)."""
        if not is_banker_or_admin(ctx.author):
            await ctx.send(embed=error_embed("Permission Denied", "Only BeastlyBank bankers or admins can run this command."))
            return

        pages = max(1, min(pages, 10))
        status_msg = await ctx.send(f"⏳ Pre-seeding SoFIFA cache with {pages} pages of top FC 26 players...")
        total_added = 0
        for i in range(pages):
            offset = i * 60
            batch = await fetch_sofifa_players(offset=offset, timeout=10)
            if batch:
                added = await self.db.cache_sofifa_players(batch)
                total_added += added
            await asyncio.sleep(0.5)

        total_count = await self.db.get_cached_sofifa_player_count()
        await status_msg.edit(
            content=f"✅ **SoFIFA Cache Seeded!**\n"
            f"• Newly cached/updated: **{total_added}** players\n"
            f"• Total database size: **{total_count:,}** players\n"
            f"• Roster Version: **Sep 19, 2025 (r=260004)**"
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(SoFIFACog(bot))
