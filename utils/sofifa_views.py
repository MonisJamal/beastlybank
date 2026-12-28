"""
Interactive website-style filter browser for /sofifa.
Supports Gender (All / Men / Women), Position/Group, Sort, Pagination,
advanced Filters Modal (OVR, POT, Age, Nationality, Club, Keyword), and
click-to-inspect full player profiles.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional

import discord

from utils.embeds import error_embed
from utils.sofifa import build_sofifa_filter_url, sofifa_player_embed

POSITION_OPTIONS: List[tuple[str, str]] = [
    ("All Positions", "ALL"),
    ("Attackers (Group)", "ATT"),
    ("Midfielders (Group)", "MID"),
    ("Defenders (Group)", "DEF"),
    ("GK", "GK"),
    ("CB", "CB"),
    ("LB", "LB"),
    ("RB", "RB"),
    ("LWB", "LWB"),
    ("RWB", "RWB"),
    ("CDM", "CDM"),
    ("CM", "CM"),
    ("CAM", "CAM"),
    ("LM", "LM"),
    ("RM", "RM"),
    ("LW", "LW"),
    ("RW", "RW"),
    ("ST", "ST"),
    ("CF", "CF"),
]

SORT_OPTIONS: List[tuple[str, str]] = [
    ("Highest OVR", "ovr_desc"),
    ("Highest Potential", "pot_desc"),
    ("Biggest Growth (POT-OVR)", "growth_desc"),
    ("Youngest First", "age_asc"),
    ("Oldest First", "age_desc"),
    ("Highest Value", "value_desc"),
    ("Highest Wage", "wage_desc"),
]
SORT_LABELS = {val: label for label, val in SORT_OPTIONS}
PAGE_SIZE = 10


@dataclass
class SoFIFAFilters:
    query: str = ""
    gender: str = "all"          # "all" | "male" | "female"
    position: str = "ALL"        # "ALL" | group | specific position
    min_ovr: Optional[int] = None
    max_ovr: Optional[int] = None
    min_pot: Optional[int] = None
    max_pot: Optional[int] = None
    min_age: Optional[int] = None
    max_age: Optional[int] = None
    nationality: str = ""
    team: str = ""
    sort: str = "ovr_desc"
    page: int = 0

    def summary_chips(self) -> List[str]:
        chips: List[str] = []
        if self.gender == "male":
            chips.append("Men")
        elif self.gender == "female":
            chips.append("Women")
        else:
            chips.append("All Genders")
        if self.position and self.position != "ALL":
            chips.append(f"Pos: {self.position}")
        if self.min_ovr is not None or self.max_ovr is not None:
            chips.append(f"OVR: {self.min_ovr or 40}-{self.max_ovr or 99}")
        if self.min_pot is not None or self.max_pot is not None:
            chips.append(f"POT: {self.min_pot or 40}-{self.max_pot or 99}")
        if self.min_age is not None or self.max_age is not None:
            chips.append(f"Age: {self.min_age or 15}-{self.max_age or 45}")
        if self.nationality:
            chips.append(f"Nat: {self.nationality}")
        if self.team:
            chips.append(f"Club: {self.team}")
        if self.query:
            chips.append(f'Search: "{self.query}"')
        chips.append(f"Sort: {SORT_LABELS.get(self.sort, self.sort)}")
        return chips


def build_results_embed(
    rows: List[Dict[str, Any]],
    total: int,
    filters: SoFIFAFilters,
) -> discord.Embed:
    """Render a compact, readable SoFIFA-style filtered results embed."""
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page_num = filters.page + 1

    embed = discord.Embed(
        title="SoFIFA FC 26 Browser  •  Sep 19, 2025",
        description=" • ".join(f"`{c}`" for c in filters.summary_chips()),
        color=0x0E7490 if filters.gender == "female" else 0xF59E0B,
    )

    if not rows:
        embed.add_field(
            name="No Matches",
            value="No players matched those filters. Try widening OVR/Age or clicking **Reset**.",
            inline=False,
        )
    else:
        lines: List[str] = []
        start_rank = filters.page * PAGE_SIZE + 1
        for i, p in enumerate(rows, start=start_rank):
            ovr = p.get("overall_rating", 0)
            pot = p.get("potential")
            age = p.get("age")
            is_f = str(p.get("gender") or "male").lower() == "female"
            tag = "♀" if is_f else "♂"
            pos = p.get("primary_pos") or "?"
            name = p.get("name") or "Player"
            team = p.get("team") or "Free Agent"
            extras: List[str] = []
            if pot not in (None, 0):
                extras.append(f"POT {pot}")
            if age not in (None, 0):
                extras.append(f"{age}y")
            if p.get("value") and p.get("value") not in ("", "€0"):
                extras.append(str(p["value"]))
            ext_str = f" • {' / '.join(extras)}" if extras else ""
            lines.append(f"**{i}.** `{ovr}` **{name}** {tag} `{pos}` — {team}{ext_str}")
        embed.add_field(
            name=f"Results ({total:,} found)",
            value="\n".join(lines)[:1024],
            inline=False,
        )

    footer = f"Page {page_num}/{total_pages} • Roster r=260004 (Sep 19, 2025)"
    if filters.gender in ("female", "all"):
        footer += " • Women: EA FC 26 Top 26 (Sep 2025)"
    embed.set_footer(text=footer)
    return embed


def _parse_int_range(raw: str, lo: int, hi: int) -> tuple[Optional[int], Optional[int]]:
    """Parse '80-90', '80+', '85', or '' into (min_val, max_val)."""
    s = raw.strip()
    if not s:
        return (None, None)
    if s.endswith("+") and s[:-1].strip().isdigit():
        v = max(lo, min(hi, int(s[:-1].strip())))
        return (v, None)
    if "-" in s:
        parts = [pt.strip() for pt in s.split("-", 1)]
        a = int(parts[0]) if parts[0].isdigit() else None
        b = int(parts[1]) if parts[1].isdigit() else None
        return (max(lo, min(hi, a)) if a is not None else None, max(lo, min(hi, b)) if b is not None else None)
    if s.isdigit():
        v = max(lo, min(hi, int(s)))
        return (v, None)
    return (None, None)


class SoFIFAFilterModal(discord.ui.Modal, title="SoFIFA Filters"):
    """Website-style numeric and text filters modal."""

    def __init__(self, browser: "SoFIFABrowserView"):
        super().__init__()
        self.browser = browser
        f = browser.filters

        ovr_def = f"{f.min_ovr or ''}-{f.max_ovr or ''}" if (f.min_ovr or f.max_ovr) else ""
        age_def = f"{f.min_age or ''}-{f.max_age or ''}" if (f.min_age or f.max_age) else ""
        self.ovr_input = discord.ui.TextInput(
            label="OVR Range (e.g. 85-92 or 85+)",
            default=ovr_def,
            required=False,
            max_length=12,
        )
        self.age_input = discord.ui.TextInput(
            label="Age Range (e.g. 16-21 or 25+)",
            default=age_def,
            required=False,
            max_length=12,
        )
        self.nationality_input = discord.ui.TextInput(
            label="Nationality (e.g. Spain, France, England)",
            default=f.nationality,
            required=False,
            max_length=40,
        )
        self.team_input = discord.ui.TextInput(
            label="Club / Team (e.g. Barcelona, Real Madrid)",
            default=f.team,
            required=False,
            max_length=40,
        )
        self.keyword_input = discord.ui.TextInput(
            label="Name Search Keyword",
            default=f.query,
            required=False,
            max_length=40,
        )
        for item in (self.ovr_input, self.age_input, self.nationality_input, self.team_input, self.keyword_input):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        min_ovr, max_ovr = _parse_int_range(self.ovr_input.value, 40, 99)
        min_age, max_age = _parse_int_range(self.age_input.value, 15, 45)
        self.browser.filters = replace(
            self.browser.filters,
            min_ovr=min_ovr,
            max_ovr=max_ovr,
            min_age=min_age,
            max_age=max_age,
            nationality=self.nationality_input.value.strip(),
            team=self.team_input.value.strip(),
            query=self.keyword_input.value.strip(),
            page=0,
        )
        await interaction.response.defer()
        await self.browser.refresh(interaction)


class SoFIFABrowserView(discord.ui.View):
    """Interactive SoFIFA-style filterable & paginated browser view."""

    def __init__(self, db: Any, filters: Optional[SoFIFAFilters] = None):
        super().__init__(timeout=300)
        self.db = db
        self.filters = filters or SoFIFAFilters()
        self.rows: List[Dict[str, Any]] = []
        self.total: int = 0
        self.viewing_player: Optional[Dict[str, Any]] = None

        # Row 0: Gender toggle buttons
        self.btn_all = discord.ui.Button(label="All", row=0)
        self.btn_men = discord.ui.Button(label="Men", row=0)
        self.btn_women = discord.ui.Button(label="Women", row=0)
        self.btn_all.callback = self._make_gender_cb("all")
        self.btn_men.callback = self._make_gender_cb("male")
        self.btn_women.callback = self._make_gender_cb("female")

        # Row 1: Position dropdown
        self.pos_select = discord.ui.Select(
            placeholder="Position: All",
            options=[discord.SelectOption(label=lbl, value=val) for lbl, val in POSITION_OPTIONS],
            row=1,
        )
        self.pos_select.callback = self._on_pos

        # Row 2: Sort dropdown
        self.sort_select = discord.ui.Select(
            placeholder="Sort: Highest OVR",
            options=[discord.SelectOption(label=lbl, value=val) for lbl, val in SORT_OPTIONS],
            row=2,
        )
        self.sort_select.callback = self._on_sort

        # Row 3: Nav + Filter modal + Reset + External link
        self.btn_prev = discord.ui.Button(label="Prev", style=discord.ButtonStyle.secondary, row=3)
        self.btn_next = discord.ui.Button(label="Next", style=discord.ButtonStyle.secondary, row=3)
        self.btn_filters = discord.ui.Button(label="Filters", style=discord.ButtonStyle.primary, row=3)
        self.btn_reset = discord.ui.Button(label="Reset", style=discord.ButtonStyle.secondary, row=3)
        self.btn_prev.callback = self._on_prev
        self.btn_next.callback = self._on_next
        self.btn_filters.callback = self._on_filters
        self.btn_reset.callback = self._on_reset

        # Row 4: Player quick-inspect dropdown (populated per page) or Back button
        self.inspect_select: Optional[discord.ui.Select] = None
        self.btn_back = discord.ui.Button(label="Back to Results", style=discord.ButtonStyle.primary, row=0)
        self.btn_back.callback = self._on_back

        self._rebuild_items()

    def _make_gender_cb(self, gender: str):
        async def _cb(interaction: discord.Interaction):
            self.filters = replace(self.filters, gender=gender, page=0)
            await interaction.response.defer()
            await self.refresh(interaction)
        return _cb

    async def _on_pos(self, interaction: discord.Interaction):
        self.filters = replace(self.filters, position=self.pos_select.values[0], page=0)
        await interaction.response.defer()
        await self.refresh(interaction)

    async def _on_sort(self, interaction: discord.Interaction):
        self.filters = replace(self.filters, sort=self.sort_select.values[0], page=0)
        await interaction.response.defer()
        await self.refresh(interaction)

    async def _on_prev(self, interaction: discord.Interaction):
        if self.filters.page > 0:
            self.filters = replace(self.filters, page=self.filters.page - 1)
        await interaction.response.defer()
        await self.refresh(interaction)

    async def _on_next(self, interaction: discord.Interaction):
        total_pages = max(1, (self.total + PAGE_SIZE - 1) // PAGE_SIZE)
        if self.filters.page + 1 < total_pages:
            self.filters = replace(self.filters, page=self.filters.page + 1)
        await interaction.response.defer()
        await self.refresh(interaction)

    async def _on_filters(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SoFIFAFilterModal(self))

    async def _on_reset(self, interaction: discord.Interaction):
        self.filters = SoFIFAFilters()
        await interaction.response.defer()
        await self.refresh(interaction)

    async def _on_inspect(self, interaction: discord.Interaction):
        assert self.inspect_select is not None
        pid = self.inspect_select.values[0]
        await interaction.response.defer()
        pdata = await self.db.get_cached_sofifa_player(pid)
        if not pdata:
            await interaction.followup.send(embed=error_embed("Not Found", "Player data unavailable."), ephemeral=True)
            return
        self.viewing_player = pdata
        self._rebuild_items()
        await interaction.edit_original_response(embed=sofifa_player_embed(pdata), view=self)

    async def _on_back(self, interaction: discord.Interaction):
        self.viewing_player = None
        await interaction.response.defer()
        self._rebuild_items()
        await interaction.edit_original_response(
            embed=build_results_embed(self.rows, self.total, self.filters),
            view=self,
        )

    def _rebuild_items(self) -> None:
        self.clear_items()
        if self.viewing_player is not None:
            self.add_item(self.btn_back)
            url = self.viewing_player.get("url") or "https://www.ea.com/games/ea-sports-fc/ratings"
            lbl = "View on EA FC" if str(self.viewing_player.get("gender") or "male").lower() == "female" else "View on SoFIFA"
            self.add_item(discord.ui.Button(label=lbl, url=url, style=discord.ButtonStyle.link, row=0))
            return

        # Gender buttons
        self.btn_all.style = discord.ButtonStyle.primary if self.filters.gender == "all" else discord.ButtonStyle.secondary
        self.btn_men.style = discord.ButtonStyle.primary if self.filters.gender == "male" else discord.ButtonStyle.secondary
        self.btn_women.style = discord.ButtonStyle.primary if self.filters.gender == "female" else discord.ButtonStyle.secondary
        self.add_item(self.btn_all)
        self.add_item(self.btn_men)
        self.add_item(self.btn_women)

        # Position dropdown defaults
        for opt in self.pos_select.options:
            opt.default = (opt.value == self.filters.position)
        self.pos_select.placeholder = f"Position: {self.filters.position}"
        self.add_item(self.pos_select)

        # Sort dropdown defaults
        for opt in self.sort_select.options:
            opt.default = (opt.value == self.filters.sort)
        self.sort_select.placeholder = f"Sort: {SORT_LABELS.get(self.filters.sort, self.filters.sort)}"
        self.add_item(self.sort_select)

        # Nav + Filters + Reset + optional website link
        total_pages = max(1, (self.total + PAGE_SIZE - 1) // PAGE_SIZE)
        self.btn_prev.disabled = (self.filters.page <= 0)
        self.btn_next.disabled = (self.filters.page + 1 >= total_pages)
        self.add_item(self.btn_prev)
        self.add_item(self.btn_next)
        self.add_item(self.btn_filters)
        self.add_item(self.btn_reset)
        if self.filters.gender != "female":
            site_url = build_sofifa_filter_url(
                keyword=self.filters.query,
                position=self.filters.position,
                min_ovr=self.filters.min_ovr,
                max_ovr=self.filters.max_ovr,
                min_pot=self.filters.min_pot,
                max_pot=self.filters.max_pot,
                min_age=self.filters.min_age,
                max_age=self.filters.max_age,
                sort=self.filters.sort,
            )
            self.add_item(discord.ui.Button(label="Open SoFIFA", url=site_url, style=discord.ButtonStyle.link, row=3))

        # Inspect player dropdown for current page
        if self.rows:
            opts = [
                discord.SelectOption(
                    label=f"[{p.get('overall_rating', 0)}] {p.get('name', 'Player')}"[:100],
                    value=str(p["id"]),
                    description=f"{p.get('primary_pos', '?')} • {p.get('team', 'Free Agent')}"[:100],
                )
                for p in self.rows[:10]
            ]
            self.inspect_select = discord.ui.Select(
                placeholder="Inspect a player from this page…",
                options=opts,
                row=4,
            )
            self.inspect_select.callback = self._on_inspect
            self.add_item(self.inspect_select)

    async def load(self) -> discord.Embed:
        """Query the DB with current filters and sync UI components."""
        rows, total = await self.db.filter_sofifa_players(
            query=self.filters.query,
            gender=self.filters.gender,
            position=self.filters.position,
            min_ovr=self.filters.min_ovr,
            max_ovr=self.filters.max_ovr,
            min_pot=self.filters.min_pot,
            max_pot=self.filters.max_pot,
            min_age=self.filters.min_age,
            max_age=self.filters.max_age,
            nationality=self.filters.nationality,
            team=self.filters.team,
            sort=self.filters.sort,
            limit=PAGE_SIZE,
            offset=self.filters.page * PAGE_SIZE,
        )
        self.rows = rows
        self.total = total
        self.viewing_player = None
        self._rebuild_items()
        return build_results_embed(rows, total, self.filters)

    async def refresh(self, interaction: discord.Interaction) -> None:
        embed = await self.load()
        await interaction.edit_original_response(embed=embed, view=self)
