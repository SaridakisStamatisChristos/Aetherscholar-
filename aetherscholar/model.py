"""Conservative identity normalization and canonical content hashes."""
from __future__ import annotations
import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from urllib.parse import unquote

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def doi(value: str) -> str:
    if not value:
        return ""
    value = value.strip()
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value, flags=re.I)
    value = unquote(value).lower()
    if not re.fullmatch(r"10\.\d{4,9}/[^\s\x00-\x1f]+", value):
        raise ValueError("Invalid DOI")
    return value

def arxiv(value: str) -> str:
    if not value:
        return ""
    value = re.sub(r"^(?:https?://(?:www\.)?arxiv\.org/abs/|arxiv:\s*)", "", value.strip(), flags=re.I)
    if not re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-zA-Z.-]+/\d{7})(?:v\d+)?", value):
        raise ValueError("Invalid arXiv identifier")
    return re.sub(r"v\d+$", "", value)

@dataclass(frozen=True)
class Work:
    provider: str
    external_id: str
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    doi: str = ""
    arxiv: str = ""
    abstract: str = ""
    venue: str = ""
    url: str = ""

    def normalized(self):
        if not isinstance(self.provider, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", self.provider):
            raise ValueError("Invalid provider")
        if not isinstance(self.external_id, str) or not self.external_id.strip():
            raise ValueError("A stable external identifier is required")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Title is required")
        if not isinstance(self.authors, list) or not all(isinstance(a, str) for a in self.authors):
            raise ValueError("Authors must be a list of strings")
        if self.year is not None and (type(self.year) is not int or not 1 <= self.year <= 3000):
            raise ValueError("Invalid publication year")
        for value in (self.doi, self.arxiv, self.abstract, self.venue, self.url):
            if not isinstance(value, str):
                raise ValueError("Invalid text field")
        result = asdict(self)
        result.update(doi=doi(self.doi), arxiv=arxiv(self.arxiv), title=self.title.strip(), external_id=self.external_id.strip())
        return Work(**result)

    def aliases(self):
        result = []
        if self.doi:
            result.append("doi:" + self.doi)
        if self.arxiv:
            result.append("arxiv:" + self.arxiv)
        result.append("provider:" + self.provider + ":" + self.external_id)
        return result
