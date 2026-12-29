"""What the documentation pages load, read from the HTML they serve."""

from html.parser import HTMLParser
from types import MappingProxyType
from typing import Final, override
from urllib.parse import urlsplit

SELF: Final = "'self'"
INLINE: Final = "'unsafe-inline'"
# The directive that allows what a tag loads, or its inline content.
TAGS: Final = MappingProxyType({"script": "script-src", "style": "style-src"})
# The directive that allows what a ``<link>`` loads, by its ``rel``.
LINKS: Final = MappingProxyType({"stylesheet": "style-src", "icon": "img-src"})


def source_of(url: str) -> str:
    """Name the CSP source of a URL: its origin, or ``'self'`` if relative."""
    parts = urlsplit(url)
    if not parts.netloc:
        return SELF
    return f"{parts.scheme}://{parts.netloc}"


def directive_of(tag: str, rels: list[str]) -> str | None:
    """Name the directive that allows a tag, if it loads anything."""
    if tag == "link":
        return next((LINKS[rel] for rel in rels if rel in LINKS), None)
    return TAGS.get(tag)


class PageLoads(HTMLParser):
    """Collect what a page loads, as pairs of a directive and a source."""

    def __init__(self) -> None:
        """Start with nothing loaded."""
        super().__init__()
        self.needs: set[tuple[str, str]] = set()

    @override
    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        """Note the source a script, a style or a link needs."""
        found = dict(attrs)
        directive = directive_of(tag, (found.get("rel") or "").split())
        if directive is None:
            return
        url = found.get("src") or found.get("href")
        self.needs.add((directive, source_of(url) if url else INLINE))


def loads_of(page: str) -> set[tuple[str, str]]:
    """List the directives and sources a page needs to load."""
    parser = PageLoads()
    parser.feed(page)
    parser.close()
    return parser.needs
