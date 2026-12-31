"""Transactional source previews. Only explicit project confirmation writes rules."""

import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.canon import (
    CanonEntity, CanonEvidence, CanonFact, CanonLibrary, CanonRevision, CanonSource, ProjectBinding,
    ProjectImportRefresh, ProjectRule,
)
from app.models.project import Project, generate_ulid
from app.schemas.canon import EvidenceItem, ImportPreview, ImportRequest, ImportScope, ProposedRule
from app.services.canon_sources import MAX_BYTES, Claim, SourceHit, decode_upload, extract


async def _library(db: AsyncSession, owner_id: str, revision_id: str, *, lock=False) -> CanonLibrary:
    query = (select(CanonLibrary)
             .join(CanonRevision, CanonRevision.library_id == CanonLibrary.id)
             .where(CanonLibrary.owner_id == owner_id, CanonRevision.id == revision_id))
    if lock:
        query = query.with_for_update(of=CanonLibrary)
    library = await db.scalar(query)
    if not library:
        raise HTTPException(404, "Library not found")
    return library


async def _binding(db: AsyncSession, owner_id: str, project_id: str, *, lock=True) -> ProjectBinding:
    query = (
        select(ProjectBinding).join(Project, Project.id == ProjectBinding.project_id)
        .where(Project.id == project_id, Project.owner_id == owner_id)
        .execution_options(populate_existing=True)
    )
    binding = await db.scalar(query.with_for_update(of=ProjectBinding) if lock else query)
    if not binding:
        raise HTTPException(404, "Bound project not found")
    return binding


def lineage(library_id: str, revision_id: str):
    revisions = select(CanonRevision.id, CanonRevision.parent_id).where(
        CanonRevision.id == revision_id, CanonRevision.library_id == library_id,
    ).cte(recursive=True)
    return revisions.union(
        select(CanonRevision.id, CanonRevision.parent_id)
        .join(revisions, CanonRevision.id == revisions.c.parent_id)
        .where(CanonRevision.library_id == library_id)
    )


async def revision_evidence(db: AsyncSession, owner_id: str, revision_id: str) -> list[EvidenceItem]:
    """Read only grounded library evidence from the revision and its ancestors."""
    library = await _library(db, owner_id, revision_id)
    revisions = lineage(library.id, revision_id)
    previews = await db.scalars(
        select(CanonSource.preview).join(revisions, CanonSource.candidate_revision_id == revisions.c.id)
        .where(CanonSource.owner_id == owner_id, CanonSource.project_id.is_(None), ~CanonSource.revoked,
               CanonSource.source_kind.not_in(("personal", "model")))
        .order_by(CanonSource.id)
    )
    return [item for preview in previews for item in ImportPreview.model_validate(preview).evidence]


def _check_text(text: str) -> None:
    if not text.strip() or "\x00" in text:
        raise HTTPException(422, "Expected non-empty text")
    if len(text.encode()) > MAX_BYTES:
        raise HTTPException(413, "Source too large (max 500 KB)")


async def ingest(db: AsyncSession, owner_id: str, data: ImportRequest) -> ImportPreview:
    _check_text(data.text)
    return await _import(db, owner_id, data)


async def ingest_upload(
    db: AsyncSession, owner_id: str, project_id: str, file: UploadFile, scope: ImportScope = "project",
    source_version: str = "1", revision_id: str | None = None,
) -> ImportPreview:
    # Check the *uploaded* byte count before decoding, including for GBK.
    text = await decode_upload(file)
    filename = file.filename or ""
    if len(filename) > 255:
        raise HTTPException(422, "Filename too long")
    return await _import(db, owner_id, ImportRequest(
        project_id=project_id, scope=scope, source_kind="markdown" if filename.lower().endswith(".md") else "txt",
        text=text, filename=filename, source_version=source_version, revision_id=revision_id,
    ))


