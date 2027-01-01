import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Spinner, CaretDown, CaretRight, CheckCircle, WarningCircle, XCircle, Pulse } from '@phosphor-icons/react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { listAIRuntimeConfigs, runDoctor } from '@/services/ai'
import type { DoctorReport } from '@/types/api'

function overallBadgeClasses(overall: DoctorReport['overall']) {
  if (overall === 'ok') return 'border-green-500/30 text-green-400'
  if (overall === 'warning') return 'border-amber-500/30 text-amber-400'
  return 'border-red-500/30 text-red-400'
}

function overallLabel(overall: DoctorReport['overall']) {
  if (overall === 'ok') return '正常'
  if (overall === 'warning') return '警告'
  return '异常'
}

function overallIcon(overall: DoctorReport['overall']) {
  if (overall === 'ok') return <CheckCircle className="size-4 text-green-400" />
  if (overall === 'warning') return <WarningCircle className="size-4 text-amber-400" />
  return <XCircle className="size-4 text-red-400" />
}

function checkBadgeClasses(status: DoctorReport['overall']) {
  if (status === 'ok') return 'border-green-500/30 text-green-400'
  if (status === 'warning') return 'border-amber-500/30 text-amber-400'
  return 'border-red-500/30 text-red-400'
}

function checkStatusLabel(status: DoctorReport['overall']) {
  if (status === 'ok') return '通过'
  if (status === 'warning') return '警告'
  return '异常'
}

export function SettingsTabDoctor() {
  const [selectedConfigId, setSelectedConfigId] = useState<string>('__default__')
  const [expandedChecks, setExpandedChecks] = useState<Set<number>>(new Set())

  const configsQuery = useQuery({
    queryKey: ['ai-runtime-configs'],
    queryFn: listAIRuntimeConfigs,
  })

  const doctorMutation = useMutation({
    mutationFn: () => runDoctor(selectedConfigId === '__default__' ? undefined : selectedConfigId),
    onSuccess: () => {
      toast.success('诊断完成')
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : '诊断请求失败')
    },
  })

  function toggleDetail(index: number) {
    setExpandedChecks((prev) => {
      const next = new Set(prev)
      if (next.has(index)) {
        next.delete(index)
      } else {
        next.add(index)
      }
      return next
    })
  }

  const report = doctorMutation.data
  const configs = configsQuery.data ?? []

  return (
    <div className="space-y-6">
      {/* Controls */}
      <Card className="border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg text-foreground">
            <Pulse className="size-4 text-primary" />
            运行诊断
          </CardTitle>
          <CardDescription>
            使用所选配置的个人 Key 获取模型列表并试发一条请求，费用由你承担。Anthropic 请在基础配置中检测。
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[240px] flex-1 space-y-2">
              <label className="text-sm font-medium text-foreground/85">目标配置</label>
              <Select value={selectedConfigId} onValueChange={setSelectedConfigId}>
                <SelectTrigger>
                  <SelectValue placeholder="当前活跃配置" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="__default__">当前活跃配置</SelectItem>
                  {configs.map((config) => (
                    <SelectItem key={config.id} value={config.id}>
                      {config.name}
                      {config.is_active ? ' (活跃)' : ''}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button
              onClick={() => doctorMutation.mutate()}
              disabled={doctorMutation.isPending}
            >
              {doctorMutation.isPending ? (
                <>
                  <Spinner className="size-4 mr-1.5 animate-spin" />
                  诊断中...
                </>
              ) : (
                '运行诊断'
              )}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Error state */}
      {doctorMutation.isError ? (
        <Card className="border border-red-500/30 bg-card/95">
          <CardContent className="py-4">
            <div className="flex items-center gap-2 text-sm text-red-400">
              <XCircle className="size-4 shrink-0" />
              {doctorMutation.error instanceof Error
                ? doctorMutation.error.message
                : '诊断请求失败，请稍后重试。'}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Results */}
      {report ? (
        <div className="space-y-4">
          {/* Overall status */}
          <Card className="border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
            <CardHeader>
              <div className="flex items-center justify-between gap-3">
                <CardTitle className="text-lg text-foreground">诊断结果</CardTitle>
                <Badge variant="outline" className={overallBadgeClasses(report.overall)}>
                  <span className="flex items-center gap-1.5">
                    {overallIcon(report.overall)}
                    {overallLabel(report.overall)}
                  </span>
                </Badge>
              </div>
            </CardHeader>
            <CardContent>
              <div className="text-sm text-muted-foreground">
                共 {report.checks.length} 项检查，
                {report.checks.filter((c) => c.status === 'ok').length} 项通过，
                {report.checks.filter((c) => c.status === 'warning').length} 项警告，
                {report.checks.filter((c) => c.status === 'error').length} 项异常。
              </div>
            </CardContent>
          </Card>

          {/* Check list */}
          <div className="space-y-3">
            {report.checks.map((check, index) => {
              const expanded = expandedChecks.has(index)
              const hasDetail = Boolean(check.detail)
              return (
                <Card key={index} size="sm" className="border border-border bg-card/95">
                  <CardContent className="py-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-foreground">{check.name}</span>
                          <Badge variant="outline" className={checkBadgeClasses(check.status)}>
                            {checkStatusLabel(check.status)}
                          </Badge>
                        </div>
                        <div className="mt-1 text-sm text-muted-foreground">{check.message}</div>
                      </div>
                      {hasDetail ? (
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-7 shrink-0"
                          onClick={() => toggleDetail(index)}
                        >
                          {expanded ? (
                            <CaretDown className="size-4" />
                          ) : (
                            <CaretRight className="size-4" />
                          )}
                        </Button>
                      ) : null}
                    </div>
                    {hasDetail && expanded ? (
                      <div className="mt-3 rounded-lg border border-border bg-muted/35 p-3 text-xs leading-5 text-muted-foreground whitespace-pre-wrap">
                        {check.detail}
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              )
            })}
          </div>

          {/* Recommendations */}
          {report.recommendations.length > 0 ? (
            <Card className="border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
              <CardHeader>
                <CardTitle className="text-base text-foreground">建议</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  {report.recommendations.map((rec, index) => (
                    <li key={index} className="flex items-start gap-2 text-sm text-muted-foreground">
                      <span className="mt-1 size-1.5 shrink-0 rounded-full bg-primary/50" />
                      {rec}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
