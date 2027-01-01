import { useEffect, useState } from 'react'
import { Spinner, X } from '@phosphor-icons/react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import type { AIModelOption } from '@/services/ai'
import { listModelCards } from '@/services/ai'
import type { ModelCard } from '@/types/api'

interface ModelPickerDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  selectedModelId: string
  availableModels: AIModelOption[]
  isLoadingModels: boolean
  hasSavedRuntimeKey?: boolean
  hideSettingsLink?: boolean
  onRefresh: () => void
  onSelect: (modelId: string) => void
}

function formatTokenCount(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1000) return `${Math.round(n / 1000)}K`
  return String(n)
}

function ModelCardBadges({ card }: { card: ModelCard | null }) {
  if (!card) return null
  return (
    <div className="mt-1.5 flex flex-wrap gap-1.5">
      <span className="rounded-full bg-muted/60 px-2 py-0.5 text-[10px] text-muted-foreground">
        输出上限 {formatTokenCount(card.max_output)}
      </span>
      <span className="rounded-full bg-muted/60 px-2 py-0.5 text-[10px] text-muted-foreground">
        上下文 {formatTokenCount(card.context_window)}
      </span>
      {card.temperature != null && (
        <span className="rounded-full bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-600">
          temp 固定 {card.temperature}
        </span>
      )}
      {card.capabilities.includes('reasoning') && (
        <span className="rounded-full bg-purple-500/10 px-2 py-0.5 text-[10px] text-purple-600">
          推理
        </span>
      )}
    </div>
  )
}

export function ModelPickerDialog({
  open,
  onOpenChange,
  selectedModelId,
  availableModels,
  isLoadingModels,
  hasSavedRuntimeKey = true,
  hideSettingsLink = false,
  onRefresh,
  onSelect,
}: ModelPickerDialogProps) {
  const [modelCards, setModelCards] = useState<Map<string, ModelCard>>(new Map())

  useEffect(() => {
    if (!open) return
    listModelCards().then((cards) => {
      const map = new Map<string, ModelCard>()
      for (const card of cards) {
        map.set(card.id, card)
        // Also index by lowercase for fuzzy matching
        map.set(card.id.toLowerCase(), card)
      }
      setModelCards(map)
    }).catch(() => { /* ignore */ })
  }, [open])

  function findCard(modelId: string): ModelCard | null {
    return modelCards.get(modelId) || modelCards.get(modelId.toLowerCase()) || null
  }
  useEffect(() => {
    if (!open) {
      return
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        onOpenChange(false)
      }
    }

    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [onOpenChange, open])

  if (!open) {
    return null
  }

  return (
    <div className="fixed inset-0 z-[80]">
      <button
        type="button"
        aria-label="关闭模型选择"
        className="absolute inset-0 bg-black/55 backdrop-blur-sm"
        onClick={() => onOpenChange(false)}
      />
      <div className="absolute left-1/2 top-1/2 z-[81] grid w-[min(720px,calc(100vw-32px))] -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-xl border border-border bg-popover shadow-[0_1px_3px_rgba(0,0,0,0.04)]">
        <div className="flex items-start justify-between gap-4 border-b border-border px-6 py-5">
          <div>
            <div className="text-lg font-semibold text-foreground">选择模型</div>
            <div className="mt-1 text-sm leading-6 text-muted-foreground">
              这里切换当前任务使用的模型，运行时配置仍在设置中心维护。
            </div>
          </div>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            className="inline-flex size-8 items-center justify-center rounded-full text-muted-foreground transition hover:bg-muted hover:text-foreground"
          >
            <X className="size-4" />
          </button>
        </div>

        <div className="space-y-4 px-6 py-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="rounded-xl border border-border bg-muted/40 px-3 py-2 text-sm text-foreground">
              当前模型：{selectedModelId || '未选择'}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" onClick={onRefresh} disabled={isLoadingModels || !hasSavedRuntimeKey}>
                {isLoadingModels ? <Spinner className="size-4 animate-spin" /> : null}
                {isLoadingModels ? '获取中...' : '刷新模型列表'}
              </Button>
              {!hideSettingsLink && <Link
                to="/settings"
                className="inline-flex h-9 items-center justify-center rounded-md border border-border px-3 text-sm text-foreground transition hover:bg-muted"
              >
                设置中心
              </Link>}
            </div>
          </div>

          {!hasSavedRuntimeKey ? (
            <div className="rounded-xl border border-amber-300/40 bg-amber-500/10 px-3 py-2 text-sm leading-6 text-amber-200">
              请先在设置中心保存可用的 API Key，再刷新模型列表。
            </div>
          ) : null}

          <ScrollArea className="h-[360px] rounded-xl border border-border bg-muted/20">
            <div className="space-y-2 p-3">
              {availableModels.length > 0 ? (
                availableModels.map((model) => {
                  const isSelected = model.id === selectedModelId

                  return (
                    <button
                      key={model.id}
                      type="button"
                      className={`flex w-full items-center justify-between rounded-xl border px-4 py-3 text-left transition ${
                        isSelected
                          ? 'border-primary bg-primary/10 text-primary'
                          : 'border-border bg-background/80 text-foreground hover:border-primary/30 hover:bg-muted/60'
                      }`}
                      onClick={() => {
                        onSelect(model.id)
                        onOpenChange(false)
                      }}
                    >
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-medium">
                          {findCard(model.id)?.display_name || model.id}
                        </div>
                        <div className="mt-0.5 text-xs text-muted-foreground">
                          {model.owned_by?.trim() ? `来源：${model.owned_by}` : '已连接模型'}
                          {findCard(model.id) && ` · ${findCard(model.id)!.provider}`}
                        </div>
                        <ModelCardBadges card={findCard(model.id)} />
                      </div>
                      <div className="shrink-0 text-xs">{isSelected ? '当前使用' : '切换'}</div>
                    </button>
                  )
                })
              ) : (
                <div className="rounded-xl border border-dashed border-border bg-background/60 px-4 py-6 text-sm leading-6 text-muted-foreground">
                  {hasSavedRuntimeKey ? '还没有加载模型列表。点击上方“刷新模型列表”后再选择。' : '暂无可选模型。'}
                </div>
              )}
            </div>
          </ScrollArea>
        </div>
      </div>
    </div>
  )
}