async def _import(db: AsyncSession, owner_id: str, data: ImportRequest) -> ImportPreview:
    binding = await _binding(db, owner_id, data.project_id)
    library = await _library(db, owner_id, binding.revision_id, lock=True)
    if any(expected is not None and expected != actual for expected, actual in (
        (data.revision_id, binding.revision_id), (data.edition, library.edition), (data.title, library.title),
    )):
        raise HTTPException(409, "Source does not match the bound edition")
    hit = SourceHit(title=library.title, edition=library.edition, location=data.filename or data.source_kind,
                    permission="private", source_version=data.source_version, text=data.text)
    previews = await _store(db, library, binding.revision_id, [(data.source_kind, hit)],
                            binding if data.scope == "project" else None)
    return previews[0]


async def ingest_hits(
    db: AsyncSession, owner_id: str, revision_id: str, hits: list[SourceHit],
) -> list[ImportPreview]:
    """Trusted adapter only. One refresh creates at most one child revision."""
    library = await _library(db, owner_id, revision_id, lock=True)
    # Dedup keys include the base revision. Don't import an inherited passage
    # again or silently reintroduce a withdrawn version through another branch.
    ancestors = lineage(library.id, revision_id)
    seen = defaultdict(set)
    withdrawn = set()
    rows = await db.execute(
        select(CanonSource.location, CanonSource.source_version, CanonSource.revoked,
               CanonSource.revision_id, CanonSource.dedup_key)
        .join(CanonRevision, CanonRevision.id == CanonSource.revision_id)
        .where(CanonRevision.library_id == library.id, CanonSource.owner_id == owner_id,
               CanonSource.source_kind == "licensed", CanonSource.project_id.is_(None),
               CanonSource.revoked | CanonSource.candidate_revision_id.in_(select(ancestors.c.id)))
    )
    for location, version, revoked, base, key in rows:
        if revoked:
            withdrawn.add((location, version))
        else:
            seen[location, version].add((base, key))
    sources = []
    for hit in hits:
        if hit.title != library.title or hit.edition != library.edition:
            raise HTTPException(409, "Source does not match the selected edition")
        address = hit.location, hit.source_version
        if not hit.text.strip() or address in withdrawn:
            continue
        if any(_key(owner_id, None, base, "licensed", hit) == key for base, key in seen[address]):
            continue
        _check_text(hit.text)
        sources.append(("licensed", hit))
    return await _store(db, library, revision_id, sources, None)


def _key(owner_id, project_id, revision_id, kind, hit):
    # A model reply, a personal opinion and a citation cannot impersonate each other.
    values = [owner_id, project_id, revision_id, kind, hit.source_version, hit.text]
    if kind == "licensed":
        values.extend([hit.location, hit.permission, sorted(hit.entities.items()), hit.section,
                       hit.valid_until, sorted(set(hit.knowers))])
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


