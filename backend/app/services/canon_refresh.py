"""Refresh licensed evidence in the background. Confirmation and switching are separate."""

import asyncio
import os

import httpx
from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.models import CanonLibrary, CanonRevision, Chapter, Project, ProjectRule, ReadingJob
from app.models.reading import ProjectAsset, ProjectAssetEntry
from app.models.canon import CanonEntity, CanonEvidence, CanonFact, CanonSource
from app.models.project import generate_ulid
from app.schemas.canon import (
    EvidenceReference, EvidenceView, ImportPreview, RefreshJobs, RefreshRequest, RevisionDiff,
    StoryStart, StoryState, SwitchRevision, VersionOption,
)
from app.services.canon_ingest import (
    _binding, _conflicts, _library, ingest_hits, lineage, revision_evidence,
)
from app.services.canon_sources import MAX_BYTES, SourceHit
from app.services.reading_jobs import enqueue, register


class LicensedSource:
    """The operator supplies a trusted endpoint. No redirects or project text."""

    def __init__(self, url: str):
        self.url = url

    async def search(self, title: str, edition: str) -> list[SourceHit]:
        async with httpx.AsyncClient(trust_env=False, timeout=None) as client:
            async with client.stream("POST", self.url, json=dict(title=title, edition=edition)) as response:
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise HTTPException(413, "Source response too large")
        hits = TypeAdapter(list[SourceHit]).validate_json(body)
        if len(hits) > 100 or any(not hit.location.strip() or not hit.permission.strip() for hit in hits):
            raise HTTPException(422, "Invalid source metadata")
        return hits


async def request_refresh(
    db: AsyncSession, owner_id: str, library_id: str, request: RefreshRequest,
) -> RefreshJobs:
    query = (
        select(CanonRevision.id).join(CanonLibrary, CanonRevision.library_id == CanonLibrary.id)
        .where(CanonLibrary.id == library_id, CanonLibrary.owner_id == owner_id,
               CanonRevision.status.in_(("empty", "confirmed")))
    )
    if request.revision_id:
        query = query.where(CanonRevision.id == request.revision_id)
    revisions = (await db.scalars(query.limit(2))).all()
    if not revisions:
        raise HTTPException(404, "Library or revision not found")
    if len(revisions) > 1:
        raise HTTPException(409, "Choose a base revision")
    key = f"refresh:{library_id}:{request.request_id or generate_ulid()}"
    payload = {"revision_id": revisions[0]}
    job_id = await enqueue(db, "lookup", owner_id, key, payload)
    draft_id = await enqueue(db, "hypothesis", owner_id, key, payload) if request.draft else None
    return RefreshJobs(job_id=job_id, draft_job_id=draft_id)


@register("lookup")
async def lookup(db: AsyncSession, job: ReadingJob) -> dict:
    revision_id = job.payload["revision_id"]
    # End the read transaction before opening a socket. ingest_hits rechecks
    # ownership, edition and withdrawals under the library lock afterwards.
    async with async_session() as read:
        library = await _library(read, job.owner_id, revision_id)
    url = os.getenv("OUKI_CANON_SOURCE_URL")
    if not url:
        return {"code": "disconnected", "message": "未接通"}
    if job.attempts > int(os.getenv("OUKI_CANON_LOOKUP_BUDGET", "3")):
        return {"code": "budget_exhausted", "message": "检索预算已用尽"}
    async with asyncio.timeout(float(os.getenv("OUKI_CANON_TIMEOUT_SECONDS", "8"))):
        hits = await LicensedSource(url).search(library.title, library.edition)
    previews = await ingest_hits(db, job.owner_id, revision_id, hits)
    proposed = {p.candidate_revision_id for p in previews if p.candidate_revision_id}
    candidates = sorted(await db.scalars(select(CanonRevision.id).where(
        CanonRevision.id.in_(proposed), CanonRevision.status == "candidate",
    )))
    return {"code": "review" if candidates else "no_updates", "candidate_revision_ids": candidates,
            "import_ids": [p.import_id for p in previews]}


@register("hypothesis")
async def hypothesis(db: AsyncSession, job: ReadingJob) -> dict:
    """An explicitly requested model draft lives only in a private job result."""
    from app.services.ai_service import ai_service
    from app.services.llm_providers import get_provider

    async with async_session() as read:
        library = await _library(read, job.owner_id, job.payload["revision_id"])
        config = await ai_service.resolve_runtime_config(read, None, None, job.owner_id)
    provider = get_provider(ai_service._resolve_provider_id(config["service"], config["provider"]))
    draft = await provider.generate_text(
        api_key=config["api_key"], base_url=config["base_url"], model=config["model_id"],
        messages=[{"role": "system", "content": "仅起草可能的人物、关系和待核实问题。不编造引用。"},
                  {"role": "user", "content": f"原作：{library.title}\n版本：{library.edition}"}],
        temperature=0.3, max_tokens=512,
    )
    await _library(db, job.owner_id, job.payload["revision_id"])
    return {"label": "模型推测", "draft": draft}


