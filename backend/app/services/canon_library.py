"""Select private, usable canon revisions and capture a reader's local wishes."""

import hashlib
import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CanonLibrary, CanonRevision, Project, ProjectBinding, ProjectRule, User
from app.models.canon import StoryStartRequest
from app.schemas.canon import LibraryChoice, StartStory, StoryStart
from app.services.reading_jobs import enqueue


async def queue_initial_lookup(db: AsyncSession, owner_id: str, choice: LibraryChoice) -> None:
    if choice.status == "empty":
        await enqueue(db, "lookup", owner_id, f"initial:{choice.revision_id}", {"revision_id": choice.revision_id})


async def library_choices(
    db: AsyncSession, owner_id: str, title: str, edition: str = "", revision_id: str | None = None,
) -> list[LibraryChoice]:
    query = (
        select(CanonLibrary, CanonRevision)
        .join(CanonRevision, CanonRevision.library_id == CanonLibrary.id)
        .where(CanonLibrary.owner_id == owner_id, CanonLibrary.title == title,
               CanonRevision.status.in_(("confirmed", "empty")))
        .order_by(CanonLibrary.edition, CanonRevision.id.desc())
    )
    if edition:
        query = query.where(CanonLibrary.edition == edition)
    if revision_id:
        query = query.where(CanonRevision.id == revision_id)
    rows = (await db.execute(query)).all()
    # The empty baseline is a fallback, never a competing edition of a confirmed library.
    confirmed = {library.id for library, revision in rows if revision.status == "confirmed"}
    return [
        LibraryChoice(library_id=library.id, title=library.title, edition=library.edition,
                      revision_id=revision.id, status=revision.status)
        for library, revision in rows if revision.status == "confirmed" or library.id not in confirmed
    ]


async def resolve_revision(db: AsyncSession, owner_id: str, data: StartStory) -> LibraryChoice:
    choices = await library_choices(db, owner_id, data.title, data.edition, data.revision_id)
    if len(choices) > 1:
        raise HTTPException(409, detail={"code": "choose_edition", "candidates": [c.model_dump() for c in choices]})
    if choices:
        return choices[0]
    if data.revision_id:
        raise HTTPException(404, "Revision not found")

    library = CanonLibrary(owner_id=owner_id, title=data.title, edition=data.edition)
    db.add(library)
    await db.flush()
    revision = CanonRevision(library_id=library.id, status="empty")
    db.add(revision)
    await db.flush()
    return LibraryChoice(library_id=library.id, title=data.title, edition=data.edition,
                         revision_id=revision.id, status=revision.status)


def payload_hash(data: StartStory) -> str:
    # Old serial requests predate both optional fields.
    omit = set() if data.project_only else {"project_only"}
    if data.mode == "serial":
        omit.add("mode")
    return hashlib.sha256(data.model_dump_json(exclude=omit).encode()).hexdigest()


async def replay_start(db: AsyncSession, owner_id: str, data: StartStory) -> StoryStart | None:
    # Serialize short, local starts for one account, including concurrent first-library creation.
    await db.execute(select(User.id).where(User.id == owner_id).with_for_update())
    receipt = await db.get(StoryStartRequest, (owner_id, data.request_id))
    if receipt is None:
        return None
    owned = await db.scalar(
        select(Project.id)
        .join(ProjectBinding, ProjectBinding.project_id == Project.id)
        .outerjoin(CanonRevision, CanonRevision.id == ProjectBinding.revision_id)
        .outerjoin(CanonLibrary, CanonLibrary.id == CanonRevision.library_id)
        .where(Project.id == receipt.project_id, Project.owner_id == owner_id,
               ProjectBinding.project_only | (CanonLibrary.owner_id == owner_id))
    )
    if not owned:
        raise HTTPException(404, "Story not found")
    if receipt.payload_hash != payload_hash(data):
        raise HTTPException(409, "Request ID already used with different story details")
    return StoryStart.model_validate(receipt).model_copy(update={"mode": data.mode})


_NAME = r"([\w·]{1,26}?)"
_FATE = re.compile(r"(?:让|保留)" + _NAME + r"(幸存|活下来|失踪|遇难)(?:的结局)?")
_BELIEF = re.compile(_NAME + r"(?:仍然|仍|还)?(?:以为|相信|认为)(.+)")
_AMBIGUOUS_SUBJECT = re.compile(r"不|没|未|别|勿|并非|也许|或许|可能|大概|恐怕|似乎|假如|如果")
_GOAL_START = re.compile(r"(?:^|[,，])\s*(?=(?P<prefix>先|以后|将来|最后|下一章)|[^,，]+之前[,，]\s*先)")


def parse_wish(data: StartStory) -> list[ProjectRule]:
    """Use exact local names until source entities can be resolved without guessing."""
    rules = []
    goals = []

    def add(subject: str, field: str, value: str, locked: bool = False):
        rules.append(ProjectRule(subject_id=subject, field=field, value=value,
                                 valid_from=data.divergence_at or 0, locked=locked))

    opening = f"我想看《{data.title}》里"
    for sentence in re.split(r"(?<=[。！？!?；;])|\n", data.wish):
        sentence = sentence.strip()
        if not sentence:
            continue
        text = sentence.rstrip("。！!；;")
        if sentence.endswith(("？", "?")) or text.startswith(("也许", "或许", "可能", "假如", "如果")):
            add("story", "pending", sentence)
            continue

        # Keep the ordered plan intact, even when it follows a setup in the same sentence.
        setup = sentence
        goal = None
        for candidate in _GOAL_START.finditer(text):
            tail = text[candidate.end():]
            # A belief can end in 之前, but 在…之前，先… is a single plan.
            first_clause = re.split(r"[,，]", tail, maxsplit=1)[0].strip()
            belief = _BELIEF.fullmatch(first_clause)
            explicit_plan = candidate["prefix"] is not None or first_clause.startswith("在")
            if belief and (not explicit_plan or belief[1] in {"先知", "先生"}):
                continue
            setup, goal = sentence[:candidate.start()], tail
            break
        for clause in re.split(r"[,，]", setup):
            part = clause.strip().rstrip("。！!；;")
            if part.startswith(opening):
                part = "让" + part.removeprefix(opening).removesuffix("的故事")
            fate = _FATE.fullmatch(part)
            belief = _BELIEF.fullmatch(part)
            if fate and not _AMBIGUOUS_SUBJECT.search(fate[1]):
                subject, value = fate.groups()
                add(subject, "fate", "幸存" if value == "活下来" else value, True)
            elif belief and not _AMBIGUOUS_SUBJECT.search(belief[1]):
                add(belief[1], "initial_belief", belief[2], True)
            elif clause.strip():
                add("story", "pending", clause.strip())
        if goal:
            goals.append(goal)
    if goals:
        # Each goal comes from one line. Keep the sequence together so the
        # order does not depend on generated IDs or database insert timing.
        add("story", "future_goal", "\n".join(goals))
    if not rules:
        add("story", "pending", data.wish)
    return rules
