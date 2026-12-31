import type { AIGCDetectionResult } from '@/types/api'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

const FEATURE_LABELS: Record<string, string> = {
  paragraph_uniformity: '段落均匀度',
  hedge_density: '模糊词密度',
  transition_repetition: '过渡词重复',
  list_structure: '列表结构',
  sentence_uniformity: '句式均匀度',
  vocabulary_diversity: '词汇多样性',
  opening_diversity: '开头多样性',
}

const FEATURE_KEYS = [
  'paragraph_uniformity',
  'hedge_density',
  'transition_repetition',
  'list_structure',
  'sentence_uniformity',
  'vocabulary_diversity',
  'opening_diversity',
] as const

const VERDICT_MAP: Record<string, { label: string; className: string }> = {
  likely_human: { label: '可能为人类撰写', className: 'bg-green-500/15 text-green-700 dark:text-green-400' },
  uncertain: { label: '不确定', className: 'bg-amber-500/15 text-amber-700 dark:text-amber-400' },
  likely_ai: { label: '可能为 AI 生成', className: 'bg-red-500/15 text-red-700 dark:text-red-400' },
}

function scoreColor(score: number): string {
  if (score < 30) return 'text-green-600 dark:text-green-400'
  if (score <= 70) return 'text-amber-600 dark:text-amber-400'
  return 'text-red-600 dark:text-red-400'
}

function scoreStrokeColor(score: number): string {
  if (score < 30) return '#16a34a'
  if (score <= 70) return '#d97706'
  return '#dc2626'
}

function barColor(score: number): string {
  if (score < 30) return 'bg-green-500'
  if (score <= 70) return 'bg-amber-500'
  return 'bg-red-500'
}

interface AIGCDetectionDisplayProps {
  result: AIGCDetectionResult
}

export function AIGCDetectionDisplay({ result }: AIGCDetectionDisplayProps) {
  const { ai_score, verdict, features, summary } = result

  // SVG circle progress
  const radius = 40
  const circumference = 2 * Math.PI * radius
  const strokeDashoffset = circumference - (ai_score / 100) * circumference

  const verdictInfo = VERDICT_MAP[verdict] ?? VERDICT_MAP.uncertain

  return (
    <Card>
      <CardHeader>
        <CardTitle>AIGC 检测</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Circular progress + verdict */}
        <div className="flex items-center gap-4">
          <div className="relative h-24 w-24 shrink-0">
            <svg className="h-24 w-24 -rotate-90" viewBox="0 0 100 100">
              <circle
                cx="50"
                cy="50"
                r={radius}
                fill="none"
                stroke="currentColor"
                className="text-muted/30"
                strokeWidth="8"
              />
              <circle
                cx="50"
                cy="50"
                r={radius}
                fill="none"
                stroke={scoreStrokeColor(ai_score)}
                strokeWidth="8"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={strokeDashoffset}
                className="transition-all duration-500"
              />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <span className={`text-xl font-bold ${scoreColor(ai_score)}`}>{ai_score}</span>
              <span className="text-[10px] text-muted-foreground">AI 分数</span>
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <span className="text-sm text-muted-foreground">判定结果</span>
            <Badge className={verdictInfo.className}>{verdictInfo.label}</Badge>
          </div>
        </div>

        {/* Feature bars */}
        <div className="space-y-2">
          {FEATURE_KEYS.map((key) => {
            const value = features[key] ?? 0
            return (
              <div key={key} className="flex items-center gap-2">
                <span className="w-24 shrink-0 text-xs text-muted-foreground">
                  {FEATURE_LABELS[key]}
                </span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted/30">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${barColor(value)}`}
                    style={{ width: `${Math.min(100, Math.max(0, value))}%` }}
                  />
                </div>
                <span className="w-8 text-right text-xs font-medium tabular-nums">
                  {value.toFixed(0)}
                </span>
              </div>
            )
          })}
        </div>

        {/* Summary */}
        <p className="text-sm text-muted-foreground">{summary}</p>
      </CardContent>
    </Card>
  )
}
