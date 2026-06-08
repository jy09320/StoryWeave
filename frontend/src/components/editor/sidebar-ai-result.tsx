import { useEffect, useState } from 'react'
import { RevisionModeSelector } from './revision-mode-selector'
import { AIGCDetectionDisplay } from './aigc-detection-display'
import { PipelineProgress } from './pipeline-progress'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import type { AIGCDetectionResult, RevisionInfo, AIContinuationTraceStep } from '@/types/api'

interface SidebarAIResultProps {
  result: string
  revisionMode: string
  onRevisionModeChange: (mode: string) => void
  aigcResult?: AIGCDetectionResult | null
  revisionInfo?: RevisionInfo | null
  isGenerating: boolean
  trace: AIContinuationTraceStep[]
  onInsert: () => void
  onReplace: () => void
}

export function SidebarAIResult({
  result,
  revisionMode,
  onRevisionModeChange,
  aigcResult,
  revisionInfo,
  isGenerating,
  trace,
  onInsert,
  onReplace,
}: SidebarAIResultProps) {
  const [elapsedSeconds, setElapsedSeconds] = useState(0)

  // Elapsed time counter
  useEffect(() => {
    if (!isGenerating) {
      setElapsedSeconds(0)
      return
    }
    setElapsedSeconds(0)
    const id = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1)
    }, 1000)
    return () => clearInterval(id)
  }, [isGenerating])

  const trimmedResult = result.trim()
  const hasResult = trimmedResult.length > 0
  const wordCount = trimmedResult.length === 0 ? 0 : trimmedResult.split(/\s+/).filter(Boolean).length
  const charCount = trimmedResult.length

  return (
    <div className="flex flex-col gap-4 p-4">
      {/* Revision Mode Selector — always visible */}
      <RevisionModeSelector value={revisionMode} onChange={onRevisionModeChange} />

      {/* Generating state */}
      {isGenerating && (
        <div className="space-y-3">
          <PipelineProgress trace={trace} />
          <div className="text-center text-sm text-muted-foreground">
            已用时 {elapsedSeconds} 秒
          </div>
        </div>
      )}

      {/* Result area */}
      {!isGenerating && hasResult && (
        <div className="space-y-3">
          <div className="max-h-96 overflow-y-auto rounded-md border border-border bg-background p-3 text-sm leading-relaxed whitespace-pre-wrap">
            {trimmedResult}
          </div>
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>
              字数: <span className="font-medium tabular-nums">{wordCount}</span> |{' '}
              字符: <span className="font-medium tabular-nums">{charCount}</span>
            </span>
            <div className="flex gap-2">
              <Button size="sm" onClick={onInsert}>
                插入正文
              </Button>
              <Button size="sm" variant="outline" onClick={onReplace}>
                替换选区
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* AIGC Detection */}
      {aigcResult && (
        <AIGCDetectionDisplay result={aigcResult} />
      )}

      {/* Revision Info */}
      {revisionInfo?.revision_applied && (
        <div className="space-y-3 rounded-md border border-border p-3">
          {/* Revision rejected warning */}
          {revisionInfo.revision_rejected && (
            <div className="rounded-md border border-amber-300 bg-amber-50 p-2 text-sm text-amber-800 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-300">
              改写结果被拒绝
            </div>
          )}

          {/* Classification badge */}
          {revisionInfo.classification && (
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground">分类:</span>
              <Badge variant="secondary">{revisionInfo.classification}</Badge>
            </div>
          )}

          {/* Mode used */}
          {revisionInfo.mode && (
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground">使用模式:</span>
              <Badge variant="outline">{revisionInfo.mode}</Badge>
            </div>
          )}

          {/* Original score vs revised score */}
          {revisionInfo.original_score != null && revisionInfo.revised_score != null && (
            <div className="flex items-center gap-3 text-sm">
              <span className="text-muted-foreground">AI 分数:</span>
              <span className="font-medium tabular-nums">{revisionInfo.original_score.toFixed(1)}</span>
              <span className="text-muted-foreground">&rarr;</span>
              <span className="font-medium tabular-nums">{revisionInfo.revised_score.toFixed(1)}</span>
            </div>
          )}

          {/* Fixed issues */}
          {revisionInfo.fixed_issues && revisionInfo.fixed_issues.length > 0 && (
            <div className="space-y-1">
              <span className="text-xs text-muted-foreground">已修复问题:</span>
              <ul className="list-disc pl-4 text-sm">
                {revisionInfo.fixed_issues.map((issue, i) => (
                  <li key={i}>{issue}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Empty state */}
      {!isGenerating && !hasResult && (
        <div className="flex flex-1 items-center justify-center py-12 text-sm text-muted-foreground">
          选中文字后使用 AI 功能，结果将显示在此处
        </div>
      )}
    </div>
  )
}
