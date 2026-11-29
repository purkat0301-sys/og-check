"""Collect the tags that matter from one HTML document (standard library only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser


@dataclass
class Meta:
    attr: str  # "property" or "name"
    key: str
    content: str


@dataclass
class Page:
    title: str = ""
    metas: list[Meta] = field(default_factory=list)
    canonical: str | None = None
    refresh: bool = False
    noindex: bool = False
    lang: str = ""

    def all(self, key: str) -> list[Meta]:
        return [m for m in self.metas if m.key.lower() == key.lower()]

    def get(self, key: str) -> str | None:
        found = self.all(key)
        return found[0].content.strip() if found else None


class _Scanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html" and "lang" in a:
            self.page.lang = a["lang"]
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            content = a.get("content", "")
            if "property" in a:
                self.page.metas.append(Meta("property", a["property"].strip(), content))
            if "name" in a:
                name = a["name"].strip()
                self.page.metas.append(Meta("name", name, content))
                if name.lower() == "robots" and "noindex" in content.lower():
                    self.page.noindex = True
            if a.get("http-equiv", "").lower() == "refresh":
                self.page.refresh = True
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.page.canonical = a.get("href", "").strip() or None

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.page.title += data


def scan(html: str) -> Page:
    s = _Scanner()
    s.feed(html)
    s.close()
    s.page.title = " ".join(s.page.title.split())
    return s.page
