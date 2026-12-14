from __future__ import annotations

import pytest

from src.catalog import Catalog
from src.providers.base import Book, ProviderError


class FakeProvider:
    """Counts calls so the tests can assert the cache actually prevents them."""

    name = "fake"

    def __init__(self, books: list[Book] | None = None) -> None:
        self.books = books or []
        self.search_calls = 0
        self.get_calls = 0
        self.isbn_calls = 0
        self.seen_isbns: list[str] = []

    async def search(self, query: str, *, limit: int = 5) -> list[Book]:
        self.search_calls += 1
        return self.books[:limit]

    async def get(self, source_id: str) -> Book | None:
        self.get_calls += 1
        return next((b for b in self.books if b.source_id == source_id), None)

    async def by_isbn(self, isbn: str) -> Book | None:
        self.isbn_calls += 1
        self.seen_isbns.append(isbn)
        return next((b for b in self.books if b.isbn13 == isbn), None)


def make_book(source_id: str = "1", **overrides) -> Book:
    data = dict(
        source_provider="fake",
        source_id=source_id,
        title="Dune",
        authors=["Frank Herbert"],
        isbn13="9780441013593",
    )
    data.update(overrides)
    return Book(**data)  # type: ignore[arg-type]


async def test_title_query_hits_search(db) -> None:
    provider = FakeProvider([make_book()])
    catalog = Catalog(db, provider)

    results = await catalog.lookup("dune")
    assert [b.title for b in results] == ["Dune"]
    assert provider.search_calls == 1
    assert provider.isbn_calls == 0


async def test_isbn_query_skips_search(db) -> None:
    provider = FakeProvider([make_book()])
    catalog = Catalog(db, provider)

    results = await catalog.lookup("0441013597")  # ISBN-10 form
    assert [b.title for b in results] == ["Dune"]
    assert provider.isbn_calls == 1
    assert provider.search_calls == 0
    assert provider.seen_isbns == ["9780441013593"]  # canonicalized for the provider


async def test_isbn10_and_isbn13_share_a_cache_entry(db) -> None:
    provider = FakeProvider([make_book()])
    catalog = Catalog(db, provider)

    await catalog.lookup("0441013597")
    await catalog.lookup("978-0-441-01359-3")
    assert provider.isbn_calls == 1


async def test_repeat_search_is_served_from_cache(db) -> None:
    provider = FakeProvider([make_book()])
    catalog = Catalog(db, provider)

    await catalog.lookup("dune")
    await catalog.lookup("DUNE")  # case-insensitive cache key
    assert provider.search_calls == 1


async def test_repeat_detail_is_served_from_cache(db) -> None:
    provider = FakeProvider([make_book()])
    catalog = Catalog(db, provider)

    assert await catalog.detail("1") is not None
    assert await catalog.detail("1") is not None
    assert provider.get_calls == 1


async def test_negative_lookup_is_cached(db) -> None:
    """A book the provider does not have must not be re-requested."""
    provider = FakeProvider([])
    catalog = Catalog(db, provider)

    assert await catalog.detail("nope") is None
    assert await catalog.detail("nope") is None
    assert provider.get_calls == 1


async def test_blank_query_makes_no_request(db) -> None:
    provider = FakeProvider([make_book()])
    catalog = Catalog(db, provider)

    assert await catalog.lookup("   ") == []
    assert provider.search_calls == 0
    assert provider.isbn_calls == 0


async def test_store_and_load_round_trip(db) -> None:
    provider = FakeProvider([make_book()])
    catalog = Catalog(db, provider)

    book_id = await catalog.store(make_book())
    loaded = await catalog.load(book_id)
    assert loaded is not None
    assert loaded.title == "Dune"
    assert loaded.authors == ["Frank Herbert"]


async def test_cached_primary_miss_still_falls_back(db) -> None:
    primary = FakeProvider()
    assert await Catalog(db, primary).lookup("dune") == []

    book = make_book(source_provider="google books")
    fallback = FakeProvider([book])
    fallback.name = book.source_provider
    catalog = Catalog(db, primary, fallback)
    assert await catalog.lookup("dune") == [book]
    assert primary.search_calls == 1
    assert await catalog.lookup(book.isbn13) == [book]
    assert fallback.seen_isbns == [book.isbn13]
    assert await catalog.lookup("dune") == [book]
    assert fallback.search_calls == 1  # Google search results are cached too.


async def test_detail_routes_legacy_and_qualified_ids_without_collision(db) -> None:
    hardcover = make_book()
    google = make_book(source_provider="google books")
    fallback = FakeProvider([google])
    fallback.name = google.source_provider
    catalog = Catalog(db, FakeProvider([hardcover]), fallback)

    assert await catalog.lookup("dune") == [hardcover]
    assert fallback.search_calls == 0
    assert await catalog.detail("1") == hardcover
    assert await catalog.detail(google.lookup_key) == google
    assert await catalog.detail(hardcover.lookup_key) == hardcover
    assert await catalog.detail("unknown:1") is None


def make_fallback(*books: Book) -> FakeProvider:
    fallback = FakeProvider(list(books))
    fallback.name = "google books"
    return fallback


async def test_fallback_isbn_and_detail_are_cached(db) -> None:
    book = make_book(source_provider="google books", source_id="vol1")
    fallback = make_fallback(book)
    catalog = Catalog(db, FakeProvider(), fallback)

    assert await catalog.lookup(book.isbn13) == [book]
    assert await catalog.lookup(book.isbn13) == [book]
    assert fallback.isbn_calls == 1

    assert await catalog.detail(book.lookup_key) == book
    assert await catalog.detail(book.lookup_key) == book
    assert fallback.get_calls == 1


async def test_fallback_and_primary_caches_do_not_mix(db) -> None:
    hardcover = make_book(title="Hardcover Dune")
    google = make_book(source_provider="google books", title="Google Dune")
    primary = FakeProvider([hardcover])
    fallback = make_fallback(google)
    catalog = Catalog(db, primary, fallback)

    assert await catalog.detail("1") == hardcover
    assert await catalog.detail(google.lookup_key) == google
    assert (primary.get_calls, fallback.get_calls) == (1, 1)


class BrokenProvider(FakeProvider):
    async def search(self, query: str, *, limit: int = 5) -> list[Book]:
        self.search_calls += 1
        raise ProviderError("down")


async def test_primary_outage_does_not_fall_back_or_cache(db) -> None:
    primary = BrokenProvider()
    fallback = make_fallback(make_book(source_provider="google books"))
    catalog = Catalog(db, primary, fallback)

    for _ in range(2):
        with pytest.raises(ProviderError):
            await catalog.lookup("dune")
    assert primary.search_calls == 2
    assert fallback.search_calls == 0
