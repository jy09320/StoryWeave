from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import AIRuntimeSetting
from app.models.user import User
from app.services.byok import MISSING_KEY, STALE_CONFIG, endpoint, job_config


def mask_api_key(api_key: str | None) -> str | None:
    if not api_key:
        return None
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return f"{api_key[:4]}***{api_key[-4:]}"


async def _lock_owner(db, owner_id):
    # Serialize destination edits with key replacements, activation and deletion.
    if not await db.scalar(select(User.id).filter_by(id=owner_id, is_active=True).with_for_update()):
        raise HTTPException(403, "账号不可用。")


async def _save(db, config):
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "配置名称已存在，请更换名称。") from None
    await db.refresh(config)
    return config


class RuntimeAIConfigService:
    async def get_active_setting(self, db: AsyncSession, owner_id: str) -> AIRuntimeSetting | None:
        result = await db.execute(
            select(AIRuntimeSetting).execution_options(populate_existing=True)
            .where(AIRuntimeSetting.owner_id == owner_id, AIRuntimeSetting.is_active.is_(True))
            .order_by(AIRuntimeSetting.updated_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_config_by_id(self, db: AsyncSession, config_id: str, owner_id: str) -> AIRuntimeSetting | None:
        result = await db.execute(
            select(AIRuntimeSetting).execution_options(populate_existing=True)
            .where(AIRuntimeSetting.id == config_id, AIRuntimeSetting.owner_id == owner_id)
        )
        return result.scalar_one_or_none()

    async def list_configs(self, db: AsyncSession, owner_id: str) -> list[AIRuntimeSetting]:
        result = await db.execute(
            select(AIRuntimeSetting).execution_options(populate_existing=True)
            .where(AIRuntimeSetting.owner_id == owner_id)
            .order_by(AIRuntimeSetting.is_active.desc(), AIRuntimeSetting.updated_at.desc())
        )
        return list(result.scalars().all())

    async def reference(self, db, owner_id: str) -> dict:
        config = await self.get_active_setting(db, owner_id)
        if not config or not config.api_key:
            return {}
        return {"id": config.id, "updated": config.updated_at.isoformat()}

    async def get_effective_config(self, db: AsyncSession, owner_id: str, config_id: str | None = None) -> dict:
        if config_id is not None:
            config = await self.get_config_by_id(db, config_id, owner_id)
            if not config:
                raise HTTPException(404, "Config not found")
        else:
            config = await self.get_active_setting(db, owner_id)
        pinned = job_config.get()
        if pinned is not None:
            if not pinned:
                raise HTTPException(400, MISSING_KEY)
            if (not config or config.id != pinned["id"] or config.updated_at.isoformat() != pinned["updated"]
                    or not await db.scalar(select(User.id).filter_by(id=owner_id, is_active=True))):
                raise HTTPException(409, STALE_CONFIG)
        key = (config.api_key or "").strip() if config else None
        return {
            "provider": config.provider if config else "openai",
            "model_id": config.model_id if config else "gpt-4o",
            "base_url": config.base_url if config else None,
            "api_key": key or None,
            "api_key_masked": mask_api_key(key),
            "source": "database" if config else "unconfigured",
            "updated_at": config.updated_at if config else None,
        }

    @staticmethod
    def _apply(config, *, provider, model_id, base_url, api_key, clear_api_key, address_supplied):
        if api_key and clear_api_key:
            raise HTTPException(400, "清除和替换 Key 不能同时进行。")
        provider = provider or config.provider
        switched = provider != config.provider
        address = base_url if address_supplied or switched else config.base_url
        if address:
            address = endpoint(provider, address)
        if (switched or address != config.base_url) and config.api_key and not api_key and not clear_api_key:
            raise HTTPException(400, "更换服务商或地址时请重新填写 Key，或明确清除原 Key。")
        config.provider = provider
        config.base_url = address
        config.model_id = model_id or config.model_id
        config.api_key = None if clear_api_key else api_key or config.api_key

    async def create_config(
        self,
        db: AsyncSession,
        *,
        owner_id: str,
        name: str,
        provider: str,
        model_id: str,
        base_url: str | None,
        api_key: str | None,
    ) -> AIRuntimeSetting:
        await _lock_owner(db, owner_id)
        if base_url:
            base_url = endpoint(provider, base_url)
        is_first = await self.get_active_setting(db, owner_id) is None

        new_config = AIRuntimeSetting(
            owner_id=owner_id,
            name=name,
            provider=provider,
            model_id=model_id,
            base_url=base_url,
            api_key=api_key,
            is_active=is_first,
        )
        db.add(new_config)
        return await _save(db, new_config)

    async def update_config(
        self,
        db: AsyncSession,
        *,
        config_id: str,
        owner_id: str,
        name: str | None = None,
        provider: str | None = None,
        model_id: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        clear_api_key: bool = False,
        address_supplied: bool = False,
    ) -> AIRuntimeSetting | None:
        await _lock_owner(db, owner_id)
        config = await self.get_config_by_id(db, config_id, owner_id)
        if not config:
            return None

        if name is not None:
            config.name = name
        self._apply(config, provider=provider, model_id=model_id, base_url=base_url, api_key=api_key,
                    clear_api_key=clear_api_key, address_supplied=address_supplied or base_url is not None)
        return await _save(db, config)

    async def delete_config(self, db: AsyncSession, *, config_id: str, owner_id: str) -> bool:
        await _lock_owner(db, owner_id)
        config = await self.get_config_by_id(db, config_id, owner_id)
        if not config:
            return False

        await db.delete(config)
        await db.commit()
        return True

    async def set_active(self, db: AsyncSession, *, config_id: str, owner_id: str) -> AIRuntimeSetting | None:
        await _lock_owner(db, owner_id)
        config = await self.get_config_by_id(db, config_id, owner_id)
        if not config:
            return None

        await db.execute(
            update(AIRuntimeSetting)
            .where(AIRuntimeSetting.owner_id == owner_id, AIRuntimeSetting.is_active.is_(True))
            .values(is_active=False)
        )

        config.is_active = True
        return await _save(db, config)

    async def save_active_setting(
        self,
        db: AsyncSession,
        *,
        owner_id: str,
        provider: str,
        model_id: str,
        base_url: str | None,
        api_key: str | None,
        clear_api_key: bool = False,
        address_supplied: bool = True,
    ) -> AIRuntimeSetting:
        await _lock_owner(db, owner_id)
        current = await self.get_active_setting(db, owner_id)
        if not current:
            if clear_api_key:
                raise HTTPException(400, "当前没有可清除的配置。")
            return await self.create_config(db, owner_id=owner_id, name="默认配置", provider=provider,
                                            model_id=model_id, base_url=base_url, api_key=api_key)
        self._apply(current, provider=provider, model_id=model_id, base_url=base_url,
                    api_key=api_key, clear_api_key=clear_api_key, address_supplied=address_supplied)
        return await _save(db, current)


runtime_ai_config_service = RuntimeAIConfigService()
