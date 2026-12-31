import { useEffect, useState } from 'react'
import { ArrowClockwise, CaretDown, CaretRight, Plus, Spinner } from '@phosphor-icons/react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { formatDate } from '@/lib/format'
import type { ChapterMemory, ChapterMemoryUpdatePayload } from '@/types/api'

interface SidebarChapterMemoryProps {
  chapterId: string
  memory: ChapterMemory | null
  onRefresh: () => void
  onUpdate: (payload: ChapterMemoryUpdatePayload) => void
  isLoading: boolean
}

type MemoryArrayField = Extract<
  keyof ChapterMemory,
  | 'key_events'
  | 'open_loops'
  | 'character_state_changes'
  | 'relationship_changes'
  | 'timeline_markers'
  | 'important_objects'
  | 'knowledge_state_changes'
>

interface MemorySectionConfig {
  field: MemoryArrayField
  label: string
  getLabel: (item: Record<string, unknown>) => string
  addKey: 'label' | 'title'
}

const MEMORY_SECTIONS: MemorySectionConfig[] = [
  {
    field: 'key_events',
    label: '关键事件',
    getLabel: (item) => String(item.title ?? item.summary ?? ''),
    addKey: 'title',
  },
  {
    field: 'open_loops',
    label: '未解悬念',
    getLabel: (item) => String(item.label ?? item.description ?? ''),
    addKey: 'label',
  },
  {
    field: 'character_state_changes',
    label: '角色变化',
    getLabel: (item) => {
      const name = String(item.character_id_or_name ?? '')
      const after = String(item.after ?? '')
      return name && after ? `${name}：${after}` : name || after
    },
    addKey: 'title',
  },
  {
    field: 'relationship_changes',
    label: '关系变化',
    getLabel: (item) => String(item.label ?? item.description ?? item.summary ?? ''),
    addKey: 'label',
  },
  {
    field: 'timeline_markers',
    label: '时间线标记',
    getLabel: (item) => String(item.label ?? item.description ?? item.summary ?? ''),
    addKey: 'label',
  },
  {
    field: 'important_objects',
    label: '重要物件',
    getLabel: (item) => String(item.label ?? item.name ?? item.description ?? ''),
    addKey: 'label',
  },
  {
    field: 'knowledge_state_changes',
    label: '知识状态变化',
    getLabel: (item) => String(item.label ?? item.description ?? item.summary ?? ''),
    addKey: 'label',
  },
]

export function SidebarChapterMemory({
  chapterId: _chapterId,
  memory,
  onRefresh,
  onUpdate,
  isLoading,
}: SidebarChapterMemoryProps) {
  const [memorySummaryDraft, setMemorySummaryDraft] = useState(
    memory?.summary_short ?? memory?.summary_long ?? '',
  )
  const [expandedSections, setExpandedSections] = useState<Record<string, boolean>>({})

  // Sync draft when memory changes
  useEffect(() => {
    setMemorySummaryDraft(memory?.summary_short ?? memory?.summary_long ?? '')
  }, [memory])

  function toggleSection(field: string) {
    setExpandedSections((prev) => ({ ...prev, [field]: !prev[field] }))
  }

  function handleDeleteMemoryItem(field: MemoryArrayField, index: number) {
    if (!memory) return
    const list = memory[field] as Record<string, unknown>[]
    const newArray = list.filter((_, i) => i !== index)
    onUpdate({ [field]: newArray })
  }

  function handleAddMemoryItem(field: MemoryArrayField, addKey: 'label' | 'title') {
    const text = window.prompt(`添加${MEMORY_SECTIONS.find((s) => s.field === field)?.label ?? '项目'}`)
    if (!text?.trim()) return
    if (!memory) return
    const list = memory[field] as Record<string, unknown>[]
    const newItem = { [addKey]: text.trim() }
    onUpdate({ [field]: [...list, newItem] })
  }

  // Loading state
  if (isLoading) {
    return (
      <div className="flex items-center gap-2 p-4 text-xs text-muted-foreground">
        <Spinner className="size-3.5 animate-spin" />
        正在加载...
      </div>
    )
  }

  // Empty state
  if (!memory) {
    return (
      <div className="space-y-3 p-4">
        <p className="text-xs text-muted-foreground">
          暂无章节记忆。保存有内容的章节后，系统会自动提取记忆。
        </p>
        <Button
          variant="outline"
          size="sm"
          className="h-8 rounded-lg px-3 text-xs"
          onClick={onRefresh}
        >
          <ArrowClockwise className="size-3.5" />
          立即生成
        </Button>
      </div>
    )
  }

  // Memory content
  return (
    <div className="space-y-4 p-4">
      {/* Header with timestamp and refresh button */}
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground">
          上次更新：{formatDate(memory.updated_at)}
        </span>
        <Button
          variant="ghost"
          size="sm"
          className="h-7 rounded-lg px-2 text-xs text-muted-foreground hover:text-foreground"
          onClick={onRefresh}
          disabled={isLoading}
        >
          <ArrowClockwise className="size-3" />
          重新生成
        </Button>
      </div>

      {/* Summary textarea */}
      <div className="space-y-1.5">
        <label className="text-xs font-medium text-foreground/75">摘要</label>
        <Textarea
          value={memorySummaryDraft}
          onChange={(e) => setMemorySummaryDraft(e.target.value)}
          rows={3}
          className="min-h-18 rounded-xl border-border bg-background text-sm text-foreground placeholder:text-muted-foreground"
          placeholder="章节摘要（可编辑）"
        />
      </div>

      {/* Memory sections */}
      {MEMORY_SECTIONS.map((section) => {
        const items = memory[section.field] as Record<string, unknown>[]
        const isExpanded = expandedSections[section.field] ?? items.length > 0

        return (
          <div key={section.field} className="space-y-1.5">
            <button
              type="button"
              className="flex w-full items-center gap-1.5 text-xs font-medium text-foreground/75 hover:text-foreground"
              onClick={() => toggleSection(section.field)}
            >
              {isExpanded ? (
                <CaretDown className="size-3 shrink-0" />
              ) : (
                <CaretRight className="size-3 shrink-0" />
              )}
              <span>{section.label}</span>
              {items.length > 0 ? (
                <span className="ml-auto text-muted-foreground tabular-nums">{items.length}</span>
              ) : null}
            </button>

            {isExpanded ? (
              <div className="space-y-1 pl-4.5">
                {items.length > 0 ? (
                  <ul className="space-y-1">
                    {items.map((item, index) => {
                      const label = section.getLabel(item)
                      return (
                        <li
                          key={index}
                          className="flex items-start justify-between gap-2 rounded-lg px-2 py-1.5 text-xs text-foreground/80 hover:bg-accent"
                        >
                          <span className="min-w-0 flex-1 truncate">{label}</span>
                          <button
                            type="button"
                            className="shrink-0 text-muted-foreground hover:text-destructive"
                            onClick={() => handleDeleteMemoryItem(section.field, index)}
                          >
                            ×
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                ) : null}

                <button
                  type="button"
                  className="flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-muted-foreground hover:text-foreground"
                  onClick={() => handleAddMemoryItem(section.field, section.addKey)}
                >
                  <Plus className="size-3" />
                  添加
                </button>
              </div>
            ) : null}
          </div>
        )
      })}

      {/* Save button */}
      <div className="flex justify-end">
        <Button
          size="sm"
          className="h-8 rounded-lg px-3 text-xs"
          onClick={() =>
            onUpdate({
              summary_short: memorySummaryDraft || null,
            })
          }
        >
          保存记忆
        </Button>
      </div>
    </div>
  )
}
