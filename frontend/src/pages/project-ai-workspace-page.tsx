import { useMemo, useState } from 'react'
import { useScrollReveal, useStaggerReveal } from '@/hooks/use-scroll-reveal'
import { useQuery } from '@tanstack/react-query'
import { useParams } from 'react-router-dom'
import {
  Robot,
  CheckCircle,
  Clock,
  Spinner,
  Plus,
  Trash,
  Warning,
} from '@phosphor-icons/react'
import { toast } from 'sonner'

import { UnifiedAssistantPanel } from '@/components/unified-assistant-panel'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { EmptyState } from '@/components/empty-state'
import { LoadingState } from '@/components/loading-state'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  type ProjectAIWorkspaceDetailTab,
  type ProjectAIWorkspaceSession,
  type ProjectAIWorkspaceSessionState,
  useProjectAIWorkspaceStore,
} from '@/lib/project-ai-workspace'
import { getProject } from '@/services/projects'
import type { ProjectDetail } from '@/types/api'

type SessionTaskStatus = ProjectAIWorkspaceSessionState['taskStatus']

const tabOptions: Array<{ key: ProjectAIWorkspaceDetailTab; label: string }> = [
  { key: 'result', label: '结果' },
  { key: 'context', label: '上下文' },
  { key: 'task', label: '任务' },
]

function displaySessionTitle(session: ProjectAIWorkspaceSession) {
  if (!session.assetType) {
    return session.title || 'AI 助手'
  }
  if (session.assetType === 'story_qa') {
    const title = session.title.replace(/^故事问答\s*\/\s*/, '').trim()
    return !title || title === '默认会话' ? '故事问答' : title
  }
  const title = session.title.replace(/^角色助手\s*\/\s*/, '').replace(/^世界观助手\s*\/\s*/, '').trim()
  if (!title || title === '默认会话') {
    return session.assetType === 'project_character' ? '角色助手' : '世界观助手'
  }
  return title
}

function statusBadge(status: SessionTaskStatus) {
  if (status === 'running') {
    return {
      label: '执行中',
      className: 'border-sky-500/25 bg-sky-500/10 text-sky-300',
      icon: Spinner,
    }
  }
  if (status === 'done') {
    return {
      label: '已完成',
      className: 'border-emerald-500/25 bg-emerald-500/10 text-emerald-300',
      icon: CheckCircle,
    }
  }
  if (status === 'failed') {
    return {
      label: '失败',
      className: 'border-rose-500/25 bg-rose-500/10 text-rose-300',
      icon: Warning,
    }
  }
  return {
    label: '空闲',
    className: 'border-border bg-background text-muted-foreground',
    icon: Clock,
  }
}

