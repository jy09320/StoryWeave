import { useState } from 'react'
import {
  CaretDown,
  CaretRight,
  CheckCircle,
  WarningCircle,
  XCircle,
} from '@phosphor-icons/react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import type { AIContinuationReport, AIContinuationIssue } from '@/types/api'

interface SidebarContinuityReportProps {
  report: AIContinuationReport | null
}

interface ConflictCategory {
  key: string
  label: string
  issues: AIContinuationIssue[]
}

const SEVERITY_CONFIG: Record<
  string,
  { label: string; className: string }
> = {
  low: {
    label: '低',
    className:
      'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300',
  },
  medium: {
    label: '中',
    className:
      'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
  },
  high: {
    label: '高',
    className:
      'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  },
}

function getSeverityConfig(severity: string) {
  return (
    SEVERITY_CONFIG[severity] ?? {
      label: severity,
      className:
        'bg-gray-100 text-gray-800 dark:bg-gray-900/30 dark:text-gray-300',
    }
  )
}

function CheckStatusIndicator({
  status,
}: {
  status?: 'completed' | 'skipped' | 'failed' | string
}) {
  if (!status) return null

  switch (status) {
    case 'completed':
      return (
        <span className="inline-flex items-center gap-1 text-xs text-green-600 dark:text-green-400">
          <CheckCircle className="size-3.5" />
          已完成
        </span>
      )
    case 'skipped':
      return (
        <span className="inline-flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400">
          <WarningCircle className="size-3.5" />
          已跳过
        </span>
      )
    case 'failed':
      return (
        <span className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400">
          <XCircle className="size-3.5" />
          失败
        </span>
      )
    default:
      return (
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
          {status}
        </span>
      )
  }
}

function IssueCard({ issue }: { issue: AIContinuationIssue }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle className="text-sm">{issue.issue}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        <div>
          <span className="text-xs font-medium text-muted-foreground">
            原因
          </span>
          <p className="text-xs text-foreground/80">{issue.reason}</p>
        </div>
        {issue.evidence && (
          <div>
            <span className="text-xs font-medium text-muted-foreground">
              证据
            </span>
            <p className="rounded-md bg-muted/50 px-2 py-1.5 text-xs text-foreground/80">
              {issue.evidence}
            </p>
          </div>
        )}
        <div>
          <span className="text-xs font-medium text-muted-foreground">
            建议
          </span>
          <p className="text-xs text-foreground/80">{issue.suggestion}</p>
        </div>
      </CardContent>
    </Card>
  )
}

export function SidebarContinuityReport({
  report,
}: SidebarContinuityReportProps) {
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(
    () => new Set(),
  )

  function toggleCategory(key: string) {
    setExpandedCategories((prev) => {
      const next = new Set(prev)
      if (next.has(key)) {
        next.delete(key)
      } else {
        next.add(key)
      }
      return next
    })
  }

  if (!report) {
    return (
      <div className="flex flex-1 items-center justify-center p-4 py-12 text-sm text-muted-foreground">
        暂无连续性报告
      </div>
    )
  }

  const severityConfig = getSeverityConfig(report.severity)

  const categories: ConflictCategory[] = [
    {
      key: 'timeline_conflicts',
      label: '时间线冲突',
      issues: report.timeline_conflicts,
    },
    {
      key: 'character_conflicts',
      label: '角色冲突',
      issues: report.character_conflicts,
    },
    {
      key: 'world_rule_conflicts',
      label: '世界规则冲突',
      issues: report.world_rule_conflicts,
    },
    {
      key: 'knowledge_boundary_conflicts',
      label: '知识边界冲突',
      issues: report.knowledge_boundary_conflicts,
    },
    {
      key: 'open_loop_misalignment',
      label: '开放环路偏差',
      issues: report.open_loop_misalignment,
    },
  ]

  return (
    <div className="space-y-4 p-4">
      {/* Report Overview */}
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <span
            className={cn(
              'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium',
              severityConfig.className,
            )}
          >
            严重程度: {severityConfig.label}
          </span>
          <CheckStatusIndicator status={report.check_status} />
        </div>
        <p className="text-sm text-foreground/80">{report.summary}</p>
      </div>

      {/* Conflict Categories */}
      <div className="space-y-2">
        {categories.map((category) => {
          const isExpanded = expandedCategories.has(category.key)
          const count = category.issues.length

          return (
            <div key={category.key} className="space-y-1.5">
              <button
                type="button"
                className="flex w-full items-center gap-1.5 text-xs font-medium text-foreground/75 hover:text-foreground"
                onClick={() => toggleCategory(category.key)}
              >
                {isExpanded ? (
                  <CaretDown className="size-3 shrink-0" />
                ) : (
                  <CaretRight className="size-3 shrink-0" />
                )}
                <span>{category.label}</span>
                <Badge
                  variant={count > 0 ? 'destructive' : 'secondary'}
                  className="ml-auto"
                >
                  {count}
                </Badge>
              </button>

              {isExpanded && (
                <div className="space-y-2 pl-4.5">
                  {count > 0 ? (
                    category.issues.map((issue, index) => (
                      <IssueCard key={index} issue={issue} />
                    ))
                  ) : (
                    <p className="text-xs text-muted-foreground">
                      未发现问题
                    </p>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
