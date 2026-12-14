"""Owner-only commands, registered only in the private admin guild."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from ..config import settings
from ..presence import KINDS, TEXT_LIMIT, StatusError, build_activity, validate
from ..repos import bot_status

if TYPE_CHECKING:
    from ..bot import BookBot

log = logging.getLogger(__name__)

KIND_CHOICES = [app_commands.Choice(name=kind.title(), value=kind) for kind in KINDS]


class AdminCog(commands.Cog):
    status = app_commands.Group(
        name="status", description="Change the bot's status (bot owners only)"
    )

    def __init__(self, bot: BookBot) -> None:
        self.bot = bot

    async def _owner_only(self, interaction: discord.Interaction) -> bool:
        if await self.bot.is_owner(interaction.user):
            return True
        await interaction.response.send_message(
            "Only the bot's owners can change its status.", ephemeral=True
        )
        return False

    @status.command(name="set", description="Set the status shown in every server")
    @app_commands.rename(kind="type")
    @app_commands.describe(
        kind="What kind of status to show",
        text="The status text",
        url="Twitch or YouTube link, used only for Streaming",
    )
    @app_commands.choices(kind=KIND_CHOICES)
    async def status_set(
        self,
        interaction: discord.Interaction,
        kind: app_commands.Choice[str],
        text: app_commands.Range[str, 1, TEXT_LIMIT],
        url: str | None = None,
    ) -> None:
        if not await self._owner_only(interaction):
            return
        try:
            saved = validate(kind.value, text, url)
        except StatusError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return

        async with self.bot.db.transaction() as conn:
            await bot_status.save(conn, saved)
        await self.bot.apply_activity(build_activity(saved))
        log.info("status set by %s: %s", interaction.user.id, saved.kind)

        shown = discord.utils.escape_markdown(saved.text)
        message = f"Status set: {kind.name} **{shown}**"
        if url and saved.url is None:
            message += "\nThe URL was ignored because it only applies to Streaming."
        await interaction.response.send_message(message, ephemeral=True)

    @status.command(name="clear", description="Remove the bot's status")
    async def status_clear(self, interaction: discord.Interaction) -> None:
        if not await self._owner_only(interaction):
            return
        async with self.bot.db.transaction() as conn:
            await bot_status.clear(conn)
        await self.bot.apply_activity(None)
        log.info("status cleared by %s", interaction.user.id)
        await interaction.response.send_message("Status cleared.", ephemeral=True)


async def setup(bot: BookBot) -> None:
    if settings.admin_guild_id is None:
        return
    await bot.add_cog(
        AdminCog(bot), guilds=[discord.Object(id=settings.admin_guild_id)]
    )
