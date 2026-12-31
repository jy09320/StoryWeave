import type { AIContinuationTraceStep } from '@/types/api'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

const STEP_ORDER = [
  'planner',
  'retriever',
  'context_bundle',
  'writer',
  'checker',
  'reviser',
] as const

const STEP_LABELS: Record<string, string> = {
  planner: '规划器',
  retriever: '检索器',
  context_bundle: '上下文组装',
  writer: '写手',
  checker: '检查器',
  reviser: '改写器',
}

const STATUS_STYLES: Record<string, { dot: string; badge: string; label: string }> = {
  pending: {
    dot: 'bg-gray-400',
    badge: 'bg-gray-500/15 text-gray-600 dark:text-gray-400',
    label: '等待中',
  },
  running: {
    dot: 'bg-blue-500 animate-pulse',
    badge: 'bg-blue-500/15 text-blue-600 dark:text-blue-400',
    label: '运行中',
  },
  completed: {
    dot: 'bg-green-500',
    badge: 'bg-green-500/15 text-green-600 dark:text-green-400',
    label: '已完成',
  },
  skipped: {
    dot: 'bg-yellow-500',
    badge: 'bg-yellow-500/15 text-yellow-600 dark:text-yellow-400',
    label: '已跳过',
  },
  failed: {
    dot: 'bg-red-500',
    badge: 'bg-red-500/15 text-red-600 dark:text-red-400',
    label: '失败',
  },
}

interface PipelineProgressProps {
  trace: AIContinuationTraceStep[]
}

export function PipelineProgress({ trace }: PipelineProgressProps) {
  // Build a lookup from step_key to trace step
  const stepMap = new Map<string, AIContinuationTraceStep>()
  for (const step of trace) {
    stepMap.set(step.step_key, step)
  }

  // Summary counts
  let totalDuration = 0
  let completed = 0
  let skipped = 0
  let failed = 0

  for (const step of trace) {
    if (step.duration_ms != null) {
      totalDuration += step.duration_ms
    }
    if (step.status === 'completed') completed++
    else if (step.status === 'skipped') skipped++
    else if (step.status === 'failed') failed++
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Pipeline 进度</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Timeline */}
        <div className="relative">
          {/* Vertical connector line */}
          <div className="absolute left-[7px] top-3 bottom-3 w-px bg-border" />

          <div className="space-y-3">
            {STEP_ORDER.map((stepKey) => {
              const step = stepMap.get(stepKey)
              const status = step?.status ?? 'pending'
              const style = STATUS_STYLES[status] ?? STATUS_STYLES.pending

              return (
                <div key={stepKey} className="relative flex items-start gap-3 pl-0">
                  {/* Dot */}
                  <div className={cn('mt-1 h-[15px] w-[15px] shrink-0 rounded-full border-2 border-background', style.dot)} />

                  {/* Content */}
                  <div className="flex flex-1 items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium">
                        {STEP_LABELS[stepKey] ?? stepKey}
                      </span>
                      <Badge className={style.badge}>{style.label}</Badge>
                    </div>
                    <span className="text-xs tabular-nums text-muted-foreground">
                      {status === 'skipped'
                        ? '—'
                        : step?.duration_ms != null
                          ? `${step.duration_ms}ms`
                          : '—'}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Summary */}
        <div className="flex items-center justify-between border-t pt-3 text-xs text-muted-foreground">
          <span>
            总耗时: <span className="font-medium tabular-nums">{totalDuration}ms</span>
          </span>
          <div className="flex gap-3">
            <span className="text-green-600 dark:text-green-400">完成 {completed}</span>
            <span className="text-yellow-600 dark:text-yellow-400">跳过 {skipped}</span>
            <span className="text-red-600 dark:text-red-400">失败 {failed}</span>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
