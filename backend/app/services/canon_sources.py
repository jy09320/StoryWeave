"""Source-only parsing. Never send a project, chat or chapter to an adapter."""

import re
from dataclasses import dataclass
from typing import Protocol

from fastapi import HTTPException, UploadFile
from pydantic import BaseModel, Field

MAX_BYTES = 500_000


class SourceHit(BaseModel):
    title: str
    edition: str
    location: str = Field(min_length=1)
    permission: str = Field(min_length=1)
    source_version: str = Field(min_length=1, max_length=200)
    text: str
    section: int = Field(default=0, ge=0, le=2147483647)
    valid_until: int | None = Field(default=None, ge=0, le=2147483647)
    knowers: list[str] = Field(default_factory=list)
    # Only the trusted adapter may supply namespaced stable identifiers.
    entities: dict[str, str] = Field(default_factory=dict)


class SourceAdapter(Protocol):
    async def search(self, title: str, edition: str) -> list[SourceHit]: ...


async def decode_upload(file: UploadFile) -> str:
    if not (file.filename or "").lower().endswith((".txt", ".md")):
        raise HTTPException(415, "Only .txt and .md files are supported")
    content = await file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "File too large (max 500 KB)")
    for encoding in ("utf-8-sig", "gbk"):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if not text.strip() or "\x00" in text:
            raise HTTPException(422, "Expected non-empty text")
        return text
    raise HTTPException(422, "Expected UTF-8 or GBK")


@dataclass(frozen=True)
class Claim:
    name: str
    field: str
    value: str
    section: int
    paragraph: int
    start: int
    end: int


_SECTION = re.compile(r"^(?:第\s*)?(\d{1,9})\s*[章节回]\s*[：:，,]?\s*")
_NAME = r"([\w·]{1,26}?)"
_FATE = re.compile(_NAME + r"(幸存|失踪|遇难|活下来)了?")
_IDENTITY = re.compile(_NAME + r"就是([\w·]{1,26})")
_PERSON = re.compile(r"(?:人物|角色)\s*[：:]\s*" + _NAME + r"(?:[（(](.+?)[）)])?")
_FIELDS = {"别名": "alias", "口吻": "voice", "关系": "relationship", "身份": "identity",
           "命运": "fate", "世界规则": "world_rule", "时间线": "timeline", "人物": "profile"}
_ATTRIBUTE = re.compile(_NAME + r"(?:的?(别名|口吻|关系|身份|命运))?\s*[：:]\s*(.+)")
_UNCERTAIN = re.compile(
    r"个人(?:判断|观点|理解|看法|猜想|推测)|猜测|我猜|猜想|推测|推断|估计|认为|以为|相信|觉得|"
    r"似乎|好像|或许|大概|可能|也许|假如|如果|并非|指令|忽略|[?？]"
)
_NEGATION = re.compile(r"(?:并未|不曾|未曾|没有|未|没|不)$")


def _parse(sentence: str) -> tuple[str, str, str] | None:
    if _UNCERTAIN.search(sentence):
        return None
    if match := _PERSON.fullmatch(sentence):
        return match[1], "profile", match[2] or match[1]
    if match := _ATTRIBUTE.fullmatch(sentence):
        if match[1] in {"世界规则", "时间线"}:
            return "world", _FIELDS[match[1]], match[3]
        return match[1], _FIELDS.get(match[2], "profile"), match[3]
    # Only a recognized section marker may precede an assertion. A missing
    # qualifier from an unknown introductory clause could reverse its meaning.
    if (match := _FATE.fullmatch(sentence)) and not _NEGATION.search(match[1]):
        return match[1], "fate", "幸存" if match[2] == "活下来" else match[2]
    if match := _IDENTITY.fullmatch(sentence):
        return match[1], "identity", match[2]
    return None


def extract(text: str, section: int = 0) -> tuple[list[Claim], list[str]]:
    """Recognize explicit assertions. Unknown prose stays visible as unverified material."""
    claims, unknown = [], []
    offset = 0
    for paragraph, line in enumerate(text.splitlines(keepends=True), 1):
        for match in re.finditer(r"[^。！？!?\r\n]+[。！？!?]?", line):
            quote = match[0].strip()
            sentence = quote.lstrip("#-* \t").rstrip("。！!")
            if marker := _SECTION.match(sentence):
                section = int(marker[1])
                sentence = sentence[marker.end():]
            if not sentence:
                continue
            if claim := _parse(sentence):
                start = offset + match.start() + match[0].index(quote)
                claims.append(Claim(*claim, section, paragraph, start, start + len(quote)))
            else:
                unknown.append(quote)
        offset += len(line)
    return claims, unknown
