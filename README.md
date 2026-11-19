# Discord Book Bot

A Discord bot for finding books and sharing what your server is reading.

## Highlights

- Searches by title, author, ISBN-10, or ISBN-13
- Shows covers, descriptions, publication details, ISBNs, ratings, tags, and external links
- Tracks Want to read, Reading, and Finished shelves per server
- Supports half-star ratings and reading activity announcements
- Shows who else in the server wants to read, is reading, or has finished a book
- Uses persistent Discord components, so book-card actions survive restarts

## Stack

Python 3.12, discord.py, httpx, aiosqlite, and Pydantic Settings.

Hardcover is the primary catalog. When it returns no match for a title, author, or ISBN, the bot searches Google Books if `GOOGLE_BOOKS_API_KEY` is set. Hardcover outages do not trigger fallback. Google responses are not added to the lookup cache; books shown on cards still use the existing SQLite book records so shelf actions work across restarts.

Set `GOOGLE_BOOKS_API_KEY` in the gitignored `.env` for local use or in `/etc/discord-book-bot.env` for the GCP systemd service. Restrict the key to the Books API in Google Cloud. No separate feature flag is needed.

Run `python -m pytest` for local tests without connecting to Discord. Pushing to `main` deploys to the live VM and restarts the service.
