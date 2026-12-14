"""Bot wiring and entrypoint."""

from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands, tasks

from .catalog import Catalog
from .config import settings
from .db import Database
from .presence import build_activity
from .providers.google_books import GoogleBooksProvider
from .providers.hardcover import HardcoverProvider
from .repos import bot_status, cache
from .ui.views import (
    FinishedButton,
    RatingSelect,
    ReadingButton,
    ResultPicker,
    ShelfPageButton,
    UnreadButton,
    WantToReadButton,
)

log = logging.getLogger(__name__)

EXTENSIONS = ("src.commands.book", "src.commands.admin")


class BookBot(commands.Bot):
    def __init__(self) -> None:
        # Slash commands only: no message content, no member list. Keeping
        # intents minimal also keeps the bot verification-free as it grows
        # past 75 servers.
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)

        self.db = Database(settings.db_path)
        self.provider = HardcoverProvider(
            settings.hardcover_token,
            rate_per_minute=settings.rate_limit_per_minute,
            burst=settings.rate_limit_burst,
        )
        google_key = settings.google_books_api_key.strip()
        self.google_books = GoogleBooksProvider(google_key) if google_key else None
        self.catalog = Catalog(self.db, self.provider, self.google_books)

    async def setup_hook(self) -> None:
        await self.db.connect()

        # Sent with every gateway identify, so the saved status comes back
        # after restarts and reconnects. Nothing saved means no status.
        saved = await bot_status.get(self.db.conn)
        self.activity = build_activity(saved) if saved else None

        # Registered globally so components on old messages keep working
        # across restarts.
        for item in (
            WantToReadButton,
            ReadingButton,
            FinishedButton,
            UnreadButton,
            RatingSelect,
            ResultPicker,
            ShelfPageButton,
        ):
            self.add_dynamic_items(item)

        for extension in EXTENSIONS:
            await self.load_extension(extension)

        if settings.dev_guild_id:
            guild = discord.Object(id=settings.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("synced %d commands to dev guild %s", len(synced), guild.id)
        else:
            synced = await self.tree.sync()
            log.info("synced %d commands globally", len(synced))

        # The owner-only commands live only in the admin guild. When it is
        # also the dev guild, the sync above already covered it.
        admin_guild_id = settings.admin_guild_id
        if admin_guild_id and admin_guild_id != settings.dev_guild_id:
            guild = discord.Object(id=admin_guild_id)
            synced = await self.tree.sync(guild=guild)
            log.info("synced %d commands to admin guild %s", len(synced), guild.id)

        self.prune_cache.start()

    async def apply_activity(self, activity: discord.BaseActivity | None) -> None:
        """Show an activity now and keep it for future reconnects."""
        self.activity = activity
        await self.change_presence(activity=activity)

    async def on_ready(self) -> None:
        log.info("connected as %s in %d guilds", self.user, len(self.guilds))

    async def close(self) -> None:
        self.prune_cache.cancel()
        await super().close()
        await self.provider.aclose()
        if self.google_books is not None:
            await self.google_books.aclose()
        await self.db.close()

    @tasks.loop(hours=24)
    async def prune_cache(self) -> None:
        async with self.db.transaction() as conn:
            removed = await cache.purge_expired(conn)
        if removed:
            log.info("pruned %d expired cache rows", removed)

    @prune_cache.before_loop
    async def _before_prune(self) -> None:
        await self.wait_until_ready()


def configure_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    # discord.py's gateway chatter is noisy at INFO.
    logging.getLogger("discord").setLevel(logging.WARNING)
    # Do not log upstream request URLs, which can contain credentials.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


async def main() -> None:
    configure_logging()
    bot = BookBot()
    async with bot:
        await bot.start(settings.discord_token)


def run() -> None:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
