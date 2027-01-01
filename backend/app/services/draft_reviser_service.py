"""Draft reviser — auto-fix issues found by the continuity checker.

Ported from InkOS packages/core/src/agents/reviser.ts

Implements the audit → revise → re-audit pattern with 6 revision modes:
- auto: Route to patch-only or full-rewrite based on issue classification
- polish: Only expression/rhythm changes, no plot changes
- rewrite: Allow reorganizing problem paragraphs, preserve core facts
- rework: Restructure scene progression, keep settings and major events
- anti-detect: Rewrite to reduce AI detection while keeping plot unchanged
- spot-fix: Only modify specific sentences pointed out by checker
"""

from __future__ import annotations

import logging
import re
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ai_service import ai_service

logger = logging.getLogger(__name__)

ReviseMode = Literal["auto", "polish", "rewrite", "rework", "anti-detect", "spot-fix"]

# Issues that are structural (require reworking scene/plot)
_STRUCTURAL_ISSUE_PATTERNS = (
    "角色崩塌", "人设崩", "角色冲突", "性格不符", "OOC",
    "主线偏离", "主线漂移", "剧情偏离",
    "冲突缺失", "冲突不足", "张力丧失",
    "时间线断裂", "时间线矛盾", "时间线冲突",
    "伏笔空转", "伏笔推进", "悬念错位",
    "节奏问题", "节奏单调", "节奏失衡",
    "视角混乱", "POV", "视角切换",
    "角色一致",
)

# Issues that are local (can be fixed with targeted patches)
_LOCAL_ISSUE_PATTERNS = (
    "段落等长", "套话密度", "公式化转折", "列表式结构",
    "惊讶词", "元叙述", "说教词", "群像震惊", "句式节奏",
    "AI痕迹", "AI标记", "AI生成",
    "疲劳词", "信息边界", "知识边界",
    "承接偏弱", "开头重复", "首句", "首段", "尾句",
    "断在半空中", "断在半空", "悬空转折",
    "跨章节重复",
)

# Mode descriptions (ported from InkOS reviser.ts lines 91-109)
_MODE_DESCRIPTIONS: dict[str, str] = {
    "auto": "",  # auto mode uses classification routing
    "polish": (
        "润色：只改表达、节奏、段落呼吸，不改事实与剧情结论。"
        "禁止：增删段落、改变人名/地名/物品名、增加新情节或新对话、改变因果关系。"
        "只允许：替换用词、调整句序、修改标点节奏"
    ),
    "rewrite": (
        "改写：允许重组问题段落、调整画面和叙述力度，但优先保留原文的绝大部分句段。"
        "除非问题跨越整章，否则禁止整章推倒重写；只能围绕问题段落及其直接上下文改写，"
        "同时保留核心事实与人物动机"
    ),
    "rework": (
        "重写：可重构场景推进和冲突组织，但不改主设定和大事件结果"
    ),
    "anti-detect": (
        "反检测改写：在保持剧情不变的前提下，降低AI生成可检测性。\n\n"
        "改写手法（附正例）：\n"
        "1. 打破句式规律：连续短句 → 长短交替，句式不可预测\n"
        "2. 口语化替代：✗\"然而事情并没有那么简单\" → ✓\"哪有那么便宜的事\"\n"
        "3. 减少\"了\"字密度：✗\"他走了过去，拿了杯子\" → ✓\"他走过去，端起杯子\"\n"
        "4. 转折词降频：✗\"虽然…但是…\" → ✓ 用角色内心吐槽或直接动作切换\n"
        "5. 情绪外化：✗\"他感到愤怒\" → ✓\"他捏碎了茶杯，滚烫的茶水流过指缝\"\n"
        "6. 删掉叙述者结论：✗\"这一刻他终于明白了力量\" → ✓ 只写行动，让读者自己感受\n"
        "7. 群像反应具体化：✗\"全场震惊\" → ✓\"老陈的烟掉在裤子上，烫得他跳起来\"\n"
        "8. 段落长度差异化：不再等长段落，有的段只有一句话，有的段七八行\n"
        "9. 消灭\"不禁\"\"仿佛\"\"宛如\"等AI标记词：换成具体感官描写"
    ),
    "spot-fix": (
        "定点修复：只修改审稿意见指出的具体句子或段落，其余所有内容必须原封不动保留。"
        "修改范围限定在问题句子及其前后各一句。禁止改动无关段落"
    ),
}

# Anti-detect system prompt
_ANTI_DETECT_SYSTEM_PROMPT = """你是反检测改写专家。你的任务是在保持剧情不变的前提下，让文本读起来更像人类写的。

核心原则：
1. 只输出改写后的正文，不要输出解释
2. 剧情、人物、设定不能有任何改变
3. 每一句话都要用上述 9 种手法中的一种或多种改写
4. 改写后的文本必须读起来自然、有个性、不像 AI 生成"""

