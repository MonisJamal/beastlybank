"""
Interactive /club Hub View (Overview • Squad • Finance • Branding).
Strictly club/squad/treasury focused — no league fixtures.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import discord

from config import COLOR_PITCH_GREEN, CURRENCIES
from utils.checks import is_banker_or_admin
from utils.embeds import (
    club_info_embed,
    club_payroll_embed,
    create_beastly_embed,
    error_embed,
)
from utils.lineup_image import get_preset_choices, resolve_club_preset
from utils.lineup_views import build_lineup_payload


def _can_edit_branding(user: discord.Member | discord.User, club: Dict[str, Any]) -> bool:
    return club.get("owner_id") == user.id or is_banker_or_admin(user)


def _branding_embed(club: Dict[str, Any]) -> discord.Embed:
    """Clean editorial branding overview embed."""
    tag = club.get("tag") or "FC"
    name = club.get("name") or "Club"
    pri = club.get("kit_primary") or "Preset / Default"
    sec = club.get("kit_secondary") or "Preset / Default"
    s1 = club.get("slogan_1") or "—"
    s2 = club.get("slogan_2") or "—"
    chant = club.get("chant") or "—"

    embed = create_beastly_embed(
        title=f"Club Branding • [{tag}] {name}",
        description="Customize how your club looks on `/lineup` and `/player info` cards.",
        color=COLOR_PITCH_GREEN,
    )
    embed.add_field(name="Primary Kit", value=f"`{pri}`", inline=True)
    embed.add_field(name="Secondary Kit", value=f"`{sec}`", inline=True)
    embed.add_field(name="Logo URL", value=club.get("logo_url") or "—", inline=True)
    embed.add_field(name="Slogan 1", value=s1, inline=True)
    embed.add_field(name="Slogan 2", value=s2, inline=True)
    embed.add_field(name="Chant", value=chant, inline=False)
    return embed


class EditBrandingModal(discord.ui.Modal, title="Edit Club Branding"):
    """Modal for editing custom club colors, slogans, and chant."""

    def __init__(self, hub: "ClubHubView"):
        super().__init__()
        self.hub = hub
        club = hub.club_data

        self.kit_primary = discord.ui.TextInput(
            label="Primary Kit Hex (e.g. #DA291C)",
            default=club.get("kit_primary") or "",
            required=False,
            max_length=16,
        )
        self.kit_secondary = discord.ui.TextInput(
            label="Secondary Kit Hex (e.g. #FFFFFF)",
            default=club.get("kit_secondary") or "",
            required=False,
            max_length=16,
        )
        self.slogan_1 = discord.ui.TextInput(
            label="Slogan Line 1",
            default=club.get("slogan_1") or "",
            required=False,
            max_length=60,
        )
        self.slogan_2 = discord.ui.TextInput(
            label="Slogan Line 2",
            default=club.get("slogan_2") or "",
            required=False,
            max_length=60,
        )
        self.chant = discord.ui.TextInput(
            label="Bottom Chant",
            default=club.get("chant") or "",
            required=False,
            max_length=100,
        )
        for item in (self.kit_primary, self.kit_secondary, self.slogan_1, self.slogan_2, self.chant):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        kwargs: Dict[str, Any] = {}
        for key, field in (
            ("kit_primary", self.kit_primary.value.strip()),
            ("kit_secondary", self.kit_secondary.value.strip()),
            ("slogan_1", self.slogan_1.value.strip()),
            ("slogan_2", self.slogan_2.value.strip()),
            ("chant", self.chant.value.strip()),
        ):
            if field:
                if key.startswith("kit_") and not field.startswith("#"):
                    field = f"#{field}"
                kwargs[key] = field

        if not kwargs:
            await interaction.followup.send(
                embed=error_embed("Nothing Updated", "Fill in at least one branding field."),
                ephemeral=True,
            )
            return

        ok, msg, updated = await self.hub.db.set_club_branding(
            guild_id=interaction.guild_id,
            club_query=self.hub.club_data["id"],
            default_owner_id=interaction.user.id,
            **kwargs,
        )
        if not ok:
            await interaction.followup.send(embed=error_embed("Branding Error", msg), ephemeral=True)
            return

        self.hub.club_data = updated
        self.hub.active_tab = "branding"
        self.hub._sync_components()
        await interaction.edit_original_response(
            embed=_branding_embed(updated),
            attachments=[],
            view=self.hub,
        )


class ClubHubView(discord.ui.View):
    """Tabbed interactive /club info dashboard (no league fixtures)."""

    def __init__(
        self,
        bot: Any,
        club_data: Dict[str, Any],
        club_role: Optional[discord.Role] = None,
        owner_name: Optional[str] = None,
        members: Optional[List[Dict[str, Any]]] = None,
        member_names: Optional[Dict[int, str]] = None,
        active_tab: str = "overview",
    ):
        super().__init__(timeout=300)
        self.bot = bot
        self.db = bot.db
        self.club_data = club_data
        self.club_role = club_role
        self.owner_name = owner_name
        self.members = members or []
        self.member_names = member_names or {}
        self.active_tab = active_tab

        # Branding-only controls (added dynamically when on Branding tab)
        self.preset_select = discord.ui.Select(
            placeholder="Apply world club branding preset…",
            options=[discord.SelectOption(label=name, value=name) for name in get_preset_choices()[:25]],
            row=2,
        )
        self.preset_select.callback = self._on_preset_select

        self.edit_branding_btn = discord.ui.Button(
            label="Edit Branding",
            style=discord.ButtonStyle.success,
            row=1,
        )
        self.edit_branding_btn.callback = self._on_edit_branding

        self._sync_components()

    def _sync_components(self) -> None:
        tab_ids = {
            "club_tab_overview": "overview",
            "club_tab_squad": "squad",
            "club_tab_finance": "finance",
            "club_tab_branding": "branding",
        }
        for child in self.children:
            if isinstance(child, discord.ui.Button) and child.custom_id in tab_ids:
                child.style = (
                    discord.ButtonStyle.primary
                    if tab_ids[child.custom_id] == self.active_tab
                    else discord.ButtonStyle.secondary
                )

        # Show branding controls only while on the Branding tab
        if self.active_tab == "branding":
            if self.edit_branding_btn not in self.children:
                self.add_item(self.edit_branding_btn)
            if self.preset_select not in self.children:
                self.add_item(self.preset_select)
        else:
            if self.edit_branding_btn in self.children:
                self.remove_item(self.edit_branding_btn)
            if self.preset_select in self.children:
                self.remove_item(self.preset_select)

    async def _render_overview(self, guild: Optional[discord.Guild]) -> Dict[str, Any]:
        fresh = await self.db.get_club_by_name(guild.id, self.club_data["name"]) if guild else None
        if fresh and fresh.get("id") == self.club_data["id"]:
            self.club_data = fresh
        self.members = await self.db.get_club_members(self.club_data["id"])
        embed = club_info_embed(
            self.club_data,
            self.members,
            owner_name=self.owner_name,
            member_names=self.member_names,
        )
        return {"embed": embed, "attachments": []}

    async def _render_squad(self, guild: Optional[discord.Guild]) -> Dict[str, Any]:
        if not guild:
            return {"embed": error_embed("Unavailable", "Guild context missing."), "attachments": []}
        ok, msg, data = await self.db.get_club_lineup(guild.id, self.club_data["id"])
        if not ok:
            return {"embed": error_embed("Lineup Unavailable", msg), "attachments": []}
        self.club_data = data["club"]
        return await build_lineup_payload(guild, data, mode="image", club_role=self.club_role)

    async def _render_finance(self, guild: Optional[discord.Guild]) -> Dict[str, Any]:
        if not guild:
            return {"embed": error_embed("Unavailable", "Guild context missing."), "attachments": []}
        ok, msg, payroll = await self.db.get_club_payroll(guild.id, self.club_data["id"])
        if ok and payroll:
            embed = club_payroll_embed(payroll)
        else:
            embed = create_beastly_embed(
                title=f"Finance • [{self.club_data.get('tag', 'FC')}] {self.club_data.get('name', 'Club')}",
                description=msg or "Treasury summary.",
                color=COLOR_PITCH_GREEN,
            )

        txs = await self.db.get_club_transactions(self.club_data["id"], guild.id, limit=5)
        if txs:
            lines = []
            for t in txs:
                curr = CURRENCIES.get(t["currency"], {})
                emoji = curr.get("emoji", "")
                tx_type = str(t["tx_type"]).replace("_", " ").title()
                memo = t.get("reason") or "No memo"
                lines.append(f"• **{tx_type}** {emoji} `{t['amount']:,}` — *{memo}*")
            embed.add_field(name="Recent Activity", value="\n".join(lines)[:1024], inline=False)
        return {"embed": embed, "attachments": []}

    async def _switch_tab(self, interaction: discord.Interaction, tab: str) -> None:
        await interaction.response.defer()
        self.active_tab = tab
        self._sync_components()

        if tab == "overview":
            payload = await self._render_overview(interaction.guild)
        elif tab == "squad":
            payload = await self._render_squad(interaction.guild)
        elif tab == "finance":
            payload = await self._render_finance(interaction.guild)
        else:
            ok, _, lineup = await self.db.get_club_lineup(interaction.guild_id, self.club_data["id"])
            if ok and lineup.get("club"):
                self.club_data = lineup["club"]
            payload = {"embed": _branding_embed(self.club_data), "attachments": []}

        await interaction.edit_original_response(
            embed=payload["embed"],
            attachments=payload["attachments"],
            view=self,
        )

    @discord.ui.button(label="Overview", custom_id="club_tab_overview", style=discord.ButtonStyle.primary, row=0)
    async def overview_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._switch_tab(interaction, "overview")

    @discord.ui.button(label="Squad", custom_id="club_tab_squad", style=discord.ButtonStyle.secondary, row=0)
    async def squad_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._switch_tab(interaction, "squad")

    @discord.ui.button(label="Finance", custom_id="club_tab_finance", style=discord.ButtonStyle.secondary, row=0)
    async def finance_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._switch_tab(interaction, "finance")

    @discord.ui.button(label="Branding", custom_id="club_tab_branding", style=discord.ButtonStyle.secondary, row=0)
    async def branding_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._switch_tab(interaction, "branding")

    async def _on_edit_branding(self, interaction: discord.Interaction):
        if not _can_edit_branding(interaction.user, self.club_data):
            await interaction.response.send_message(
                embed=error_embed("Permission Denied", "Only the club owner or server admins can edit club branding."),
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(EditBrandingModal(self))

    async def _on_preset_select(self, interaction: discord.Interaction):
        if not _can_edit_branding(interaction.user, self.club_data):
            await interaction.response.send_message(
                embed=error_embed("Permission Denied", "Only the club owner or server admins can apply presets."),
                ephemeral=True,
            )
            return

        chosen = self.preset_select.values[0]
        preset = resolve_club_preset(chosen)
        if not preset:
            await interaction.response.send_message(
                embed=error_embed("Preset Not Found", f"Could not load preset **{chosen}**."),
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        ok, msg, updated = await self.db.set_club_branding(
            guild_id=interaction.guild_id,
            club_query=self.club_data["id"],
            kit_primary=preset.get("primary"),
            kit_secondary=preset.get("secondary"),
            slogan_1=preset.get("slogan_1"),
            slogan_2=preset.get("slogan_2"),
            chant=preset.get("chant"),
            default_owner_id=interaction.user.id,
        )
        if not ok:
            await interaction.followup.send(embed=error_embed("Preset Error", msg), ephemeral=True)
            return

        self.club_data = updated
        self.active_tab = "branding"
        self._sync_components()
        await interaction.edit_original_response(
            embed=_branding_embed(updated),
            attachments=[],
            view=self,
        )
