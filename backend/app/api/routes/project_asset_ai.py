"""Project asset AI routes: file upload, world-setting analyze/apply, character analyze/apply, chat."""
import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.project import Character, Project, ProjectCharacter, WorldSetting
from app.models.user import User
from app.schemas.canon import ImportPreview, ImportRequest
from app.schemas.chat import AssetChatRequest
from app.schemas.project_asset_ai import (
    ApplyAction,
    ApplyChaptersRequest,
    ApplyChaptersResponse,
    ProjectAssetFileUploadResponse,
    ToolCallResult,
    UnifiedAssistantRequest,
    UnifiedAssistantResponse,
    WorldSettingAnalyzeRequest,
    WorldSettingAnalyzeResponse,
    WorldSettingApplyRequest,
    CharacterAnalyzeRequest,
    CharacterAnalyzeResponse,
    CharacterApplyRequest,
    CharacterApplyResponse,
)
from app.services.canon_ingest import ingest, ingest_upload
from app.services.canon_sources import decode_upload
from app.services.story_revisions import lock_story, register_empty_chapters
from app.services.langchain_agent.orchestrator import agent_orchestrator

router = APIRouter()

# ---------------------------------------------------------------------------
# In-memory file store (session-scoped, no persistence needed for phase 1)
# ---------------------------------------------------------------------------
_file_store: dict[tuple[str, str, str], str] = {}  # legacy unbound projects only


