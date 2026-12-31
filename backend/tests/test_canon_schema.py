import asyncio

import pytest
from alembic import command
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.init_db import _build_alembic_config, _ensure_alembic_version_capacity, init_db
from app.models import Chapter, Project, User

pytestmark = pytest.mark.asyncio
CANON_TABLES = {"canon_libraries", "canon_revisions", "project_bindings", "project_rules"}


async def _tables(engine):
    async with engine.connect() as conn:
        return await conn.run_sync(lambda sync: set(inspect(sync).get_table_names()))


async def _assert_legacy_data(engine):
    async with AsyncSession(engine) as db:
        assert await db.scalar(select(func.count()).select_from(Project)) == 1
        assert await db.scalar(select(func.count()).select_from(Chapter)) == 1
        restored = await db.scalar(select(Project.source_work))
        assert restored == "海灯纪"


@pytest.mark.parametrize("baseline", ["0011", "unversioned", "empty"])
async def test_library_owner_and_legacy_upgrade(isolated_engine, baseline):
    engine = isolated_engine
    config = _build_alembic_config()
    if baseline != "empty":
        await _ensure_alembic_version_capacity(engine)
        await asyncio.to_thread(command.upgrade, config, "0011")
        async with AsyncSession(engine) as db:
            db.add(Project(title="旧故事", source_work="海灯纪", chapters=[Chapter(title="旧章")]))
            await db.commit()
        if baseline == "unversioned":
            async with engine.begin() as conn:
                await conn.execute(text("DROP TABLE alembic_version"))
                await conn.execute(text("ALTER TABLE projects DROP COLUMN owner_id"))

    await init_db(engine)
    assert CANON_TABLES <= await _tables(engine)
    if baseline == "empty":
        return

    await _assert_legacy_data(engine)
    async with AsyncSession(engine) as db:
        legacy = await db.scalar(select(Project))
        assert legacy.binding is None

    if baseline == "0011":
        await asyncio.to_thread(command.downgrade, config, "0011")
        assert CANON_TABLES.isdisjoint(await _tables(engine))
        await _assert_legacy_data(engine)
        await asyncio.to_thread(command.upgrade, config, "0012")
        assert CANON_TABLES <= await _tables(engine)
        await _assert_legacy_data(engine)


async def test_same_title_is_private_and_revisions_stay_in_one_library(db, accounts, haiden):
    from app.models import CanonLibrary, CanonRevision

    a, b, animation = [
        CanonLibrary(owner_id=user.id, title=haiden["title"], edition=edition)
        for user, edition in ((accounts[0], "小说版"), (accounts[1], "小说版"), (accounts[0], "动画版"))
    ]
    db.add_all([a, b, animation])
    await db.flush()
    assert a.owner_id != b.owner_id and a.id != b.id
    assert a.id != animation.id
    original = CanonRevision(library_id=a.id, status="empty")
    db.add(original)
    await db.flush()
    db.add(CanonRevision(library_id=a.id, parent_id=original.id, status="confirmed"))
    await db.flush()
    for other in (b, animation):
        with pytest.raises(IntegrityError):
            async with db.begin_nested():
                db.add(CanonRevision(library_id=other.id, parent_id=original.id, status="confirmed"))
                await db.flush()


async def test_project_binding_and_deletion_boundaries(db, accounts):
    from app.models import CanonLibrary, CanonRevision, ProjectBinding, ProjectRule

    owner = accounts[0].id
    library = CanonLibrary(owner_id=owner, title="海灯纪", edition="小说版")
    a, b = [Project(owner_id=owner, title=name, source_work="海灯纪") for name in ("A", "B")]
    db.add_all([library, a, b])
    await db.flush()
    revision = CanonRevision(library_id=library.id, status="confirmed")
    db.add(revision)
    await db.flush()
    for project in (a, b):
        db.add(ProjectBinding(project_id=project.id, revision_id=revision.id, canon_cutoff=3))
    db.add(ProjectRule(project_id=a.id, subject_id="keeper", field="fate", value="幸存",
                       valid_from=3, locked=True))
    await db.commit()
    await db.refresh(a, ["binding"])
    assert a.binding.revision_id == revision.id
    assert inspect(Project).relationships.binding.viewonly
    second = CanonRevision(library_id=library.id, parent_id=revision.id, status="confirmed")
    db.add(second)
    await db.flush()
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            await db.execute(ProjectBinding.__table__.insert().values(project_id=a.id, revision_id=second.id))

    await db.execute(delete(Project).where(Project.id == a.id))
    assert await db.scalar(select(CanonLibrary.id)) == library.id
    assert await db.scalar(select(ProjectRule.id)) is None
    assert await db.scalar(select(ProjectBinding.project_id)) == b.id
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            await db.execute(delete(CanonLibrary).where(CanonLibrary.id == library.id))
    db.expire_all()
    restored = await db.scalar(select(Project))
    assert restored.source_work == "海灯纪"
    assert restored.binding is not None

    await db.execute(delete(User).where(User.id == owner))
    assert await db.scalar(select(ProjectBinding.project_id)) is None
    assert await db.scalar(select(CanonLibrary.id)) is None
