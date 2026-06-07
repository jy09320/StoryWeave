"""Draft reviser — auto-fix issues found by the continuity checker.

Ported from InkOS packages/core/src/agents/reviser.ts

Implements the audit → revise → re-audit pattern:
1. Classify issues as structural vs local
2. Choose revision strategy (patch-only vs full rewrite)
3. Call LLM to fix specific issues
4. Return revised content with fixed issue list

Revision modes:
- auto: Route to patch-only or full-rewrite based on issue classification
- polish: Only expression/rhythm changes, no plot changes
- spot-fix: Only modify specific sentences pointed out by checker
"""

from __future__ import annotations

import logging
import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ai_service import ai_service

logger = logging.getLogger(__name__)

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
)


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
            has_local = True  # Default to local
    if has_structural and has_local:
        return "mixed"
    if has_structural:
        return "structural"
    return "local"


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
        for item in continuity_report.get(key, []):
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


def _build_auto_reviser_prompt(
    draft_content: str,
    issues: list[dict[str, Any]],
    classification: str,
    context_bundle: dict[str, Any],
) -> str:
    """Build the revision prompt based on issue classification."""
    issue_list = _build_issue_list_text(issues)

    if classification == "structural":
        mode_instruction = (
            "本次修订类型：结构性修订（rewrite）。\n"
            "允许重组问题段落、调整叙事力度，但保留核心事实、人物动机和场景设定。\n"
            "除非问题贯穿整章，否则围绕问题段落及其上下文改写，不要整章推倒重来。"
        )
    elif classification == "local":
        mode_instruction = (
            "本次修订类型：局部修订（spot-fix）。\n"
            "只修改审稿意见指出的具体句子或段落，其余内容原封不动保留。\n"
            "修改范围限定在问题句子及其前后各一句。禁止改动无关段落。"
        )
    else:  # mixed
        mode_instruction = (
            "本次修订类型：混合修订（auto）。\n"
            "对结构性问题重组相关段落，对局部问题定点修改。\n"
            "保留核心事实、人物动机和场景设定。"
        )

    # Build compact context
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
        "",
        mode_instruction,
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
    ]
    return "\n".join(parts)


_REVISER_SYSTEM_PROMPT = """你是长篇小说修订器。你不会写新剧情，只负责根据审稿意见修正正文中的具体问题。

要求：
1. 只输出修订后的完整正文
2. 不要输出解释、提纲或修订说明
3. 没有被指出问题的内容保持原样
4. 修订必须与承接点自然衔接
5. 保留核心事实与人物动机"""


class DraftReviserService:
    async def revise(
        self,
        db: AsyncSession,
        *,
        request: dict[str, Any],
        draft_content: str,
        continuity_report: dict[str, Any],
        context_bundle: dict[str, Any],
    ) -> dict[str, Any]:
        """Attempt to revise draft based on checker issues.

        Returns:
            {
                "revised_content": str | None,
                "revision_applied": bool,
                "fixed_issues": list[str],
                "classification": str,
                "original_score": int | None,
                "revised_score": int | None,
            }
        """
        all_issues = _collect_all_issues(continuity_report)
        if not all_issues:
            return {
                "revised_content": None,
                "revision_applied": False,
                "fixed_issues": [],
                "classification": "none",
                "original_score": continuity_report.get("overall_score"),
                "revised_score": None,
            }

        classification = _classify_issues(all_issues)
        original_score = continuity_report.get("overall_score")

        prompt = _build_auto_reviser_prompt(
            draft_content,
            all_issues,
            classification,
            context_bundle,
        )

        try:
            revised = await ai_service.generate_plain_text(
                db,
                text=prompt,
                instruction=_REVISER_SYSTEM_PROMPT,
                model_provider=request.get("model_provider"),
                model_id=request.get("model_id"),
                temperature=0.3,
                max_tokens=max(len(draft_content) * 2, 4000),
                owner_id=request.get("owner_id"),
            )
        except Exception as exc:
            logger.warning("Draft revision failed: %s", exc)
            return {
                "revised_content": None,
                "revision_applied": False,
                "fixed_issues": [],
                "classification": classification,
                "original_score": original_score,
                "revised_score": None,
            }

        if not revised or not revised.strip():
            return {
                "revised_content": None,
                "revision_applied": False,
                "fixed_issues": [],
                "classification": classification,
                "original_score": original_score,
                "revised_score": None,
            }

        # Clean up the revised content
        revised = revised.strip()
        # Remove common LLM preamble
        for prefix in ("以下是修订后的正文：", "修订后：", "修订后的正文：", "Here is the revised"):
            if revised.startswith(prefix):
                revised = revised[len(prefix):].strip()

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
            "original_score": original_score,
            "revised_score": None,  # Will be filled by re-check
        }


draft_reviser_service = DraftReviserService()
