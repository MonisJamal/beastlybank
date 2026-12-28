"""
Interactive Discord UI Views for /lineup and /player info.
Keeps lineup management effortless (formation dropdown, live swap/sub picker,
card/text toggle, refresh) — strictly club/squad focused with no league fixtures.
"""
from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Tuple

import discord

from config import DEFAULT_FORMATION, SUPPORTED_FORMATIONS
from utils.embeds import club_lineup_embed, error_embed, success_embed
from utils.lineup_image import generate_lineup_image

# Discord limits Select menus to 25 options; list the most popular EA FC formations first
POPULAR_FORMATIONS: List[str] = [
    "4-3-3 Attack",
    "4-3-3 Holding",
    "4-3-3 Balanced",
    "4-3-3 Defend",
    "4-3-3 False 9",
    "4-2-3-1 Narrow",
    "4-2-3-1 Wide",
    "4-2-1-3",
    "4-4-2 Flat",
    "4-4-2 Holding",
    "4-1-2-1-2 Narrow",
    "4-1-2-1-2 Wide",
    "4-2-2-2",
    "4-2-4",
    "4-3-2-1",
    "4-3-1-2",
    "4-1-4-1",
    "4-5-1 Flat",
    "3-4-2-1",
    "3-4-1-2",
    "3-5-2",
    "3-4-3 Diamond",
    "5-3-2",
    "5-2-1-2",
    "5-2-3",
]


async def build_lineup_payload(
    guild: Optional[discord.Guild],
    data: Dict[str, Any],
    mode: str = "image",
    club_role: Optional[discord.Role] = None,
) -> Dict[str, Any]:
    """Build either the PNG lineup card kwargs or the text embed kwargs."""
    club_info = data["club"]
    formation = data["formation"]
    starting_players = data["starting"]
    bench_players = data.get("bench") or []
    reserves = data.get("reserves") or []

    if mode != "image":
        embed = club_lineup_embed(
            club=club_info,
            formation=formation,
            starting_players=starting_players,
            bench_players=bench_players,
            reserves=reserves,
        )
        return {"embed": embed, "attachments": []}

    manager_name = "Club Manager"
    manager_avatar_bytes = None
    owner_id = club_info.get("owner_id")
    if owner_id and guild:
        member = guild.get_member(owner_id)
        if member:
            manager_name = member.display_name
            try:
                manager_avatar_bytes = await member.display_avatar.read()
            except Exception:
                pass

    role_color = None
    if club_role and hasattr(club_role, "color") and club_role.color.value != 0:
        role_color = f"#{club_role.color.value:06x}"
    elif club_info.get("role_id") and guild:
        guild_role = guild.get_role(club_info["role_id"])
        if guild_role and guild_role.color.value != 0:
            role_color = f"#{guild_role.color.value:06x}"

    custom_branding = {
        "kit_primary": club_info.get("kit_primary"),
        "kit_secondary": club_info.get("kit_secondary"),
        "slogan_1": club_info.get("slogan_1"),
        "slogan_2": club_info.get("slogan_2"),
        "chant": club_info.get("chant"),
        "logo_url": club_info.get("logo_url"),
    }
    team_name = f"[{club_info['tag']}] {club_info['name']}" if club_info.get("tag") else club_info.get("name", "Beastly FC")

    buf: io.BytesIO = generate_lineup_image(
        team_name=team_name,
        manager_name=manager_name,
        formation_name=formation,
        starting_players=starting_players,
        bench_players=bench_players,
        reserves=reserves,
        role_color=role_color,
        custom_branding=custom_branding,
        manager_avatar_bytes=manager_avatar_bytes,
    )
    return {"embed": None, "attachments": [discord.File(fp=buf, filename="lineup.png")]}


def _player_option_list(data: Dict[str, Any]) -> List[discord.SelectOption]:
    """Build up to 25 labeled Select options ordered Starting XI -> Bench -> Reserves."""
    options: List[discord.SelectOption] = []
    groups = [
        ("XI", data.get("starting") or []),
        ("SUB", data.get("bench") or []),
        ("RES", data.get("reserves") or []),
    ]
    for tag, players in groups:
        for p in players:
            if len(options) >= 25:
                break
            name = str(p.get("player_name") or "Player").strip()
            pos = str(p.get("position") or "?").upper()
            rat = p.get("rating")
            desc = f"{pos} • {rat} OVR" if rat else pos
            options.append(
                discord.SelectOption(
                    label=f"[{tag}] {name}"[:100],
                    value=name[:100],
                    description=desc[:100],
                )
            )
    return options