async def source_epoch(db: AsyncSession, owner_id: str, project_id: str, *, lock=False) -> int:
    """Include local imports and removals even for stories without a canon pin."""
    binding = await _binding(db, owner_id, project_id, lock=lock)
    if binding.project_only:
        return binding.asset_epoch
    library = await _library(db, owner_id, binding.revision_id, lock=lock)
    return binding.asset_epoch + await _epoch(db, owner_id, project_id, library.id, binding.revision_id)


async def _epoch(db, owner_id, project_id, library_id, revision_id) -> int:
    ancestors = lineage(library_id, revision_id)
    return await db.scalar(select(func.count()).select_from(CanonSource).where(
        CanonSource.owner_id == owner_id, CanonSource.revoked,
        (CanonSource.project_id == project_id) |
        (CanonSource.project_id.is_(None) & CanonSource.candidate_revision_id.in_(select(ancestors.c.id))),
    ))


async def _initial_job(db, owner_id, revision_id) -> ReadingJob | None:
    return await db.scalar(select(ReadingJob).where(
        ReadingJob.owner_id == owner_id, ReadingJob.kind == "lookup",
        ReadingJob.key == f"initial:{revision_id}",
    ))


async def story_state(db: AsyncSession, owner_id: str, project_id: str) -> StoryState:
    binding = await _binding(db, owner_id, project_id, lock=False)
    openings = []
    if binding.asset_epoch:
        rows = await db.execute(select(ProjectAssetEntry.id, ProjectAssetEntry.item, ProjectAssetEntry.visibility)
            .join(ProjectAsset).where(ProjectAsset.project_id == project_id, ProjectAsset.owner_id == owner_id,
                ProjectAsset.revision_id == binding.revision_id, ~ProjectAsset.removed,
                ProjectAssetEntry.item["kind"].as_string() == "opening")
            .order_by(ProjectAsset.state_version))
        cutoff = binding.canon_cutoff or 0
        if binding.divergence_at is not None:
            cutoff = min(cutoff, binding.divergence_at)
        openings = [{"id": key, "text": item["text"]} for key, item, scope in rows
                    if scope["audience"] == "everyone" and scope["from_chapter"] == 1 and scope["canon_from"] <= cutoff]
    if binding.project_only:
        return StoryState(title=await db.scalar(select(Project.title).filter_by(id=project_id)), edition="",
                          versions=[], references=[], project_references=[], library_id=None, revision_id=None,
                          project_only=True, openings=openings, state_version=binding.state_version, mode=binding.mode,
                          source_epoch=binding.asset_epoch, lookup_job_id=None, candidate_revision_ids=[])
    library = await _library(db, owner_id, binding.revision_id)
    job = await _initial_job(db, owner_id, binding.revision_id)
    candidates = await db.scalars(select(CanonRevision.id).where(
        CanonRevision.library_id == library.id, CanonRevision.status == "candidate",
        CanonRevision.parent_id == binding.revision_id,
    ).order_by(CanonRevision.id))
    # Unlike new-story suggestions, rollback must retain the original empty baseline.
    versions = await db.execute(select(CanonRevision.id, CanonRevision.status).where(
        CanonRevision.library_id == library.id, CanonRevision.status.in_(("empty", "confirmed")),
    ).order_by(CanonRevision.id.desc()))
    # Fetch the actual passage separately so revocation is checked at the moment of use.
    ancestors = lineage(library.id, binding.revision_id)
    rows = await db.execute(
        select(CanonEvidence.id, CanonEntity.name, CanonSource.location, CanonEvidence.paragraph,
               CanonSource.source_version, CanonSource.project_id)
        .select_from(CanonEvidence).join(CanonSource).join(CanonFact).join(CanonEntity)
        .where(CanonSource.owner_id == owner_id, CanonEntity.library_id == library.id,
               ~CanonSource.revoked, CanonSource.source_kind.not_in(("model", "personal")),
               ((CanonSource.project_id == project_id) & CanonSource.applied) |
               (CanonSource.project_id.is_(None) & CanonSource.candidate_revision_id.in_(select(ancestors.c.id))))
        .order_by(CanonSource.id, CanonEvidence.start, CanonEvidence.id)
    )
    references, project_refs = [], []
    for row in rows:
        group = project_refs if row.project_id else references
        group.append(EvidenceReference.model_validate(row, from_attributes=True))
    return StoryState(title=library.title, edition=library.edition, references=references,
                      project_references=project_refs,
                      versions=[VersionOption(revision_id=rid, status=status) for rid, status in versions],
                      library_id=library.id, revision_id=binding.revision_id, state_version=binding.state_version,
                      openings=openings, mode=binding.mode,
                      source_epoch=binding.asset_epoch + await _epoch(db, owner_id, project_id, library.id, binding.revision_id),
                      lookup_job_id=job.id if job else None,
                      candidate_revision_ids=list(candidates))