@router.post("/{project_id}/ai-assets/files", response_model=ProjectAssetFileUploadResponse | ImportPreview)
async def upload_project_asset_file(
    project_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = await db.get(Project, project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.binding:
        preview = await ingest_upload(db, current_user.id, project_id, file)
        await db.commit()
        return preview
    filename = file.filename or ""
    text = (await decode_upload(file)).strip()

    import tiktoken
    try:
        enc = tiktoken.get_encoding("cl100k_base")
        token_estimate = len(enc.encode(text))
    except Exception:
        token_estimate = len(text) // 4

    file_id = str(uuid.uuid4())
    _file_store[current_user.id, project_id, file_id] = text

    return ProjectAssetFileUploadResponse(
        file_id=file_id,
        filename=filename,
        extracted_text=text,
        preview=text[:500],
        token_estimate=token_estimate,
    )


# ---------------------------------------------------------------------------
# World setting analyze (LangChain fixed chain → streaming via SSE)
# ---------------------------------------------------------------------------

@router.post("/{project_id}/ai-assets/world-setting/analyze", response_model=WorldSettingAnalyzeResponse)
async def analyze_world_setting(
    project_id: str,
    data: WorldSettingAnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project)
        .options(
            selectinload(Project.project_characters).selectinload(ProjectCharacter.character),
            selectinload(Project.world_setting),
        )
        .where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    source_parts: list[str] = []
    if data.source_text:
        source_parts.append(data.source_text.strip())
    for fid in (data.file_ids or []):
        stored = _file_store.get((current_user.id, project_id, fid))
        if stored:
            source_parts.append(stored)
    combined_source = "\n\n".join(source_parts) if source_parts else None

    try:
        response = await agent_orchestrator.analyze_world_setting(
            db=db,
            project=project,
            owner_id=current_user.id,
            message=data.message,
            source_text=combined_source,
            command=data.command,
            guidance=data.guidance,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI analysis failed: {exc}") from exc

    return response


# ---------------------------------------------------------------------------
# World setting apply (confirm-write)
# ---------------------------------------------------------------------------

@router.post("/{project_id}/ai-assets/world-setting/apply")
async def apply_world_setting_patch(
    project_id: str,
    data: WorldSettingApplyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = await db.get(Project, project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await db.execute(
        select(WorldSetting)
        .join(Project, Project.id == WorldSetting.project_id)
        .where(WorldSetting.project_id == project_id, Project.owner_id == current_user.id)
    )
    world_setting = result.scalar_one_or_none()

    patch = data.patch
    world_setting_updated = False

    if not world_setting:
        world_setting = WorldSetting(
            project_id=project_id,
            **{field: value for field, value in patch.model_dump().items() if value is not None},
        )
        db.add(world_setting)
        world_setting_updated = True
    else:
        for field, value in patch.model_dump().items():
            if value is not None and getattr(world_setting, field) != value:
                setattr(world_setting, field, value)
                world_setting_updated = True

    await db.commit()
    await db.refresh(world_setting)

    return {"world_setting_updated": world_setting_updated, "world_setting": world_setting}


# ---------------------------------------------------------------------------
# Character analyze
# ---------------------------------------------------------------------------

@router.post("/{project_id}/ai-assets/characters/analyze", response_model=CharacterAnalyzeResponse)
async def analyze_characters(
    project_id: str,
    data: CharacterAnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project)
        .options(
            selectinload(Project.project_characters).selectinload(ProjectCharacter.character),
            selectinload(Project.world_setting),
        )
        .where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    source_parts: list[str] = []
    if data.source_text:
        source_parts.append(data.source_text.strip())
    for fid in (data.file_ids or []):
        stored = _file_store.get((current_user.id, project_id, fid))
        if stored:
            source_parts.append(stored)
    combined_source = "\n\n".join(source_parts) if source_parts else None

    try:
        response = await agent_orchestrator.analyze_characters(
            db=db,
            project=project,
            owner_id=current_user.id,
            message=data.message,
            source_text=combined_source,
            command=data.command,
            guidance=data.guidance,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI analysis failed: {exc}") from exc

    return response


# ---------------------------------------------------------------------------
# Character apply (confirm-write)
# ---------------------------------------------------------------------------

@router.post("/{project_id}/ai-assets/characters/apply", response_model=CharacterApplyResponse | ImportPreview)
async def apply_character_patch(
    project_id: str,
    data: CharacterApplyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project)
        .options(
            selectinload(Project.project_characters).selectinload(ProjectCharacter.character),
        )
        .where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.binding:
        lines = []
        for action in data.actions:
            details = action.model_dump(exclude_none=True, exclude={"action", "name"})
            value = "，".join(f"{field}={value}" for field, value in details.items())
            lines.append(f"{action.name}：{value or action.name}")
        if not lines:
            raise HTTPException(422, "Expected character details")
        preview = await ingest(db, current_user.id, ImportRequest(
            project_id=project_id, source_kind="personal", text="\n".join(lines),
        ))
        await db.commit()
        return preview

    linked_by_name = {
        item.character.name.strip().lower(): item
        for item in project.project_characters
        if item.character and item.character.name.strip()
    }

    max_sort = max((item.sort_order for item in project.project_characters), default=0)
    applied: list[str] = []
    errors: list[str] = []

    for action in data.actions:
        name = action.name.strip()
        normalized = name.lower()
        try:
            if action.action == "create_and_attach":
                char = Character(
                    owner_id=current_user.id,
                    name=name,
                    alias=action.alias,
                    description=action.description,
                    profile=action.profile,
                    personality=action.personality,
                    background=action.background,
                    relationship_notes=action.relationship_notes,
                    tags=action.tags,
                )
                db.add(char)
                await db.flush()
                max_sort += 1
                link = ProjectCharacter(
                    project_id=project_id,
                    character_id=char.id,
                    role_label=action.role_label,
                    summary=action.summary,
                    sort_order=max_sort,
                )
                db.add(link)
                await db.flush()
                applied.append(f"已创建并绑定角色：{name}")

            elif action.action == "update_project_character":
                existing_link = linked_by_name.get(normalized)
                if not existing_link:
                    errors.append(f"角色未找到：{name}")
                    continue
                if action.role_label is not None:
                    existing_link.role_label = action.role_label
                if action.summary is not None:
                    existing_link.summary = action.summary
                char = existing_link.character
                for field in ("alias", "description", "profile", "personality", "background", "relationship_notes", "tags"):
                    val = getattr(action, field, None)
                    if val is not None:
                        setattr(char, field, val)
                applied.append(f"已更新角色：{name}")

            else:
                errors.append(f"未知动作类型：{action.action}（角色：{name}）")

        except Exception as exc:
            errors.append(f"处理 {name} 时出错：{exc}")

    await db.commit()

    return CharacterApplyResponse(applied=applied, errors=errors)


# ---------------------------------------------------------------------------
# Conversational chat endpoint (SSE streaming, LangGraph ReAct agent)
# ---------------------------------------------------------------------------

def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/{project_id}/ai-assets/chat")
async def asset_chat(
    project_id: str,
    data: AssetChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Project)
        .options(
            selectinload(Project.project_characters).selectinload(ProjectCharacter.character),
            selectinload(Project.world_setting),
        )
        .where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Combine file contents into the user message
    file_parts: list[str] = []
    for fid in (data.file_ids or []):
        stored = _file_store.get((current_user.id, project_id, fid))
        if stored:
            file_parts.append(stored)

    user_message = data.message
    if file_parts:
        user_message = user_message + "\n\n" + "\n\n".join(file_parts) if user_message else "\n\n".join(file_parts)

    async def event_generator():
        from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
        from langchain_openai import ChatOpenAI
        from langchain_anthropic import ChatAnthropic

        from app.services.ai_service import ai_service
        from app.services.langchain_agent.graph import build_graph
        from app.services.langchain_agent.session_store import get_history, save_history
        from app.services.langchain_agent.tools.tool_definitions import make_asset_tools

        # Load session history
        history = get_history(data.session_id)

        # Build tools with db/project injected
        tools = make_asset_tools(db=db, project=project)

        # Build LLM instance from runtime config
        try:
            runtime = await ai_service.resolve_runtime_config(db, None, None, current_user.id)
        except Exception as exc:
            yield _sse("error", {"error": f"AI 配置加载失败：{exc}"})
            return

        provider = str(runtime["provider"])
        model_id = str(runtime["model_id"])
        api_key = runtime.get("api_key")
        base_url = runtime.get("base_url")

        if provider == "anthropic":
            llm = ChatAnthropic(
                model=model_id,
                api_key=api_key,
                base_url=base_url,
                temperature=0.6,
                max_tokens=4096,
            )
        else:
            llm = ChatOpenAI(
                model=model_id,
                api_key=api_key,
                base_url=base_url,
                temperature=0.6,
                max_tokens=4096,
            )

        graph = build_graph(data.asset_type, tools, llm)

        new_messages = list(history) + [HumanMessage(content=user_message)]
        current_ai_text = ""
        tool_call_count = 0
        max_tool_calls = 4

        try:
            async for event in graph.astream_events(
                {"messages": new_messages},
                version="v2",
                config={"recursion_limit": 8},
            ):
                kind = event.get("event")
                name = event.get("name", "")

                # Stream AI text tokens
                if kind == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk")
                    if chunk:
                        content = getattr(chunk, "content", None) or ""
                        if isinstance(content, list):
                            # Anthropic-style content blocks
                            for block in content:
                                if isinstance(block, dict) and block.get("type") == "text":
                                    text = block.get("text", "")
                                    if text:
                                        current_ai_text += text
                                        yield _sse("text", {"content": text})
                        elif isinstance(content, str) and content:
                            current_ai_text += content
                            yield _sse("text", {"content": content})

                # Tool call start
                elif kind == "on_tool_start":
                    tool_call_count += 1
                    if tool_call_count > max_tool_calls:
                        yield _sse("error", {"error": "AI 助手连续调用工具次数过多，已停止本次生成。请改成更具体的指令后重试。"})
                        return
                    tool_input = event.get("data", {}).get("input", {})
                    yield _sse("tool_call", {"name": name, "args": tool_input})

                # Tool call end — detect draft_ready
                elif kind == "on_tool_end":
                    tool_output = event.get("data", {}).get("output", "")
                    # LangGraph wraps tool output in a ToolMessage; extract content string
                    if hasattr(tool_output, "content"):
                        output_str = tool_output.content
                        if isinstance(output_str, list):
                            output_str = " ".join(
                                block.get("text", "") if isinstance(block, dict) else str(block)
                                for block in output_str
                            )
                    else:
                        output_str = str(tool_output)

                    if name in ("draft_world_setting_update", "draft_character_actions"):
                        try:
                            payload = json.loads(output_str)
                            if name == "draft_world_setting_update":
                                yield _sse("draft_ready", {
                                    "asset_type": "world_setting",
                                    "patch": payload.get("patch"),
                                    "actions": None,
                                    "notes": payload.get("notes", []),
                                    "applied_sources": payload.get("applied_sources", []),
                                })
                            else:
                                yield _sse("draft_ready", {
                                    "asset_type": "project_character",
                                    "patch": None,
                                    "actions": payload.get("actions"),
                                    "notes": payload.get("notes", []),
                                })
                        except Exception as draft_exc:
                            logging.warning("draft_ready parse failed for tool %s: %s | output: %.300s", name, draft_exc, output_str)
                            yield _sse("error", {"error": f"AI 生成建议时出现问题，请重试（{draft_exc}）"})

        except Exception as exc:
            yield _sse("error", {"error": str(exc)})
            return

        # Save updated history: append new human + final AI message
        final_messages = new_messages + [AIMessage(content=current_ai_text or "")]
        save_history(data.session_id, final_messages)

        yield _sse("done", {})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Unified AI assistant (chat + apply-chapters)
# ---------------------------------------------------------------------------

@router.post("/{project_id}/ai-assistant/chat", response_model=UnifiedAssistantResponse)
async def unified_assistant_chat(
    project_id: str,
    req: UnifiedAssistantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """统一对话端点，自动识别意图并调用对应工具。"""
    result = await db.execute(
        select(Project)
        .options(
            selectinload(Project.project_characters).selectinload(ProjectCharacter.character),
            selectinload(Project.world_setting),
        )
        .where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Combine file contents
    file_parts: list[str] = []
    for fid in (req.file_ids or []):
        stored = _file_store.get((current_user.id, project_id, fid))
        if stored:
            file_parts.append(stored)

    user_message = req.message
    if file_parts:
        user_message = user_message + "\n\n" + "\n\n".join(file_parts) if user_message else "\n\n".join(file_parts)

    # Create unified tools
    from app.services.langchain_agent.tools.tool_definitions import make_unified_tools
    tools = make_unified_tools(db=db, project=project)

    # Build LLM
    from app.services.ai_service import ai_service
    from app.services.langchain_agent.graph import build_unified_graph
    from langchain_core.messages import HumanMessage

    try:
        runtime = await ai_service.resolve_runtime_config(db, req.model_provider, req.model_id, current_user.id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI 配置加载失败：{exc}")

    provider = str(runtime["provider"])
    model_id = str(runtime["model_id"])
    api_key = runtime.get("api_key")
    base_url = runtime.get("base_url")

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        llm = ChatAnthropic(model=model_id, api_key=api_key, base_url=base_url, temperature=0.6, max_tokens=4096)
    else:
        from langchain_openai import ChatOpenAI
        llm = ChatOpenAI(model=model_id, api_key=api_key, base_url=base_url, temperature=0.6, max_tokens=4096)

    graph = build_unified_graph(tools, llm)

    # Execute agent
    messages = [HumanMessage(content=user_message)]
    result = await graph.ainvoke({"messages": messages})

    # Extract results
    reply = ""
    tool_calls = []

    for msg in result["messages"]:
        if hasattr(msg, "content") and msg.content:
            if msg.type == "ai":
                reply = msg.content
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls.append(ToolCallResult(
                    tool_name=tc["name"],
                    result=tc.get("args", {}),
                    status="success",
                ))

    return UnifiedAssistantResponse(
        reply=reply,
        tool_calls=tool_calls,
        apply_actions=[],
    )


@router.post("/{project_id}/ai-assistant/apply-chapters", response_model=ApplyChaptersResponse)
async def apply_chapters(
    project_id: str,
    req: ApplyChaptersRequest,
    expected_version: int | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """批量创建章节。"""
    project = await db.get(Project, project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Project not found")

    from app.models.project import Chapter
    binding = await lock_story(db, current_user.id, project_id, expected_version) if project.binding else None
    if binding:
        max_order = await db.scalar(select(Chapter.order_index).filter_by(project_id=project_id)
                                    .order_by(Chapter.order_index.desc()).limit(1)) or 0
        chapters = [Chapter(project_id=project_id, title=item.title, order_index=max_order + i, content="")
                    for i, item in enumerate(req.chapters, 1)]
        db.add_all(chapters)
        await db.flush()
        revision_ids = await register_empty_chapters(db, current_user.id, binding, chapters)
        await db.commit()
        return ApplyChaptersResponse(created_chapters=[
            dict(id=c.id, title=c.title, state_version=binding.state_version, revision_id=revision_id)
            for c, revision_id in zip(chapters, revision_ids)
        ])
    created = []
    errors = []

    # Get max order_index
    max_order = 0
    existing = await db.execute(select(Chapter).where(Chapter.project_id == project_id))
    for ch in existing.scalars():
        if ch.order_index and ch.order_index > max_order:
            max_order = ch.order_index

    for i, item in enumerate(req.chapters):
        try:
            chapter = Chapter(
                project_id=project_id,
                title=item.title,
                order_index=max_order + i + 1,
                content="",
            )
            db.add(chapter)
            await db.flush()
            created.append({"id": chapter.id, "title": chapter.title})
        except Exception as e:
            errors.append(f"创建章节「{item.title}」失败: {str(e)}")

    await db.commit()
    return ApplyChaptersResponse(created_chapters=created, errors=errors)
