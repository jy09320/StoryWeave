import { cn } from '@/lib/utils'

const MODES = [
  { key: 'auto', label: '自动', title: '自动选择最佳模式' },
  { key: 'polish', label: '润色', title: '润色语言，保持内容不变' },
  { key: 'rewrite', label: '改写', title: '改写表达，保持情节不变' },
  { key: 'rework', label: '重构', title: '大幅重构内容' },
  { key: 'anti-detect', label: '反检测', title: '降低 AI 检测概率' },
  { key: 'spot-fix', label: '定点修复', title: '定点修复特定问题' },
] as const

interface RevisionModeSelectorProps {
  value: string
  onChange: (mode: string) => void
}

export function RevisionModeSelector({ value, onChange }: RevisionModeSelectorProps) {
  return (
    <div className="flex flex-row gap-2">
      {MODES.map((mode) => (
        <button
          key={mode.key}
          type="button"
          title={mode.title}
          className={cn(
            'rounded-full border px-3 py-1 text-sm font-medium transition-colors',
            value === mode.key
              ? 'border-primary bg-primary/15 text-primary'
              : 'border-border bg-background text-muted-foreground hover:border-primary/25',
          )}
          onClick={() => onChange(mode.key)}
        >
          {mode.label}
        </button>
      ))}
    </div>
  )
}