async def revision_diff(
    db: AsyncSession, owner_id: str, revision_id: str, project_id: str | None = None,
) -> RevisionDiff:
    library = await _library(db, owner_id, revision_id)
    revision = await db.get(CanonRevision, revision_id)
    base = revision.parent_id
    if project_id:
        binding = await _binding(db, owner_id, project_id, lock=False)
        if (await _library(db, owner_id, binding.revision_id)).id != library.id:
            raise HTTPException(404, "Revision not found")
        base = binding.revision_id

    current = await revision_evidence(db, owner_id, revision_id)
    previous = await revision_evidence(db, owner_id, base) if base else []
    old_ids = {e.id for e in previous}
    new_ids = {e.id for e in current}
    added = [e for e in current if e.id not in old_ids]
    removed = [e for e in previous if e.id not in new_ids]
    names = sorted({e.name for e in added + removed if e.field not in {"world_rule", "timeline"}})
    chapter_ids = []
    if project_id and (added or removed):
        # Existing chapters lack per-paragraph citation links. Flag mentions
        # and the first unwritten chapter, without changing any prose.
        chapters = await db.execute(select(Chapter.id, Chapter.plain_text, Chapter.content)
                                    .where(Chapter.project_id == project_id).order_by(Chapter.order_index))
        pending = True
        for chapter_id, plain, content in chapters:
            text = plain or content or ""
            if not text.strip():
                if pending:
                    chapter_ids.append(chapter_id)
                    pending = False
            elif not names or any(name in text for name in names):
                chapter_ids.append(chapter_id)
    conflicts = _conflicts([], current, [])
    if revision.status == "candidate":
        for source in await db.scalars(select(CanonSource).where(
            CanonSource.candidate_revision_id == revision.id, CanonSource.owner_id == owner_id,
        )):
            if source.revoked:
                conflicts.append("来源已撤销")
            elif source.source_kind in ("personal", "model") or source.project_id:
                conflicts.append("个人解读与模型推测不可作为原作依据")
    return RevisionDiff(revision_id=revision_id, parent_id=revision.parent_id, status=revision.status,
                        added=added, removed=removed, conflicts=sorted(set(conflicts)),
                        affected_characters=names, affected_chapter_ids=chapter_ids)


async def confirm_revision(db: AsyncSession, owner_id: str, revision_id: str) -> CanonRevision:
    await _library(db, owner_id, revision_id, lock=True)
    revision = await db.get(CanonRevision, revision_id)
    if revision.status == "confirmed":
        return revision
    diff = await revision_diff(db, owner_id, revision_id)
    if revision.status != "candidate" or diff.conflicts or not diff.added or not revision.parent_id:
        raise HTTPException(409, {"code": "unverified_revision", "conflicts": diff.conflicts})
    parent = await db.get(CanonRevision, revision.parent_id)
    if parent.status not in ("empty", "confirmed"):
        raise HTTPException(409, "Unconfirmed base revision")
    revision.status = "confirmed"
    return revision


async def switch_revision(
    db: AsyncSession, owner_id: str, project_id: str, data: SwitchRevision,
) -> StoryStart:
    binding = await _binding(db, owner_id, project_id)
    library = await _library(db, owner_id, binding.revision_id)
    target = await db.scalar(select(CanonRevision).filter_by(id=data.revision_id, library_id=library.id))
    if not target:
        raise HTTPException(404, "Revision not found")
    if target.status not in ("empty", "confirmed"):
        raise HTTPException(409, "Revision not confirmed")
    if data.expected_version != binding.state_version:
        raise HTTPException(409, {"code": "stale_context", "state_version": binding.state_version})
    if target.id != binding.revision_id:
        binding.revision_id = target.id
        binding.state_version += 1
    chapter_id = await db.scalar(select(Chapter.id).filter_by(project_id=project_id).order_by(Chapter.order_index))
    if not chapter_id:
        raise HTTPException(409, "No chapter in this project")
    job = await _initial_job(db, owner_id, binding.revision_id)
    return StoryStart(project_id=project_id, chapter_id=chapter_id, revision_id=binding.revision_id, mode=binding.mode,
                      state_version=binding.state_version, lookup_pending=bool(job and job.status in ("queued", "running")))


