from __future__ import annotations

import httpx
import pytest

from src.providers.base import ProviderError
from src.providers.google_books import GoogleBooksProvider


async def test_isbn_returns_only_matching_edition() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/books/v1/volumes"
        assert request.url.params["q"] == "isbn:9780441013593"
        return httpx.Response(
            200,
            json={
                "totalItems": 2,
                "items": [
                    {"id": "other", "volumeInfo": {"title": "Other edition"}},
                    {
                        "id": "match",
                        "volumeInfo": {
                            "title": "Dune",
                            "industryIdentifiers": [
                                {"type": "ISBN_10", "identifier": "0441013597"}
                            ],
                        },
                    },
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = GoogleBooksProvider("test-key", client=client)
        book = await provider.by_isbn("9780441013593")
    assert book is not None
    assert (book.source_provider, book.source_id, book.isbn13) == (
        "google books",
        "match",
        "9780441013593",
    )


async def test_request_error_does_not_expose_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(str(request.url), request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = GoogleBooksProvider("secret-key", client=client)
        with pytest.raises(ProviderError) as exc:
            await provider.search("Dune")
    assert "secret-key" not in str(exc.value)
    assert exc.value.__suppress_context__