export function ProjectAIWorkspacePage() {
  const { projectId } = useParams<{ projectId: string }>()
  const { state: workspaceState, actions } = useProjectAIWorkspaceStore(projectId)
  const { sessions, activeSessionId, detailTab, sessionStateMap } = workspaceState

  const projectQuery = useQuery<ProjectDetail, Error>({
    queryKey: ['project', projectId],
    queryFn: () => getProject(projectId ?? ''),
    enabled: Boolean(projectId),
    staleTime: 60_000,
  })

  const [deleteSessionTarget, setDeleteSessionTarget] = useState<ProjectAIWorkspaceSession | null>(null)

  const activeSession = useMemo(
    () => sessions.find((item) => item.id === activeSessionId) ?? sessions[0] ?? null,
    [activeSessionId, sessions],
  )
  const activeSessionState = activeSession ? sessionStateMap[activeSession.id] ?? null : null
  const project = projectQuery.data ?? null

  function handleCreateSession() {
    actions.createSession()
    actions.setDetailTab('result')
  }

  function handleDeleteSessionConfirm() {
    if (!deleteSessionTarget) return
    actions.deleteSession(deleteSessionTarget.id)
    actions.setDetailTab('task')
    toast.success('会话已删除')
    setDeleteSessionTarget(null)
  }

  const sectionRevealRef = useScrollReveal<HTMLElement>()
  const sessionListStaggerRef = useStaggerReveal<HTMLDivElement>()

  if (!projectId) {
    return <EmptyState title="缺少项目标识" description="当前路由中没有有效的项目 ID。" />
  }

  if (projectQuery.isLoading || sessions.length === 0) {
    return <LoadingState label="正在加载 AI 工作区..." />
  }

  if (projectQuery.isError || !project) {
    return (
      <EmptyState
        title="AI 工作区加载失败"
        description={projectQuery.error?.message || '未能读取当前项目。'}
        action={
          <Button variant="outline" onClick={() => projectQuery.refetch()}>
            重新加载
          </Button>
        }
      />
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <section ref={sectionRevealRef} className="grid min-h-0 flex-1 overflow-hidden rounded-xl border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)] xl:grid-cols-[300px_minmax(0,1fr)_360px]">
        <aside className="min-h-0 border-b border-border bg-muted/15 xl:border-b-0 xl:border-r">
          <Card className="flex h-full min-h-0 flex-col rounded-none border-0 bg-transparent shadow-none">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg">
                <Robot className="size-4 text-primary" />
                会话树
              </CardTitle>
            </CardHeader>
            <CardContent className="min-h-0 flex-1 space-y-4 overflow-y-auto">
              <div ref={sessionListStaggerRef} className="space-y-4">
                <SessionGroup
                  title="AI 助手"
                  icon={Robot}
                  sessions={sessions}
                  activeSessionId={activeSessionId}
                  sessionStateMap={sessionStateMap}
                  onSelect={(sessionId) => actions.setActiveSessionId(sessionId)}
                  onCreate={handleCreateSession}
                  onDelete={setDeleteSessionTarget}
                />
              </div>
            </CardContent>
          </Card>
        </aside>

        <div className="min-h-0 border-b border-border xl:border-b-0 xl:border-r">
          {activeSession && (
            <UnifiedAssistantPanel projectId={project.id} stateVersion={project.state_version ?? undefined} />
          )}
        </div>

        <aside className="min-h-0 overflow-hidden bg-muted/10">
          <Card className="flex h-full min-h-0 flex-col rounded-none border-0 bg-transparent shadow-none">
            <CardHeader>
              <div className="grid grid-cols-3 rounded-xl bg-muted/70 p-1">
                {tabOptions.map((tab) => (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => actions.setDetailTab(tab.key)}
                    className={[
                      'rounded-lg px-3 py-2 text-sm font-medium transition',
                      detailTab === tab.key
                        ? 'bg-background text-foreground shadow-sm'
                        : 'text-muted-foreground hover:text-foreground',
                    ].join(' ')}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </CardHeader>
            <CardContent className="min-h-0 flex-1 space-y-4 overflow-y-auto">
              {detailTab === 'result' ? (
                <ResultTab
                  session={activeSession}
                  state={activeSessionState}
                />
              ) : null}
              {detailTab === 'context' ? <ContextTab project={project} /> : null}
              {detailTab === 'task' ? <TaskTab session={activeSession} state={activeSessionState} /> : null}
            </CardContent>
          </Card>

        </aside>
      </section>

      <AlertDialog open={deleteSessionTarget !== null} onOpenChange={(open) => { if (!open) setDeleteSessionTarget(null) }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>确认删除</AlertDialogTitle>
            <AlertDialogDescription>
              确认删除「{deleteSessionTarget?.title}」吗？该会话的消息、上传文件引用和待应用结果都会清除。此操作不可撤销。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>取消</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={handleDeleteSessionConfirm}
            >
              删除
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function SessionGroup({
  title,
  icon: Icon,
  sessions,
  activeSessionId,
  sessionStateMap,
  onSelect,
  onCreate,
  onDelete,
}: {
  title: string
  icon: typeof Robot
  sessions: ProjectAIWorkspaceSession[]
  activeSessionId: string | null
  sessionStateMap: Record<string, ProjectAIWorkspaceSessionState>
  onSelect: (sessionId: string) => void
  onCreate: () => void
  onDelete: (session: ProjectAIWorkspaceSession) => void
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-medium text-foreground">
          <Icon className="size-4 text-primary" />
          {title}
        </div>
        <button
          type="button"
          onClick={onCreate}
          className="inline-flex size-7 items-center justify-center rounded-full border border-border bg-background text-muted-foreground transition hover:text-foreground"
        >
          <Plus className="size-3.5" />
        </button>
      </div>
      <div className="space-y-2">
        {sessions.map((session) => (
          <div
            key={session.id}
            className={[
              'flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-left transition',
              session.id === activeSessionId
                ? 'border-primary/30 bg-primary/10'
                : 'border-border bg-background/90 hover:border-primary/20 hover:bg-muted/50',
            ].join(' ')}
          >
            <button type="button" className="min-w-0 flex-1 text-left" onClick={() => onSelect(session.id)}>
              <div className="truncate text-sm font-medium text-foreground">{displaySessionTitle(session)}</div>
              <div className="mt-1 truncate text-xs text-muted-foreground">
                {sessionStateMap[session.id]?.updatedAt
                  ? `最近更新：${new Date(sessionStateMap[session.id].updatedAt as string).toLocaleTimeString('zh-CN')}`
                  : '尚未开始'}
              </div>
            </button>
            <StatusPill status={sessionStateMap[session.id]?.taskStatus ?? 'idle'} compact />
            <button
              type="button"
              title="删除会话"
              className="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-muted-foreground transition hover:bg-rose-500/10 hover:text-rose-500"
              onClick={(event) => {
                event.stopPropagation()
                onDelete(session)
              }}
            >
              <Trash className="size-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}

function StatusPill({ status, compact = false }: { status: SessionTaskStatus; compact?: boolean }) {
  const meta = statusBadge(status)
  const Icon = meta.icon

  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-1 text-xs ${meta.className}`}>
      <Icon className={compact && status === 'running' ? 'size-3 animate-spin' : 'size-3'} />
      {!compact ? meta.label : null}
    </span>
  )
}

function ResultTab({
  session,
  state,
}: {
  session: ProjectAIWorkspaceSession | null
  state: ProjectAIWorkspaceSessionState | null
}) {
  if (!session || !state) {
    return null
  }

  // story_qa: 展示来源引用
  if (session.assetType === 'story_qa') {
    const hasSources = state.latestQASources.length > 0
    const typeLabel: Record<string, string> = {
      chapter: '章节',
      entity: '实体',
      event: '事件',
      relation: '关系',
      open_loop: '伏笔',
    }
    return (
      <div className="space-y-4">
        <div className="text-sm font-medium text-foreground">引用来源</div>
        {hasSources ? (
          <div className="space-y-2">
            {state.latestQASources.map((src, index) => (
              <div key={`${src.label}-${index}`} className="rounded-xl border border-border bg-muted/50 p-3">
                <div className="flex items-center gap-2">
                  <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary">
                    {typeLabel[src.type] ?? src.type}
                  </span>
                  <span className="text-sm font-medium text-foreground">
                    {src.chapter_order != null ? `第 ${src.chapter_order + 1} 章 · ` : ''}{src.label}
                  </span>
                </div>
                {src.excerpt ? (
                  <div className="mt-1.5 text-xs leading-5 text-muted-foreground line-clamp-2">{src.excerpt}</div>
                ) : null}
              </div>
            ))}
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-border bg-muted/20 p-4 text-sm leading-6 text-muted-foreground">
            提问后这里会展示 AI 引用的来源。
          </div>
        )}
        {state.latestQAQueryTerms.length > 0 ? (
          <div>
            <div className="mb-2 text-xs text-muted-foreground">检索词</div>
            <div className="flex flex-wrap gap-1.5">
              {state.latestQAQueryTerms.map((term) => (
                <span key={term} className="rounded-full border border-border bg-background px-2 py-0.5 text-xs text-muted-foreground">
                  {term}
                </span>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    )
  }

  const hasWorldResult = session.assetType === 'world_setting' && state.latestWorldPatch
  const hasCharacterResult = session.assetType === 'project_character' && state.latestCharacterActions?.length

  return (
    <div className="space-y-4">
      <div className="text-sm font-medium text-foreground">当前结果</div>

      {hasWorldResult ? (
        <div className="space-y-2">
          {Object.entries(state.latestWorldPatch ?? {}).map(([key, value]) =>
            value ? (
              <div key={key} className="rounded-xl border border-border bg-muted/50 p-3">
                <div className="text-xs uppercase tracking-[0.18em] text-muted-foreground">{key}</div>
                <div className="mt-2 whitespace-pre-wrap text-sm leading-6 text-foreground/85">{value}</div>
              </div>
            ) : null,
          )}
        </div>
      ) : null}

      {hasCharacterResult ? (
        <div className="space-y-2">
          {(state.latestCharacterActions ?? []).map((action, index) => (
            <div key={`${action.name}-${index}`} className="rounded-xl border border-border bg-muted/50 p-3">
              <div className="text-sm font-medium text-foreground">
                {index + 1}. {action.name}
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                {action.role_label || action.summary || action.profile || action.description || '暂无附加说明'}
              </div>
            </div>
          ))}
        </div>
      ) : null}

      {!hasWorldResult && !hasCharacterResult ? (
        <div className="rounded-xl border border-dashed border-border bg-muted/20 p-4 text-sm leading-6 text-muted-foreground">
          当前会话还没有结构化结果。生成完成后，这里会展示待写入内容。
        </div>
      ) : null}

      {state.notes.length > 0 && (hasWorldResult || hasCharacterResult) ? (
        <div className="rounded-xl border border-border bg-background p-3">
          <div className="text-sm font-medium text-foreground">说明</div>
          <ul className="mt-2 space-y-1 text-xs leading-5 text-muted-foreground">
            {state.notes.map((note, index) => (
              <li key={`${index}-${note}`}>- {note}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}

function ContextTab({ project }: { project: ProjectDetail }) {
  return (
    <div className="space-y-3">
      <ContextBlock label="项目简介" value={project.description?.trim() || '暂无项目简介'} />
      <ContextBlock label="角色数量" value={`当前项目已绑定 ${project.project_characters.length} 名角色`} />
      <ContextBlock label="世界观标题" value={project.world_setting?.title || '尚未维护世界观'} />
      <ContextBlock label="最近章节" value={project.chapters[0]?.title || '当前项目还没有章节'} />
    </div>
  )
}

function TaskTab({
  session,
  state,
}: {
  session: ProjectAIWorkspaceSession | null
  state: ProjectAIWorkspaceSessionState | null
}) {
  if (!session || !state) {
    return null
  }

  const meta = statusBadge(state.taskStatus)

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-border bg-muted/50 p-4">
        <div className="text-sm font-medium text-foreground">{displaySessionTitle(session)}</div>
        <div className="mt-2 flex items-center gap-2">
          <Badge variant="outline" className={meta.className}>
            {meta.label}
          </Badge>
          <Badge variant="outline" className="">
            {session.assetType === 'project_character' ? '角色助手' : session.assetType === 'story_qa' ? '故事问答' : session.assetType === 'world_setting' ? '世界观助手' : 'AI 助手'}
          </Badge>
        </div>
        <div className="mt-3 text-xs leading-5 text-muted-foreground">
          {state.updatedAt ? `最近更新：${new Date(state.updatedAt).toLocaleString('zh-CN')}` : '当前还没有任务记录'}
        </div>
      </div>

      {state.lastError ? (
        <div className="rounded-xl border border-rose-500/20 bg-rose-500/8 p-4 text-xs leading-5 text-rose-200">
          {state.lastError}
        </div>
      ) : null}

      <div className="rounded-xl border border-border bg-background p-4 text-xs leading-6 text-muted-foreground">
        已上传文件 {state.uploadedFiles.length} 个，待应用结果{' '}
        {state.latestCharacterActions?.length ?? (state.latestWorldPatch ? 1 : 0)} 条。
      </div>
    </div>
  )
}

function ContextBlock({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-border bg-muted/50 p-4">
      <div className="text-xs uppercase tracking-[0.18em] text-muted-foreground">{label}</div>
      <div className="mt-2 text-sm leading-6 text-foreground/85">{value}</div>
    </div>
  )
}