# General reviser system prompt
_REVISER_SYSTEM_PROMPT = """你是长篇小说修订器。你不会写新剧情，只负责根据审稿意见修正正文中的具体问题。

要求：
1. 只输出修订后的完整正文
2. 不要输出解释、提纲或修订说明
3. 没有被指出问题的内容保持原样
4. 修订必须与承接点自然衔接
5. 保留核心事实与人物动机"""


def _classify_issues(issues: list[dict[str, Any]]) -> str:
    """Classify issue set as 'structural', 'local', or 'mixed'."""
    has_structural = False
    has_local = False
    for issue in issues:
        text = " ".join(str(issue.get(k, "")) for k in ("issue", "reason", "description", "category"))
        if any(pat in text for pat in _STRUCTURAL_ISSUE_PATTERNS):
            has_structural = True
        elif any(pat in text for pat in _LOCAL_ISSUE_PATTERNS):
            has_local = True
        else:
            has_local = True
    if has_structural and has_local:
        return "mixed"
    if has_structural:
        return "structural"
    return "local"


def _resolve_auto_mode(classification: str) -> str:
    """Resolve auto mode to a concrete mode based on issue classification."""
    if classification == "structural":
        return "rewrite"
    if classification == "local":
        return "spot-fix"
    return "rewrite"  # mixed → rewrite


