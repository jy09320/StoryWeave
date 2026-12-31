import { CaretLeft, CaretRight } from '@phosphor-icons/react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

type SidebarTab = 'ai-result' | 'memory' | 'report' | 'trace'

const SIDEBAR_TABS: { key: SidebarTab; label: string }[] = [
  { key: 'ai-result', label: 'AI 结果' },
  { key: 'memory', label: '章节记忆' },
  { key: 'report', label: '连续性报告' },
  { key: 'trace', label: 'Trace' },
]

interface EditorSidebarProps {
  isOpen: boolean
  onToggle: () => void
  activeTab: SidebarTab
  onTabChange: (tab: SidebarTab) => void
  children: React.ReactNode
}

export function EditorSidebar({
  isOpen,
  onToggle,
  activeTab,
  onTabChange,
  children,
}: EditorSidebarProps) {
  if (!isOpen) {
    return (
      <div className="flex h-full w-12 shrink-0 items-center justify-center border-l border-border bg-card/95">
        <Button variant="ghost" size="icon" onClick={onToggle} aria-label="展开侧边栏">
          <CaretLeft className="h-4 w-4" />
        </Button>
      </div>
    )
  }

  return (
    <div className="flex h-full w-[420px] shrink-0 flex-col border-l border-border bg-card/95">
      {/* Collapse button + tab bar */}
      <div className="flex items-start gap-1 pt-4">
        <Button
          variant="ghost"
          size="icon"
          className="ml-2 mt-0.5 shrink-0"
          onClick={onToggle}
          aria-label="折叠侧边栏"
        >
          <CaretRight className="h-4 w-4" />
        </Button>

        <div className="flex flex-1 gap-1 rounded-lg bg-muted/35 p-1 mr-4">
          {SIDEBAR_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              className={cn(
                'flex-1 rounded-lg px-3 py-2 text-sm font-medium transition',
                activeTab === tab.key
                  ? 'bg-background text-foreground shadow-sm'
                  : 'text-muted-foreground hover:text-foreground',
              )}
              onClick={() => onTabChange(tab.key)}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Tab content */}
      <div className="flex-1 overflow-y-auto">{children}</div>
    </div>
  )
}
