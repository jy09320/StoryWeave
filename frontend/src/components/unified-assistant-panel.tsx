import { useState, useRef, useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { PaperPlaneRight, Spinner } from '@phosphor-icons/react'
import { ToolResultCard } from '@/components/tool-result-card'
import { sendUnifiedAssistantMessage, applyChapters } from '@/services/ai'
import { applyCharacterPatch, applyWorldSettingPatch } from '@/services/project-asset-ai'
import { queryClient } from '@/lib/query-client'
import { toast } from 'sonner'
import type { ToolCallResult, ApplyAction } from '@/types/api'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  toolCalls?: ToolCallResult[]
  applyActions?: ApplyAction[]
  version?: number
}

interface UnifiedAssistantPanelProps {
  projectId: string
  stateVersion?: number
}

export function UnifiedAssistantPanel({ projectId, stateVersion }: UnifiedAssistantPanelProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [applyingAction, setApplyingAction] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages])

  const handleSend = async () => {
    if (!input.trim() || isLoading) return

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: input.trim(),
    }
    setMessages(prev => [...prev, userMessage])
    setInput('')
    setIsLoading(true)

    try {
      const response = await sendUnifiedAssistantMessage(projectId, {
        message: userMessage.content,
      })

      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: response.reply,
        toolCalls: response.tool_calls,
        applyActions: response.apply_actions,
        version: stateVersion,
      }
      setMessages(prev => [...prev, assistantMessage])
    } catch (error) {
      toast.error('AI 助手请求失败')
    } finally {
      setIsLoading(false)
    }
  }

  const handleApply = async (action: ApplyAction, version?: number) => {
    setApplyingAction(JSON.stringify(action))
    try {
      if (action.action_type === 'create_character' || action.action_type === 'update_character') {
        await applyCharacterPatch(projectId, { actions: action.data.actions as any[] })
        toast.success('角色已写入')
      } else if (action.action_type === 'update_world_setting') {
        await applyWorldSettingPatch(projectId, { patch: action.data.patch as any })
        toast.success('世界观已更新')
      } else if (action.action_type === 'create_chapters') {
        await applyChapters(projectId, { chapters: action.data.chapters as any[] }, version)
        await queryClient.invalidateQueries({ queryKey: ['project', projectId] })
        toast.success('章节已创建')
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : '应用写入失败')
    } finally {
      setApplyingAction(null)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <ScrollArea className="flex-1 p-4" ref={scrollRef}>
        <div className="space-y-4">
          {messages.map(msg => (
            <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-[80%] rounded-lg p-3 ${msg.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-muted'}`}>
                <div className="text-sm">{msg.content}</div>
                {msg.toolCalls?.map((tc, i) => (
                  <ToolResultCard
                    key={i}
                    toolCall={tc}
                    applyAction={msg.applyActions?.[i]}
                    onApply={action => handleApply(action, msg.version)}
                    isApplying={applyingAction === JSON.stringify(msg.applyActions?.[i])}
                  />
                ))}
              </div>
            </div>
          ))}
          {isLoading && (
            <div className="flex justify-start">
              <div className="rounded-lg bg-muted p-3">
                <Spinner className="size-4 animate-spin" />
              </div>
            </div>
          )}
        </div>
      </ScrollArea>
      <div className="border-t p-4">
        <div className="flex gap-2">
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.shiftKey && handleSend()}
            placeholder="输入消息..."
            disabled={isLoading}
          />
          <Button onClick={handleSend} disabled={isLoading || !input.trim()}>
            <PaperPlaneRight className="size-4" />
          </Button>
        </div>
      </div>
    </div>
  )
}
