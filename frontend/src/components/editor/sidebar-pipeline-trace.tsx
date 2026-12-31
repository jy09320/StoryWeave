import { useState } from 'react'
import {
  CaretDown,
  CaretRight,
  CheckCircle,
  Clock,
  Minus,
  XCircle,
  Spinner,
} from '@phosphor-icons/react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import type { AIContinuationTraceStep } from '@/types/api'

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const STEP_LABELS: Record<string, string> = {
  planner: '规划器',
  retriever: '检索器',
  context_bundle: '上下文组装',
  writer: '写手',
  checker: '检查器',
  reviser: '改写器',
}

const STEP_ORDER = [
  'planner',
  'retriever',
  'context_bundle',
  'writer',
  'checker',
  'reviser',
]

const STATUS_CONFIG: Record<
  string,
  { dot: string; badge: string; label: string }
> = {
  pending: {
    dot: 'bg-muted-foreground/30',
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

// ---------------------------------------------------------------------------
// Helper: status icon in the timeline row
// ---------------------------------------------------------------------------

function StatusIcon({ status }: { status: string }) {
  const cls = 'size-3.5 shrink-0'
  switch (status) {
    case 'completed':
      return <CheckCircle className={cn(cls, 'text-green-500')} />
    case 'running':
      return <Spinner className={cn(cls, 'text-blue-500 animate-spin')} />
    case 'skipped':
      return <Minus className={cn(cls, 'text-yellow-500')} />
    case 'failed':
      return <XCircle className={cn(cls, 'text-red-500')} />
    default:
      return <Clock className={cn(cls, 'text-muted-foreground/50')} />
  }
}

// ---------------------------------------------------------------------------
// Helper: key-value summary list
// ---------------------------------------------------------------------------

function SummaryList({
  title,
  data,
}: {
  title: string
  data: Record<string, unknown> | undefined
}) {
  if (!data || Object.keys(data).length === 0) return null

  return (
    <div className="space-y-1">
      <span className="text-xs font-medium text-muted-foreground">{title}</span>
      <div className="rounded-md bg-muted/50 p-2">
        {Object.entries(data).map(([key, value]) => (
          <div key={key} className="flex gap-2 text-xs">
            <span className="shrink-0 font-medium text-foreground/70">
              {key}:
            </span>
            <span className="min-w-0 break-all text-foreground/60">
              {typeof value === 'string' ? value : JSON.stringify(value)}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface SidebarPipelineTraceProps {
  trace: AIContinuationTraceStep[]
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export function SidebarPipelineTrace({ trace }: SidebarPipelineTraceProps) {
  const [expandedSteps, setExpandedSteps] = useState<Set<string>>(
    () => new Set(),
  )

  function toggleStep(key: string) {
    setExpandedSteps((prev) => {
      const next = new Set(prev)
      if (next.has(key)) {
        next.delete(key)
      } else {
        next.add(key)
      }
      return next
    })
  }

  // Build lookup from step_key -> trace step
  const stepMap = new Map<string, AIContinuationTraceStep>()
  for (const step of trace) {
    stepMap.set(step.step_key, step)
  }

  // Summary counts
  let totalDuration = 0
  let completedCount = 0
  let skippedCount = 0
  let failedCount = 0

  for (const step of trace) {
    if (step.duration_ms != null) {
      totalDuration += step.duration_ms
    }
    if (step.status === 'completed') completedCount++
    else if (step.status === 'skipped') skippedCount++
    else if (step.status === 'failed') failedCount++
  }

  // Empty state
  if (trace.length === 0) {
    return (
      <div className="flex flex-1 items-center justify-center p-4 py-12 text-sm text-muted-foreground">
        暂无 Pipeline 追踪数据
      </div>
    )
  }

  return (
    <div className="space-y-4 p-4">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Pipeline 追踪</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Timeline */}
          <div className="relative">
            {/* Vertical connector line */}
            <div className="absolute left-[7px] top-3 bottom-3 w-px bg-border" />

            <div className="space-y-1">
              {STEP_ORDER.map((stepKey) => {
                const step = stepMap.get(stepKey)
                const status = step?.status ?? 'pending'
                const style = STATUS_CONFIG[status] ?? STATUS_CONFIG.pending
                const isExpanded = expandedSteps.has(stepKey)
                const hasDetails =
                  step &&
                  ((step.input_summary &&
                    Object.keys(step.input_summary).length > 0) ||
                    (step.output_summary &&
                      Object.keys(step.output_summary).length > 0) ||
                    step.warnings.length > 0 ||
                    step.fallbacks.length > 0)

                return (
                  <div key={stepKey}>
                    {/* Timeline row — clickable */}
                    <button
                      type="button"
                      className="relative flex w-full items-start gap-3 rounded-md px-0 py-1.5 text-left transition hover:bg-muted/40"
                      onClick={() => toggleStep(stepKey)}
                      disabled={!hasDetails}
                    >
                      {/* Dot */}
                      <div
                        className={cn(
                          'mt-0.5 h-[15px] w-[15px] shrink-0 rounded-full border-2 border-background',
                          style.dot,
                        )}
                      />

                      {/* Content */}
                      <div className="flex flex-1 items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          {hasDetails &&
                            (isExpanded ? (
                              <CaretDown className="size-3 shrink-0 text-muted-foreground" />
                            ) : (
                              <CaretRight className="size-3 shrink-0 text-muted-foreground" />
                            ))}
                          <span className="text-sm font-medium">
                            {STEP_LABELS[stepKey] ?? stepKey}
                          </span>
                          <StatusIcon status={status} />
                          <Badge className={style.badge}>{style.label}</Badge>
                        </div>
                        <span className="text-xs tabular-nums text-muted-foreground">
                          {status === 'skipped'
                            ? '---'
                            : step?.duration_ms != null
                              ? `${step.duration_ms}ms`
                              : '---'}
                        </span>
                      </div>
                    </button>

                    {/* Expanded detail */}
                    {isExpanded && step && (
                      <div className="ml-[31px] space-y-2 pb-2">
                        <SummaryList
                          title="输入摘要"
                          data={step.input_summary}
                        />
                        <SummaryList
                          title="输出摘要"
                          data={step.output_summary}
                        />

                        {/* Warnings */}
                        {step.warnings.length > 0 && (
                          <div className="space-y-1">
                            <span className="text-xs font-medium text-muted-foreground">
                              警告
                            </span>
                            <div className="flex flex-wrap gap-1">
                              {step.warnings.map((w, i) => (
                                <Badge
                                  key={i}
                                  className="bg-yellow-500/15 text-yellow-700 dark:text-yellow-300"
                                >
                                  {w}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Fallbacks */}
                        {step.fallbacks.length > 0 && (
                          <div className="space-y-1">
                            <span className="text-xs font-medium text-muted-foreground">
                              降级
                            </span>
                            <div className="flex flex-wrap gap-1">
                              {step.fallbacks.map((f, i) => (
                                <Badge
                                  key={i}
                                  className="bg-blue-500/15 text-blue-700 dark:text-blue-300"
                                >
                                  {f}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>

          {/* Bottom summary */}
          <div className="flex items-center justify-between border-t pt-3 text-xs text-muted-foreground">
            <span>
              总耗时:{' '}
              <span className="font-medium tabular-nums">
                {totalDuration}ms
              </span>
            </span>
            <div className="flex gap-3">
              <span className="text-green-600 dark:text-green-400">
                完成 {completedCount}
              </span>
              <span className="text-yellow-600 dark:text-yellow-400">
                跳过 {skippedCount}
              </span>
              <span className="text-red-600 dark:text-red-400">
                失败 {failedCount}
              </span>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
