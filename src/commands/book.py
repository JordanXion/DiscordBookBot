"""Slash commands: /book, /shelf, /reading."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from ..providers.base import Book, ProviderError, RateLimited
from ..repos import user_books as ub_repo
from ..ui.embeds import book_embed, reading_board_embed, shelf_embed, truncate
from ..ui.views import build_book_view, build_shelf_view, resolve_user, shelf_header

if TYPE_CHECKING:
    from ..bot import BookBot

log = logging.getLogger(__name__)

SEARCH_LIMIT = 5

# A raw ID or a pasted mention like <@123> or <@!123>.
_USER_ID = re.compile(r"<@!?(\d{17,20})>|(\d{17,20})")


def parse_user_id(text: str) -> int | None:
    """Parse a Discord user ID typed into a slash-command option."""
    match = _USER_ID.fullmatch(text.strip())
    if match is None:
        return None
    return int(match[1] or match[2])


def _option_for(book: Book) -> discord.SelectOption:
    detail = book.author_line
    if book.release_year:
        detail += f" · {book.release_year}"
    return discord.SelectOption(
        label=truncate(book.title, 95),
        value=book.lookup_key,
        description=truncate(detail, 95),
    )


class BookCog(commands.Cog):
    def __init__(self, bot: BookBot) -> None:
        self.bot = bot

    @app_commands.command(name="book", description="Look up a book by title or ISBN")
    @app_commands.describe(query="Title, author, or an ISBN-10/13")
    @app_commands.guild_only()
    async def book(self, interaction: discord.Interaction, query: str) -> None:
        await interaction.response.defer()

        try:
            results = await self.bot.catalog.lookup(query, limit=SEARCH_LIMIT)
        except RateLimited:
            await interaction.followup.send(
                "The book service is rate limiting us right now — try again in a minute.",
                ephemeral=True,
            )
            return
        except ProviderError as exc:
            log.warning("lookup failed for %r: %s", query, exc)
            await interaction.followup.send(
                "Couldn't reach the book service just now. Try again shortly.",
                ephemeral=True,
            )
            return

        if not results:
            await interaction.followup.send(
                f"No books found for **{truncate(query, 100)}**.", ephemeral=True
            )
            return

        # Hardcover search hits are thin; Google search already returns volume metadata.
        top = detailed = results[0]
        if top.source_provider == self.bot.catalog.provider.name:
            try:
                detailed = await self.bot.catalog.detail(top.lookup_key) or top
            except ProviderError:
                pass

        book_id = await self.bot.catalog.store(detailed)
        stats = await ub_repo.stats_for_book(
            self.bot.db.conn,
            interaction.guild_id or 0,
            book_id,
            exclude_user=interaction.user.id,
        )

        alternatives = [_option_for(b) for b in results] if len(results) > 1 else None
        view = build_book_view(
            book_id, interaction.user.id, alternatives, top.lookup_key
        )
        await interaction.followup.send(
            embed=book_embed(detailed, stats=stats), view=view
        )

    @app_commands.command(name="shelf", description="Show what someone has logged here")
    @app_commands.describe(
        member="Whose shelf to show (defaults to you)",
        user_id="Or a user ID, for someone who isn't in this server",
    )
    @app_commands.guild_only()
    async def shelf(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
        user_id: str | None = None,
    ) -> None:
        guild_id = interaction.guild_id or 0
        target: discord.abc.User | None
        if user_id is not None:
            if member is not None:
                await interaction.response.send_message(
                    "Pick a member or a user ID, not both.", ephemeral=True
                )
                return
            parsed = parse_user_id(user_id)
            if parsed is None:
                await interaction.response.send_message(
                    f"`{truncate(user_id, 40)}` isn't a Discord user ID. "
                    "IDs are 17 to 20 digits, like `346674806550298625`.",
                    ephemeral=True,
                )
                return
            target_id = parsed
            target = await resolve_user(interaction, target_id)
        else:
            target = member or interaction.user
            target_id = target.id

        page = await ub_repo.shelf_page(self.bot.db.conn, guild_id, target_id)
        if target is None and not page.total:
            await interaction.response.send_message(
                f"Couldn't find a Discord user with ID `{target_id}`, and nothing "
                "is logged for that ID here.",
                ephemeral=True,
            )
            return

        name, avatar = shelf_header(target, target_id)
        view = build_shelf_view(target_id, page.page, page.pages)
        await interaction.response.send_message(
            embed=shelf_embed(name, avatar, page),
            view=view or discord.utils.MISSING,
        )

    @app_commands.command(
        name="reading", description="What everyone here is reading right now"
    )
    @app_commands.guild_only()
    async def reading(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None
        entries = await ub_repo.currently_reading(
            self.bot.db.conn, interaction.guild.id
        )
        await interaction.response.send_message(
            embed=reading_board_embed(interaction.guild, entries)
        )


async def setup(bot: BookBot) -> None:
    await bot.add_cog(BookCog(bot))
