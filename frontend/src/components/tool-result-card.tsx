import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Spinner, Check, FileText, Users, GlobeSimple, BookOpen } from '@phosphor-icons/react'
import type { ToolCallResult, ApplyAction } from '@/types/api'

interface ToolResultCardProps {
  toolCall: ToolCallResult
  applyAction?: ApplyAction
  onApply?: (action: ApplyAction) => void
  isApplying?: boolean
}

export function ToolResultCard({ toolCall, applyAction, onApply, isApplying }: ToolResultCardProps) {
  const { tool_name, result } = toolCall

  if (tool_name === 'draft_character_actions') {
    return <CharacterResultCard result={result} applyAction={applyAction} onApply={onApply} isApplying={isApplying} />
  }
  if (tool_name === 'draft_world_setting_update') {
    return <WorldSettingResultCard result={result} applyAction={applyAction} onApply={onApply} isApplying={isApplying} />
  }
  if (tool_name === 'story_qa') {
    return <StoryQAResultCard result={result} />
  }
  if (tool_name === 'generate_chapter_outline') {
    return <ChapterOutlineResultCard result={result} applyAction={applyAction} onApply={onApply} isApplying={isApplying} />
  }

  return null
}

function CharacterResultCard({ result, applyAction, onApply, isApplying }: Omit<ToolResultCardProps, 'toolCall'> & { result: Record<string, unknown> }) {
  const actions = (result.actions ?? []) as Array<{ action: string; name: string; description?: string }>
  const notes = (result.notes ?? []) as string[]

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <Users className="size-4" />
          角色分析结果
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {actions.map((a, i) => (
          <div key={i} className="rounded-md border p-2 text-sm">
            <div className="font-medium">{a.name}</div>
            <div className="text-muted-foreground">{a.description}</div>
            <Badge variant="outline" className="mt-1">{a.action}</Badge>
          </div>
        ))}
        {notes.length > 0 && (
          <div className="text-xs text-muted-foreground">{notes.join(' ')}</div>
        )}
        {applyAction && onApply && (
          <Button size="sm" onClick={() => onApply(applyAction)} disabled={isApplying}>
            {isApplying ? <Spinner className="size-3 animate-spin" /> : <Check className="size-3" />}
            应用写入
          </Button>
        )}
      </CardContent>
    </Card>
  )
}

function WorldSettingResultCard({ result, applyAction, onApply, isApplying }: Omit<ToolResultCardProps, 'toolCall'> & { result: Record<string, unknown> }) {
  const patch = (result.patch ?? {}) as Record<string, unknown>
  const notes = (result.notes ?? []) as string[]
  const fields = Object.entries(patch).filter(([_, v]) => v != null)

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <GlobeSimple className="size-4" />
          世界观分析结果
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {fields.map(([key, value]) => (
          <div key={key} className="rounded-md border p-2 text-sm">
            <div className="font-medium">{key}</div>
            <div className="text-muted-foreground line-clamp-3">{String(value).slice(0, 200)}</div>
          </div>
        ))}
        {notes.length > 0 && (
          <div className="text-xs text-muted-foreground">{notes.join(' ')}</div>
        )}
        {applyAction && onApply && (
          <Button size="sm" onClick={() => onApply(applyAction)} disabled={isApplying}>
            {isApplying ? <Spinner className="size-3 animate-spin" /> : <Check className="size-3" />}
            应用写入
          </Button>
        )}
      </CardContent>
    </Card>
  )
}

function StoryQAResultCard({ result }: { result: Record<string, unknown> }) {
  const answer = (result.answer ?? '') as string
  const sources = (result.sources ?? []) as Array<{ type: string; label: string; excerpt?: string }>
  const queryTerms = (result.query_terms ?? []) as string[]

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <FileText className="size-4" />
          故事问答结果
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        <div className="text-sm">{answer}</div>
        {sources.length > 0 && (
          <div className="space-y-1">
            <div className="text-xs font-medium text-muted-foreground">引用来源：</div>
            {sources.map((s, i) => (
              <div key={i} className="rounded-md border p-2 text-xs">
                <Badge variant="outline" className="mr-1">{s.type}</Badge>
                <span className="font-medium">{s.label}</span>
                {s.excerpt && <div className="mt-1 text-muted-foreground">{s.excerpt}</div>}
              </div>
            ))}
          </div>
        )}
        {queryTerms.length > 0 && (
          <div className="text-xs text-muted-foreground">
            检索词：{queryTerms.join('、')}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function ChapterOutlineResultCard({ result, applyAction, onApply, isApplying }: Omit<ToolResultCardProps, 'toolCall'> & { result: Record<string, unknown> }) {
  const chapters = (result.chapters ?? []) as Array<{ title: string; summary?: string; key_events?: string[] }>
  const notes = (result.notes ?? []) as string[]

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <BookOpen className="size-4" />
          章节大纲
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {chapters.map((ch, i) => (
          <div key={i} className="rounded-md border p-2 text-sm">
            <div className="font-medium">{ch.title}</div>
            {ch.summary && <div className="text-muted-foreground">{ch.summary}</div>}
            {ch.key_events && ch.key_events.length > 0 && (
              <div className="mt-1 flex flex-wrap gap-1">
                {ch.key_events.map((e, j) => (
                  <Badge key={j} variant="secondary" className="text-xs">{e}</Badge>
                ))}
              </div>
            )}
          </div>
        ))}
        {notes.length > 0 && (
          <div className="text-xs text-muted-foreground">{notes.join(' ')}</div>
        )}
        {applyAction && onApply && (
          <Button size="sm" onClick={() => onApply(applyAction)} disabled={isApplying}>
            {isApplying ? <Spinner className="size-3 animate-spin" /> : <Check className="size-3" />}
            批量创建章节
          </Button>
        )}
      </CardContent>
    </Card>
  )
}