def _collect_all_issues(continuity_report: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract all issues from a continuity report into a flat list."""
    all_issues: list[dict[str, Any]] = []
    for key in (
        "timeline_conflicts",
        "character_conflicts",
        "world_rule_conflicts",
        "knowledge_boundary_conflicts",
        "open_loop_misalignment",
        "style_violations",
    ):
        items = continuity_report.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict):
                all_issues.append(item)
    return all_issues


def _build_issue_list_text(issues: list[dict[str, Any]], *, limit: int = 12) -> str:
    """Format issues into a readable list for the reviser prompt."""
    lines: list[str] = []
    for i, issue in enumerate(issues[:limit], 1):
        issue_text = issue.get("issue") or issue.get("category") or ""
        reason = issue.get("reason") or issue.get("description") or ""
        evidence = issue.get("evidence") or ""
        suggestion = issue.get("suggestion") or ""
        line = f"{i}. 【{issue_text}】{reason}"
        if evidence:
            line += f"\n   证据: {evidence}"
        if suggestion:
            line += f"\n   建议: {suggestion}"
        lines.append(line)
    return "\n".join(lines)


def _build_revision_prompt(
    draft_content: str,
    issues: list[dict[str, Any]],
    mode: str,
    context_bundle: dict[str, Any],
) -> str:
    """Build the revision prompt based on mode."""
    issue_list = _build_issue_list_text(issues)
    mode_desc = _MODE_DESCRIPTIONS.get(mode, "")

    anchor = context_bundle.get("preferred_continuation_anchor") or ""
    chapter_tail = context_bundle.get("current_chapter_tail") or ""
    story_memory = context_bundle.get("story_memory_summary") or ""

    parts = [
        "你是长篇小说修订器。你的任务是根据审稿意见修正候选正文中的问题。",
        "",
        "规则：",
        "1. 只输出修订后的正文，不要输出解释、说明或修订记录",
        "2. 不要输出章节标题、小标题",
        "3. 没有问题的部分保持原样，不要做无意义的改写",
        "4. 修订后的内容必须与承接点自然衔接",
    ]

    if mode_desc:
        parts.extend(["", f"修订模式说明：{mode_desc}"])

    parts.extend([
        "",
        "审稿意见：",
        issue_list,
        "",
        "承接锚点：",
        str(anchor)[:300],
        "",
        "当前章节尾部：",
        str(chapter_tail)[:300],
        "",
        "长期主线记忆：",
        str(story_memory)[:300],
        "",
        "候选正文：",
        draft_content,
    ])
    if context_bundle.get("reading_prompt"):
        parts.append(context_bundle["reading_prompt"])
    return "\n".join(parts)


def _build_anti_detect_prompt(
    draft_content: str,
    issues: list[dict[str, Any]],
    context_bundle: dict[str, Any],
) -> str:
    """Build the anti-detect revision prompt."""
    issue_list = _build_issue_list_text(issues, limit=8)
    anchor = context_bundle.get("preferred_continuation_anchor") or ""

    return (
        "请对以下正文进行反检测改写。在保持剧情、人物、设定完全不变的前提下，"
        "用以下 9 种手法让文本读起来更像人类写的：\n\n"
        "1. 打破句式规律：连续短句 → 长短交替\n"
        "2. 口语化替代：用口语替换书面套话\n"
        "3. 减少\"了\"字密度\n"
        "4. 转折词降频：用动作或内心活动替代转折词\n"
        "5. 情绪外化：用具体动作替代情绪描写\n"
        "6. 删掉叙述者结论：只写行动\n"
        "7. 群像反应具体化：用个体反应替代群体描写\n"
        "8. 段落长度差异化\n"
        "9. 消灭 AI 标记词（不禁/仿佛/宛如等）\n\n"
        f"承接锚点：{str(anchor)[:200]}\n\n"
        f"需要重点关注的问题：\n{issue_list}\n\n"
        f"原文：\n{draft_content}"
    )


def clean_revision(revised: str) -> str:
    # Clean up the revised content
    revised = revised.strip()
    for prefix in ("以下是修订后的正文：", "修订后：", "修订后的正文：", "Here is the revised"):
        if revised.startswith(prefix):
            revised = revised[len(prefix):].strip()
    return revised


async def spot_fix(text: str, issues: list[dict], bundle: dict, runtime_config: dict) -> str:
    prompt = _build_revision_prompt(text, issues, "spot-fix", bundle)
    revised = await ai_service.generate_plain_text(
        None, text=prompt, instruction=_REVISER_SYSTEM_PROMPT, model_provider=None, model_id=None,
        temperature=0.3, max_tokens=max(len(text) * 2, 4000), runtime_config=runtime_config, retry=False,
    )
    return clean_revision(revised)


class DraftReviserService:
    async def revise(
        self,
        db: AsyncSession,
        *,
        request: dict[str, Any],
        draft_content: str,
        continuity_report: dict[str, Any],
        context_bundle: dict[str, Any],
        mode: ReviseMode = "auto",
    ) -> dict[str, Any]:
        """Attempt to revise draft based on checker issues.

        Args:
            mode: Revision mode. "auto" routes to concrete mode based on issue classification.

        Returns:
            {
                "revised_content": str | None,
                "revision_applied": bool,
                "fixed_issues": list[str],
                "classification": str,
                "mode_used": str,
                "original_score": int | None,
                "revised_score": int | None,
            }
        """
        all_issues = _collect_all_issues(continuity_report)
        if not all_issues and mode != "anti-detect":
            return {
                "revised_content": None,
                "revision_applied": False,
                "fixed_issues": [],
                "classification": "none",
                "mode_used": mode,
                "original_score": continuity_report.get("overall_score"),
                "revised_score": None,
            }

        classification = _classify_issues(all_issues)
        original_score = continuity_report.get("overall_score")

        # Resolve auto mode to concrete mode
        effective_mode = mode
        if mode == "auto":
            effective_mode = _resolve_auto_mode(classification)

        # Build prompt based on mode
        if effective_mode == "anti-detect":
            prompt = _build_anti_detect_prompt(draft_content, all_issues, context_bundle)
            system_prompt = _ANTI_DETECT_SYSTEM_PROMPT
            default_temperature = 0.7  # Higher temp for more creative rewriting
        else:
            prompt = _build_revision_prompt(draft_content, all_issues, effective_mode, context_bundle)
            system_prompt = _REVISER_SYSTEM_PROMPT
            default_temperature = 0.3  # Lower temp for precise edits

        if effective_mode == "anti-detect" and context_bundle.get("reading_prompt"):
            prompt += "\n" + context_bundle["reading_prompt"]

        # Resolve reviser model config from router if available
        router = request.get("router")
        if router:
            reviser_config = router.resolve("reviser")
            provider = reviser_config.provider or request.get("model_provider")
            model = reviser_config.model_id or request.get("model_id")
            temperature = reviser_config.temperature if reviser_config.temperature is not None else default_temperature
            max_tok = reviser_config.max_tokens or max(len(draft_content) * 2, 4000)
        else:
            provider = request.get("model_provider")
            model = request.get("model_id")
            temperature = default_temperature
            max_tok = max(len(draft_content) * 2, 4000)

        try:
            revised = await ai_service.generate_plain_text(
                db,
                text=prompt,
                instruction=system_prompt,
                model_provider=provider,
                model_id=model,
                temperature=temperature,
                max_tokens=max_tok,
                owner_id=request.get("owner_id"),
            )
        except Exception as exc:
            logger.warning("Draft revision failed (mode=%s): %s", effective_mode, exc)
            return {
                "revised_content": None,
                "revision_applied": False,
                "fixed_issues": [],
                "classification": classification,
                "mode_used": effective_mode,
                "original_score": original_score,
                "revised_score": None,
            }

        if not revised or not revised.strip():
            return {
                "revised_content": None,
                "revision_applied": False,
                "fixed_issues": [],
                "classification": classification,
                "mode_used": effective_mode,
                "original_score": original_score,
                "revised_score": None,
            }

        revised = clean_revision(revised)

        fixed_descriptions = [
            str(issue.get("issue") or issue.get("category") or "")
            for issue in all_issues
            if issue.get("issue") or issue.get("category")
        ]

        return {
            "revised_content": revised,
            "revision_applied": True,
            "fixed_issues": fixed_descriptions[:12],
            "classification": classification,
            "mode_used": effective_mode,
            "original_score": original_score,
            "revised_score": None,
        }


draft_reviser_service = DraftReviserService()