class SwapPlayersView(discord.ui.View):
    """Ephemeral 2-dropdown swap/substitution flow that updates the parent lineup message."""

    def __init__(
        self,
        hub: "LineupHubView",
        data: Dict[str, Any],
        parent_message: Optional[discord.Message],
    ):
        super().__init__(timeout=120)
        self.hub = hub
        self.parent_message = parent_message
        self.player1: Optional[str] = None
        self.player2: Optional[str] = None

        opts = _player_option_list(data)
        self.select1 = discord.ui.Select(
            placeholder="Pick Player 1 (Starter / Sub / Res)…",
            options=opts,
            row=0,
        )
        self.select1.callback = self._on_select1
        self.add_item(self.select1)

        self.select2 = discord.ui.Select(
            placeholder="Pick Player 2 to swap with…",
            options=[discord.SelectOption(label=o.label, value=o.value, description=o.description) for o in opts],
            row=1,
        )
        self.select2.callback = self._on_select2
        self.add_item(self.select2)

    async def _on_select1(self, interaction: discord.Interaction):
        self.player1 = self.select1.values[0]
        await interaction.response.defer()

    async def _on_select2(self, interaction: discord.Interaction):
        self.player2 = self.select2.values[0]
        await interaction.response.defer()

    @discord.ui.button(label="Confirm Swap", style=discord.ButtonStyle.success, row=2)
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.player1 or not self.player2:
            await interaction.response.send_message(
                embed=error_embed("Select Two Players", "Pick both **Player 1** and **Player 2** first."),
                ephemeral=True,
            )
            return
        if self.player1 == self.player2:
            await interaction.response.send_message(
                embed=error_embed("Same Player Selected", "Choose two different players to swap."),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        club_id = self.hub.club_data["id"]
        ok, msg = await self.hub.db.swap_club_players(
            interaction.guild_id,
            club_id,
            self.player1,
            self.player2,
        )
        if not ok:
            await interaction.edit_original_response(embed=error_embed("Swap Failed", msg), view=None)
            return

        await self.hub.refresh_parent_message(interaction.guild, self.parent_message)
        await interaction.edit_original_response(embed=success_embed("Lineup Updated", msg), view=None)


class LineupHubView(discord.ui.View):
    """Interactive controls attached directly under /lineup and /lineupcard."""

    def __init__(
        self,
        db: Any,
        club_data: Dict[str, Any],
        current_formation: str,
        mode: str = "image",
        club_role: Optional[discord.Role] = None,
        perm_checker: Optional[Any] = None,
    ):
        super().__init__(timeout=300)
        self.db = db
        self.club_data = club_data
        self.current_formation = current_formation or DEFAULT_FORMATION
        self.mode = mode
        self.club_role = club_role
        self.perm_checker = perm_checker

        # Row 0: Formation dropdown (keep current formation visible even if outside top 25)
        formations = list(POPULAR_FORMATIONS)
        if self.current_formation in SUPPORTED_FORMATIONS and self.current_formation not in formations:
            formations[-1] = self.current_formation

        self.formation_select = discord.ui.Select(
            placeholder=f"Formation: {self.current_formation}",
            options=[
                discord.SelectOption(
                    label=f,
                    value=f,
                    default=(f == self.current_formation),
                )
                for f in formations
            ],
            row=0,
        )
        self.formation_select.callback = self._on_formation_change
        self.add_item(self.formation_select)

        self._sync_toggle_label()

    def _sync_toggle_label(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button) and child.custom_id == "lineup_toggle_mode":
                child.label = "Text View" if self.mode == "image" else "Card View"

    def _update_formation_defaults(self, new_formation: str) -> None:
        self.current_formation = new_formation
        self.formation_select.placeholder = f"Formation: {new_formation}"
        for opt in self.formation_select.options:
            opt.default = (opt.value == new_formation)

    async def refresh_parent_message(
        self,
        guild: Optional[discord.Guild],
        message: Optional[discord.Message],
    ) -> None:
        """Re-fetch club lineup and edit the original lineup message in place."""
        if not message or not guild:
            return
        ok, _, fresh = await self.db.get_club_lineup(guild.id, self.club_data["id"])
        if not ok:
            return
        self.club_data = fresh["club"]
        self._update_formation_defaults(fresh["formation"])
        self._sync_toggle_label()
        payload = await build_lineup_payload(guild, fresh, mode=self.mode, club_role=self.club_role)
        await message.edit(embed=payload["embed"], attachments=payload["attachments"], view=self)

    async def _check_perm(self, interaction: discord.Interaction) -> Tuple[bool, str]:
        if self.perm_checker is None:
            return (False, "Squad permissions unavailable.")
        return await self.perm_checker(self.db, interaction.guild_id, interaction.user, self.club_data)

    async def _on_formation_change(self, interaction: discord.Interaction):
        chosen = self.formation_select.values[0]
        has_perm, perm_msg = await self._check_perm(interaction)
        if not has_perm:
            await interaction.response.send_message(embed=error_embed("Permission Denied", perm_msg), ephemeral=True)
            return

        await interaction.response.defer()
        ok, msg = await self.db.set_club_formation(interaction.guild_id, self.club_data["id"], chosen)
        if not ok:
            await interaction.followup.send(embed=error_embed("Formation Error", msg), ephemeral=True)
            return

        l_ok, _, fresh = await self.db.get_club_lineup(interaction.guild_id, self.club_data["id"])
        if not l_ok:
            return
        self.club_data = fresh["club"]
        self._update_formation_defaults(fresh["formation"])
        payload = await build_lineup_payload(interaction.guild, fresh, mode=self.mode, club_role=self.club_role)
        await interaction.edit_original_response(embed=payload["embed"], attachments=payload["attachments"], view=self)

    @discord.ui.button(label="Swap / Sub", style=discord.ButtonStyle.primary, row=1)
    async def swap_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        has_perm, perm_msg = await self._check_perm(interaction)
        if not has_perm:
            await interaction.response.send_message(embed=error_embed("Permission Denied", perm_msg), ephemeral=True)
            return

        ok, msg, fresh = await self.db.get_club_lineup(interaction.guild_id, self.club_data["id"])
        if not ok:
            await interaction.response.send_message(embed=error_embed("Lineup Unavailable", msg), ephemeral=True)
            return

        total = len(fresh.get("starting") or []) + len(fresh.get("bench") or []) + len(fresh.get("reserves") or [])
        if total < 2:
            await interaction.response.send_message(
                embed=error_embed("Not Enough Players", "Add at least 2 players to swap."),
                ephemeral=True,
            )
            return

        swap_view = SwapPlayersView(hub=self, data=fresh, parent_message=interaction.message)
        await interaction.response.send_message(
            "Select two players to swap or substitute (updates the card above live):",
            view=swap_view,
            ephemeral=True,
        )

    @discord.ui.button(label="Text View", style=discord.ButtonStyle.secondary, custom_id="lineup_toggle_mode", row=1)
    async def toggle_mode_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        self.mode = "embed" if self.mode == "image" else "image"
        self._sync_toggle_label()
        ok, _, fresh = await self.db.get_club_lineup(interaction.guild_id, self.club_data["id"])
        if not ok:
            return
        self.club_data = fresh["club"]
        self._update_formation_defaults(fresh["formation"])
        payload = await build_lineup_payload(interaction.guild, fresh, mode=self.mode, club_role=self.club_role)
        await interaction.edit_original_response(embed=payload["embed"], attachments=payload["attachments"], view=self)

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.secondary, row=1)
    async def refresh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        ok, _, fresh = await self.db.get_club_lineup(interaction.guild_id, self.club_data["id"])
        if not ok:
            return
        self.club_data = fresh["club"]
        self._update_formation_defaults(fresh["formation"])
        self._sync_toggle_label()
        payload = await build_lineup_payload(interaction.guild, fresh, mode=self.mode, club_role=self.club_role)
        await interaction.edit_original_response(embed=payload["embed"], attachments=payload["attachments"], view=self)
