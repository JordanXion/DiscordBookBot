"""Google Books metadata fallback."""

from __future__ import annotations

import re
from urllib.parse import quote

import httpx
from discord.utils import escape_mentions

from ..isbn import normalize, to_isbn13
from .base import Book, ProviderError, RateLimited

API_URL = "https://www.googleapis.com/books/v1/volumes"
SOURCE = "google books"
VOLUME_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")


class GoogleBooksProvider:
    name = SOURCE

    def __init__(self, api_key: str, *, client: httpx.AsyncClient | None = None) -> None:
        self._key = api_key
        self._client = client or httpx.AsyncClient(
            timeout=5.0,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
        )
        self._owns_client = client is None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _request(self, url: str, *, params: dict | None = None) -> dict | None:
        try:
            response = await self._client.get(
                url, params={**(params or {}), "key": self._key}
            )
        except httpx.RequestError:
            raise ProviderError("Google Books request failed") from None

        if response.status_code == 404 and params is None:
            return None
        if response.status_code == 429:
            raise RateLimited("Google Books rate limit hit")
        if not response.is_success:
            raise ProviderError(f"Google Books returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            raise ProviderError("Google Books returned invalid JSON") from None
        if not isinstance(payload, dict) or "error" in payload:
            raise ProviderError("Google Books returned an invalid response")
        return payload

    async def search(self, query: str, *, limit: int = 5) -> list[Book]:
        if not query.strip() or limit <= 0:
            return []
        payload = await self._request(
            API_URL,
            params={
                "q": query,
                "printType": "books",
                "maxResults": min(limit, 40),
            },
        )
        assert payload is not None
        items = payload.get("items", [] if payload.get("totalItems") == 0 else None)
        if not isinstance(items, list):
            raise ProviderError("Google Books returned invalid search results")
        return [book for item in items if (book := _to_book(item)) is not None][:limit]

    async def by_isbn(self, isbn: str) -> Book | None:
        isbn13 = to_isbn13(isbn)
        if isbn13 is None:
            return None
        books = await self.search(f"isbn:{isbn13}", limit=10)
        return next((book for book in books if book.isbn13 == isbn13), None)

    async def get(self, source_id: str) -> Book | None:
        if not VOLUME_ID.fullmatch(source_id):
            return None
        return _to_book(await self._request(f"{API_URL}/{quote(source_id, safe='')}"))


def _text(value: object) -> str | None:
    return (
        escape_mentions(value.strip())
        if isinstance(value, str) and value.strip()
        else None
    )


def _texts(value: object) -> list[str]:
    return (
        [text for item in value if (text := _text(item))]
        if isinstance(value, list)
        else []
    )


def _isbn(info: dict) -> tuple[str | None, str | None]:
    isbn10 = isbn13 = None
    identifiers = info.get("industryIdentifiers")
    if isinstance(identifiers, list):
        for item in identifiers:
            if not isinstance(item, dict) or not isinstance(item.get("identifier"), str):
                continue
            value = normalize(item["identifier"]).upper()
            if to_isbn13(value) is None:
                continue
            if item.get("type") == "ISBN_13" and len(value) == 13:
                isbn13 = value
            elif item.get("type") == "ISBN_10" and len(value) == 10:
                isbn10 = value
    if isbn10:
        converted = to_isbn13(isbn10)
        if isbn13 and converted != isbn13:
            isbn10 = None
        else:
            isbn13 = isbn13 or converted
    return isbn13, isbn10


def _to_book(volume: object) -> Book | None:
    if not isinstance(volume, dict):
        return None
    volume_id, info = volume.get("id"), volume.get("volumeInfo")
    if not isinstance(volume_id, str) or not VOLUME_ID.fullmatch(volume_id):
        return None
    if not isinstance(info, dict) or not (title := _text(info.get("title"))):
        return None

    isbn13, isbn10 = _isbn(info)
    date = _text(info.get("publishedDate")) or ""
    year = re.match(r"^([0-9]{4})(?:-|$)", date)
    images = info.get("imageLinks")
    cover = (
        (images.get("thumbnail") or images.get("smallThumbnail"))
        if isinstance(images, dict)
        else None
    )
    pages, rating, count = (
        info.get(key) for key in ("pageCount", "averageRating", "ratingsCount")
    )
    return Book(
        source_provider=SOURCE,
        source_id=volume_id,
        title=title,
        authors=_texts(info.get("authors")),
        description=_text(info.get("description")),
        release_year=int(year[1]) if year else None,
        pages=pages if type(pages) is int and pages > 0 else None,
        cover_url=cover.replace("http://", "https://", 1)
        if isinstance(cover, str) and cover.startswith(("http://", "https://"))
        else None,
        isbn13=isbn13,
        isbn10=isbn10,
        source_url=f"https://books.google.com/books?id={volume_id}",
        average_rating=float(rating)
        if type(rating) in (int, float) and 1 <= rating <= 5
        else None,
        ratings_count=count if type(count) is int and count >= 0 else None,
        tags=_texts(info.get("categories")),
    )