async def _withdraw_library_source(db: AsyncSession, source: CanonSource) -> None:
    # Lock the library before touching any copy. Simultaneous withdrawals
    # through different branches must acquire locks in the same order.
    library = await _library(db, source.owner_id, source.revision_id, lock=True)
    target = CanonSource.id == source.id
    if source.source_kind == "licensed":
        target = (
            (CanonSource.source_kind == "licensed")
            & (CanonSource.location == source.location)
            & (CanonSource.source_version == source.source_version)
            & CanonSource.revision_id.in_(select(CanonRevision.id).filter_by(library_id=library.id))
        )
    roots = await db.scalars(
        update(CanonSource)
        .where(CanonSource.owner_id == library.owner_id, CanonSource.project_id.is_(None),
               ~CanonSource.revoked, target)
        .values(revoked=True).returning(CanonSource.candidate_revision_id)
    )
    # Traverse through confirmed ancestors without rewriting them. Only
    # previews that existed when evidence was withdrawn become stale.
    descendants = select(CanonRevision.id).where(
        CanonRevision.library_id == library.id, CanonRevision.id.in_([r for r in roots if r]),
    ).cte(recursive=True)
    descendants = descendants.union(
        select(CanonRevision.id).join(descendants, CanonRevision.parent_id == descendants.c.id)
        .where(CanonRevision.library_id == library.id)
    )
    expired = await db.scalars(
        update(CanonRevision).where(CanonRevision.status == "candidate",
                                    CanonRevision.id.in_(select(descendants.c.id)))
        .values(status="expired").returning(CanonRevision.id)
    )
    # Release the dedup slot of unaffected passages, retaining immutable
    # preview IDs, contents and evidence for the original proposal.
    await db.execute(
        update(CanonSource).where(CanonSource.owner_id == library.owner_id, ~CanonSource.revoked,
                                  CanonSource.candidate_revision_id.in_(list(expired)))
        .values(dedup_key="expired:" + CanonSource.id)
    )


async def revoke_source(db: AsyncSession, owner_id: str, source_id: str) -> None:
    query = select(CanonSource).filter_by(id=source_id, owner_id=owner_id)
    source = await db.scalar(query)
    if not source:
        raise HTTPException(404, "Source not found")
    if not source.project_id:
        await _withdraw_library_source(db, source)
        return
    # Serialize project withdrawals with apply_import, which locks the
    # source before the binding and may just have created derived rules.
    source = await db.scalar(query.with_for_update(key_share=True).execution_options(populate_existing=True))
    if not source:
        raise HTTPException(404, "Source not found")
    binding = await _binding(db, owner_id, source.project_id)
    await _library(db, owner_id, source.revision_id, lock=True)
    if source.revoked:
        return
    source.revoked = True
    if source.applied:
        # Project imports create source-private entities. Never remove a
        # reader's wish or another source's rules by matching a display name.
        for rule in ImportPreview.model_validate(source.preview).proposed_rules:
            await db.execute(delete(ProjectRule).filter_by(project_id=source.project_id, locked=False,
                                                          **rule.model_dump()))
        binding.state_version += 1


async def evidence_view(
    db: AsyncSession, owner_id: str, evidence_id: str, project_id: str | None = None,
) -> EvidenceView:
    source = await db.scalar(select(CanonSource).join(CanonEvidence).where(
        CanonEvidence.id == evidence_id, CanonSource.owner_id == owner_id, ~CanonSource.revoked,
        CanonSource.source_kind.not_in(("model", "personal")),
    ))
    if not source or (source.project_id and source.project_id != project_id):
        raise HTTPException(404, "Evidence not found")
    library = await _library(db, owner_id, source.revision_id)
    if project_id:
        binding = await _binding(db, owner_id, project_id, lock=False)
        if (await _library(db, owner_id, binding.revision_id)).id != library.id:
            raise HTTPException(404, "Evidence not found")
    revision_id = source.candidate_revision_id or source.revision_id
    revision = await db.get(CanonRevision, revision_id)
    status = revision.status
    if source.project_id:
        status = "project" if source.applied else "preview"
    item = next(e for e in ImportPreview.model_validate(source.preview).evidence if e.id == evidence_id)
    return EvidenceView(**item.model_dump(), title=library.title, edition=library.edition,
                        revision_id=revision_id, status=status, paragraph_text=source.text.splitlines()[item.paragraph - 1])
