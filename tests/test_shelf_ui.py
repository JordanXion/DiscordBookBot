from __future__ import annotations

import pytest

from src.commands.book import parse_user_id
from src.repos import user_books as ub
from src.repos.user_books import ShelfItem, ShelfPage
from src.ui.embeds import shelf_embed
from src.ui.views import ShelfPageButton, build_shelf_view


def items(status: str, count: int, start: int = 0) -> list[ShelfItem]:
    return [
        ShelfItem(n, f"Book {n}", "[]", status, 4.0, None)
        for n in range(start, start + count)
    ]


def make_page(page: int, pages: int, counts: dict[str, int], **sections) -> ShelfPage:
    full = dict.fromkeys(ub.SHELF_STATUSES, 0) | counts
    return ShelfPage(page, pages, full, {s: sections.get(s, []) for s in full})


def test_counts_cover_the_whole_shelf_and_fields_show_ranges() -> None:
    page = make_page(
        2,
        3,
        {ub.STATUS_WANT_TO_READ: 23, ub.STATUS_READING: 2},
        want_to_read=items(ub.STATUS_WANT_TO_READ, 10, 10),
    )
    embed = shelf_embed("Jordan", "https://example.test/a.png", page)
    assert embed.title == "Jordan's shelf"
    assert embed.description == "23 want to read · 2 in progress · 0 finished"
    assert [f.name for f in embed.fields] == ["🔖 Want to read (11–20 of 23)"]
    assert embed.footer.text == "Page 2 of 3"
    assert embed.thumbnail.url == "https://example.test/a.png"


def test_small_shelf_has_plain_headings_and_no_footer() -> None:
    page = make_page(
        1,
        1,
        {ub.STATUS_READING: 1, ub.STATUS_FINISHED: 2},
        reading=items(ub.STATUS_READING, 1),
        finished=items(ub.STATUS_FINISHED, 2, 5),
    )
    embed = shelf_embed("Jordan", None, page)
    assert [f.name for f in embed.fields] == ["📖 Reading", "✅ Finished"]
    assert "4.0★" in embed.fields[1].value
    assert embed.footer.text is None
    assert embed.thumbnail.url is None


def test_empty_shelf_says_so() -> None:
    embed = shelf_embed("User 1", None, make_page(1, 1, {}))
    assert embed.description == "Nothing logged yet."
    assert embed.fields == []


def test_single_page_shelf_has_no_buttons() -> None:
    assert build_shelf_view(42, 1, 1) is None


@pytest.mark.parametrize(
    ("page", "pages", "prev_disabled", "next_disabled"),
    [(1, 3, True, False), (2, 3, False, False), (3, 3, False, True)],
)
def test_paging_buttons(page, pages, prev_disabled, next_disabled) -> None:
    view = build_shelf_view(346674806550298625, page, pages)
    assert view is not None
    prev, nxt = view.children
    assert prev.custom_id == f"bk:shelf:prev:346674806550298625:{max(page - 1, 1)}"
    assert nxt.custom_id == f"bk:shelf:next:346674806550298625:{min(page + 1, pages)}"
    assert (prev.item.disabled, nxt.item.disabled) == (prev_disabled, next_disabled)
    assert len(nxt.custom_id) <= 100


def test_button_custom_id_round_trips_through_its_template() -> None:
    button = ShelfPageButton("next", 346674806550298625, 7)
    match = ShelfPageButton.__discord_ui_compiled_template__.fullmatch(
        button.item.custom_id
    )
    assert match is not None
    assert (match["direction"], match["user_id"], match["page"]) == (
        "next",
        "346674806550298625",
        "7",
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("346674806550298625", 346674806550298625),
        ("  346674806550298625 ", 346674806550298625),
        ("<@346674806550298625>", 346674806550298625),
        ("<@!346674806550298625>", 346674806550298625),
        ("12345", None),
        ("abc", None),
        ("346674806550298625x", None),
        ("", None),
    ],
)
def test_parse_user_id(text: str, expected: int | None) -> None:
    assert parse_user_id(text) == expected
