"""Keeps the sources of one research answer: number, dedupe, trim, cite."""


MAX_CONTEXT_CHARS = 9000
MAX_PAGE_CHARS = 4000


class SourceManager:
    """A numbered list of web sources and the text the AI reads from them."""

    def __init__(self, max_context_chars: int = MAX_CONTEXT_CHARS):

        self.max_context_chars = max(500, int(max_context_chars or MAX_CONTEXT_CHARS))

        self._sources = []
        self._keys = {}

    @staticmethod
    def _key(url: str) -> str:
        return str(url or "").strip().split("#")[0].rstrip("/").lower()

    def add(self, title="", url="", snippet="", content="") -> int | None:
        """Add one source and return its number. The same URL keeps its number."""

        url = str(url or "").strip()
        key = self._key(url)

        if not key.startswith(("http://", "https://")):
            return None

        if key in self._keys:
            existing = self._sources[self._keys[key]]
            if content and not existing["content"]:
                existing["content"] = str(content)[:MAX_PAGE_CHARS]
            if snippet and not existing["snippet"]:
                existing["snippet"] = " ".join(str(snippet).split())[:400]
            return existing["id"]

        source = {
            "id": len(self._sources) + 1,
            "title": " ".join(str(title or "").split())[:200] or url,
            "url": url,
            "snippet": " ".join(str(snippet or "").split())[:400],
            "content": str(content or "")[:MAX_PAGE_CHARS],
        }

        self._sources.append(source)
        self._keys[key] = len(self._sources) - 1
        return source["id"]

    def sources(self) -> list:
        """The public list for the chat UI and the API (no page text)."""

        return [
            {
                "id": source["id"],
                "title": source["title"],
                "url": source["url"],
                "snippet": source["snippet"],
            }
            for source in self._sources
        ]

    def __len__(self) -> int:
        return len(self._sources)

    def context(self) -> str:
        """Numbered passages for the AI model, cut to the character budget."""

        blocks = []
        used = 0

        for source in self._sources:

            text = (source.get("content") or source.get("snippet") or "").strip()
            if not text:
                continue

            snippet = source.get("snippet") or ""
            if (
                source.get("content")
                and snippet
                and snippet[:120].lower() not in text.lower()
            ):
                text = snippet + "\n" + text

            block = (
                f"[{source['id']}] {source['title']}\n"
                f"URL: {source['url']}\n"
                f"{text}"
            )

            room = self.max_context_chars - used
            if room < 200:
                break
            if len(block) > room:
                block = block[:room].rsplit("\n", 1)[0] + "\n..."

            blocks.append(block)
            used += len(block) + 7

        return "\n\n---\n\n".join(blocks)

    def citation_text(self) -> str:
        """A short list the reply can show under the answer."""

        return "\n".join(
            f"[{source['id']}] {source['title']} - {source['url']}"
            for source in self._sources
        )