async def _store(
    db: AsyncSession, library: CanonLibrary, revision_id: str, sources: list[tuple[str, SourceHit]],
    binding: ProjectBinding | None,
) -> list[ImportPreview]:
    if not sources:
        return []
    project_id = binding.project_id if binding else None
    previews = {}
    candidate = None
    previous = await revision_evidence(db, library.owner_id, revision_id)
    rules = [] if not project_id else (await db.scalars(
        select(ProjectRule).where(ProjectRule.project_id == project_id, ProjectRule.locked)
    )).all()
    if project_id:
        applied = await db.scalars(select(CanonSource.preview).where(
            CanonSource.owner_id == library.owner_id, CanonSource.project_id == project_id,
            CanonSource.applied, ~CanonSource.revoked,
        ))
        for snapshot in applied:
            previous.extend(ImportPreview.model_validate(snapshot).evidence)
    for kind, hit in sources:
        key = _key(library.owner_id, project_id, revision_id, kind, hit)
        if key in previews:
            continue
        existing = await db.scalar(select(CanonSource).where(CanonSource.dedup_key == key))
        if existing:
            if existing.revoked:
                raise HTTPException(409, "Source revoked")
            preview = ImportPreview.model_validate(existing.preview)
            if binding and preview.state_version != binding.state_version:
                latest = await _latest_refresh(db, existing.id)
                if not existing.applied and (latest is None or latest.state_version != binding.state_version):
                    latest = ProjectImportRefresh(source_id=existing.id, state_version=binding.state_version,
                                                  conflicts=_conflicts(previous, preview.evidence, rules))
                    db.add(latest)
                    await db.flush()
                if latest:
                    preview = _refreshed(preview, latest)
            previews[key] = preview
            continue

        claims, unknown = ([], [hit.text]) if kind == "model" else extract(hit.text, hit.section)
        if claims and not project_id and not candidate:
            candidate = CanonRevision(library_id=library.id, parent_id=revision_id, status="candidate")
            db.add(candidate)
            await db.flush()
        source = CanonSource(
            id=generate_ulid(), owner_id=library.owner_id, project_id=project_id, revision_id=revision_id,
            candidate_revision_id=candidate.id if candidate and claims else None, dedup_key=key,
            source_kind=kind, source_version=hit.source_version, text=hit.text, location=hit.location,
            fetched_at=datetime.now(UTC), permission=hit.permission,
        )
        preview = ImportPreview(import_id=source.id, scope="project" if project_id else "library",
                                revision_id=revision_id, source_kind=kind, unverified=unknown,
                                state_version=binding.state_version if binding else None,
                                candidate_revision_id=source.candidate_revision_id)
        await _ground(db, library.id, source, hit, claims, preview)
        preview.conflicts = _conflicts(previous, preview.evidence, rules)
        previous.extend(preview.evidence)
        source.preview = preview.model_dump(mode="json")
        db.add(source)
        await db.flush()
        db.add_all(CanonEvidence(id=e.id, fact_id=e.fact_id, source_id=source.id, paragraph=e.paragraph,
                                 start=e.start, end=e.end) for e in preview.evidence)
        await db.flush()
        previews[key] = preview
    return list(previews.values())


async def _ground(db, library_id, source, hit, claims: list[Claim], preview):
    entities = {}
    facts = {}
    if hit.entities:
        entities = {e.external_id: e for e in await db.scalars(
            select(CanonEntity).where(CanonEntity.library_id == library_id,
                                      CanonEntity.external_id.in_(hit.entities.values()))
        )}
        for fact in await db.scalars(select(CanonFact).where(
            CanonFact.subject_id.in_([e.id for e in entities.values()]),
        )):
            facts[(fact.subject_id, fact.field, fact.value, fact.valid_from,
                   fact.valid_until, tuple(fact.knowers))] = fact

    additions = []
    knowers = sorted(set(hit.knowers))
    for claim in claims:
        external = hit.entities.get(claim.name)
        if external is not None and (
            not external or len(external) > 200 or external in entities and entities[external].name != claim.name
        ):
            raise HTTPException(409, "Source entity does not match")
        if hit.valid_until is not None and hit.valid_until < claim.section:
            raise HTTPException(422, "Invalid fact interval")
        # Distinct declarations with identical names never establish identity.
        if not external or external not in entities:
            entity = CanonEntity(id=generate_ulid(), library_id=library_id, name=claim.name,
                                 project_id=source.project_id, external_id=external)
            db.add(entity)
            entities[external] = entity
        entity = entities[external]
        key = (entity.id, claim.field, claim.value, claim.section, hit.valid_until, tuple(knowers))
        if key not in facts:
            fact = CanonFact(id=generate_ulid(), subject_id=entity.id, field=claim.field, value=claim.value,
                             valid_from=claim.section, valid_until=hit.valid_until, knowers=knowers)
            facts[key] = fact
            additions.append(fact)
        fact = facts[key]
        preview.evidence.append(EvidenceItem(
            id=generate_ulid(), fact_id=fact.id, name=claim.name, subject_id=entity.id,
            field=fact.field, value=fact.value, valid_from=fact.valid_from, valid_until=fact.valid_until,
            knowers=fact.knowers, source_id=source.id, source_kind=source.source_kind,
            source_version=source.source_version, location=source.location, permission=source.permission,
            fetched_at=source.fetched_at, paragraph=claim.paragraph, start=claim.start, end=claim.end,
            quote=source.text[claim.start:claim.end],
        ))
        if source.project_id:
            preview.proposed_rules.append(ProposedRule(subject_id=entity.id, field=claim.field,
                                                       value=claim.value, valid_from=claim.section))
    await db.flush()
    db.add_all(additions)


