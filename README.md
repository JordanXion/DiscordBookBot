# Discord Book Bot

A Discord bot for finding books and sharing what your server is reading.

## Highlights

- Searches by title, author, ISBN-10, or ISBN-13
- Shows covers, descriptions, publication details, ISBNs, ratings, tags, and external links
- Tracks Want to read, Reading, and Finished shelves per server, with paged `/shelf` views
- `/shelf` takes a member or a user ID, so you can see the shelf of someone who has left the server
- Supports half-star ratings and reading activity announcements
- Shows who else in the server wants to read, is reading, or has finished a book
- Uses persistent Discord components, so book-card actions survive restarts

## Stack

Python 3.12, discord.py, httpx, aiosqlite, and Pydantic Settings.

Hardcover is the primary catalog. When it returns no match for a title, author, or ISBN, the bot searches Google Books if `GOOGLE_BOOKS_API_KEY` is set. Hardcover outages do not trigger fallback. Google responses are cached in SQLite the same way Hardcover responses are, under their own cache keys; failed requests are never cached.

Set `GOOGLE_BOOKS_API_KEY` in the gitignored `.env` for local use or in `/etc/discord-book-bot.env` for the GCP systemd service. Restrict the key to the Books API in Google Cloud. No separate feature flag is needed.

## Bot status

`/status set` and `/status clear` change the status the bot shows in every server. Only the application's owners (the Developer Portal owner, or team admins and developers) can use them. The status types are Custom, Playing, Watching, Listening, Competing, and Streaming; Streaming also needs a Twitch or YouTube URL.

These commands are registered only in the private guild named by `ADMIN_GUILD_ID`, so nobody else sees them. Leave it blank and they are not registered at all. `DEV_GUILD_ID` is separate and unchanged. The status is saved in SQLite and restored on every start and reconnect; with nothing saved, the bot shows no status.

## Tests and deploys

Run `python -m pytest` and `ruff check .` for local checks without connecting to Discord. Pushing to `main` runs both on Python 3.12 and 3.13, then deploys to the live VM and restarts the service only if they pass.