def _conflicts(previous: list[EvidenceItem], current: list[EvidenceItem], rules) -> list[str]:
    """One example per conflicting property, even for large repeated excerpts."""
    conflicts = set()
    names = defaultdict(set)
    aliases = defaultdict(set)
    values = defaultdict(dict)
    world_fields = {"world_rule", "timeline"}
    for item in [*previous, *current]:
        if item.field not in world_fields:
            names[item.name].add(item.subject_id)
        if item.field == "alias":
            aliases[item.value].add(item.subject_id)
        values[item.name, item.field][item.value, item.valid_from, item.valid_until] = None
    reported = set()
    for item in current:
        if item.field not in world_fields and len(names[item.name]) > 1:
            conflicts.add(f"{item.name}：同名，需确认身份")
        key = item.name, item.field
        if key not in reported:
            for value, start, end in values[key]:
                if (item.value != value and (end is None or item.valid_from <= end)
                        and (item.valid_until is None or start <= item.valid_until)):
                    conflicts.add(f"{item.name} {item.field}：{value} / {item.value}")
                    reported.add(key)
                    break
        if item.field == "alias" and (item.value in names or len(aliases[item.value]) > 1):
            conflicts.add(f"{item.name}：别名可能匹配 {item.value}")
        for rule in rules:
            if rule.subject_id == item.name and rule.field == item.field and rule.value != item.value:
                conflicts.add(f"{item.name} {item.field}：已锁定 {rule.value} / {item.value}")
    return sorted(conflicts)


async def _latest_refresh(db: AsyncSession, source_id: str) -> ProjectImportRefresh | None:
    return await db.scalar(select(ProjectImportRefresh).where(ProjectImportRefresh.source_id == source_id)
                           .order_by(ProjectImportRefresh.state_version.desc()).limit(1))


def _refreshed(preview: ImportPreview, refresh: ProjectImportRefresh) -> ImportPreview:
    return preview.model_copy(update=dict(import_id=refresh.id, state_version=refresh.state_version,
                                          conflicts=refresh.conflicts))


async def get_import(
    db: AsyncSession, owner_id: str, import_id: str, *, lock=False,
) -> tuple[CanonSource, ImportPreview]:
    refresh = await db.scalar(select(ProjectImportRefresh).join(CanonSource)
                              .where(ProjectImportRefresh.id == import_id, CanonSource.owner_id == owner_id))
    source_id = refresh.source_id if refresh else import_id
    query = select(CanonSource).where(CanonSource.id == source_id, CanonSource.owner_id == owner_id)
    if lock:
        # NO KEY UPDATE keeps concurrent preview refresh FK checks compatible.
        query = query.with_for_update(key_share=True).execution_options(populate_existing=True)
    source = await db.scalar(query)
    if not source or source.revoked:
        raise HTTPException(404, "Import not found")
    await _library(db, owner_id, source.revision_id)
    if source.project_id:
        binding = await _binding(db, owner_id, source.project_id)
        if binding.revision_id != source.revision_id:
            raise HTTPException(409, "Project revision changed")
    preview = ImportPreview.model_validate(source.preview)
    return source, _refreshed(preview, refresh) if refresh else preview


async def apply_import(db: AsyncSession, owner_id: str, import_id: str) -> ImportPreview:
    source, preview = await get_import(db, owner_id, import_id, lock=True)
    if source.applied:
        latest = await _latest_refresh(db, source.id)
        if latest and latest.id != import_id:
            raise HTTPException(409, "Project rules changed since preview")
        return preview
    if not source.project_id or not preview.proposed_rules or preview.conflicts:
        raise HTTPException(409, "Expected unambiguous project rules")
    binding = await db.get(ProjectBinding, source.project_id)
    if binding.state_version != preview.state_version:
        raise HTTPException(409, "Project rules changed since preview")
    db.add_all(ProjectRule(project_id=source.project_id, **rule.model_dump()) for rule in preview.proposed_rules)
    binding.state_version += 1
    source.applied = True
    await db.flush()
    return preview
