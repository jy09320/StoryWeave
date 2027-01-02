import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, BookOpenText } from '@phosphor-icons/react'

import { CanonPanel } from '@/components/reader/canon-panel'
import { useSourceJob } from '@/hooks/use-source-job'
import { storyState } from '@/services/canon'
import { ReaderConflict } from '@/lib/api-client'
import { ModelSetup } from '@/components/ai/model-setup'
import { getAIRuntimeSettings } from '@/services/ai'
import { ReaderControls } from '@/components/reader/reader-controls'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/contexts/auth-context'
import { getProject } from '@/services/projects'
import { cancelRun, readerEnabled, readRun, resume, startRun, subscribeRun } from '@/services/reading'
import type { Run } from '@/types/reading'

export function ReaderPage() {
  const { user } = useAuth()
  const { projectId } = useParams()
  return user && projectId
    ? <Book key={user.id + ':' + projectId} owner={user.id} projectId={projectId} />
    : null
}

function Book({ owner, projectId }: { owner: string; projectId: string }) {
  const [target, setTarget] = useState<{ id: string; previous?: Run }>()
  const [attempt, setAttempt] = useState(0)
  const book = useQuery({
    queryKey: ['reader', owner, projectId, target?.id, attempt],
    retry: false, gcTime: 0, refetchOnWindowFocus: false, refetchOnReconnect: false,
    queryFn: async () => {
      const project = await getProject(projectId)
      const enabled = await readerEnabled()
      if (!enabled) return { project, enabled }
      const last = target ? undefined : await resume(projectId)
      const id = target?.id ?? last?.run_id
      if (!id) return { project, enabled }
      const run = await readRun(id).catch(error => {
        if (error instanceof ReaderConflict) return null
        throw error
      })
      if (!run) {
        const position = last ?? await resume(projectId)
        return { project, enabled, unavailable: true, chapterId: position?.chapter_id }
      }
      if (run.project_id !== projectId) throw new Error('无法打开这本书')
      return { project, enabled, run }
    },
  })
  const { project, enabled, run } = book.data ?? {}
  const state = useQuery({
    queryKey: ['canon', owner, projectId, 'state'],
    queryFn: ({ signal }) => storyState(projectId, signal),
    enabled: project?.state_version != null, retry: false, gcTime: 0, refetchOnWindowFocus: 'always',
  })
  useSourceJob(owner, projectId, state.data?.lookup_job_id)
  const basis = run?.action?.stamp ?? run?.stamp
  const outOfDate = !!basis && !!state.data && state.data.state_version >= basis.state_version &&
    (state.data.revision_id !== basis.revision_id || state.data.state_version !== basis.state_version ||
     state.data.source_epoch !== basis.source_epoch)
  const chapter = project?.chapters.find(ch => ch.id === (run?.chapter_id ?? book.data?.chapterId)) ?? project?.chapters[0]
  const open = (id: string, previous?: Run) => {
    void state.refetch()
    setTarget({ id, previous })
    setAttempt(n => n + 1)
  }
  return (
    <main className="min-h-dvh bg-background px-5 pb-20 text-foreground">
      <div className="mx-auto max-w-[42rem]">
        <nav className="flex items-center justify-between gap-3 border-b py-5 text-sm text-muted-foreground">
          <Link className="flex items-center gap-2 hover:text-primary" to="/workspace"><ArrowLeft />工作台</Link>
          <span className="hidden truncate sm:inline">{project?.title}</span>
          {project?.state_version != null && <CanonPanel projectId={projectId} chapters={project.chapters}
            revisionId={run?.stamp.revision_id ?? undefined} updates={state.data?.candidate_revision_ids?.length} onSwitch={() => { void book.refetch() }} />}
          {chapter && <Link className="shrink-0 hover:text-primary" to={'/projects/' + projectId + '/editor/' + chapter.id}>编辑正文</Link>}
        </nav>
        {book.isPending && <p className="py-12">正在翻开上次读到的章节…</p>}
        {book.isError && <p role="alert" className="py-12">无法打开这本书，请确认账号和资料版本。<Button variant="link" onClick={() => book.refetch()}>重试</Button></p>}
        {chapter && <>
          {book.data?.unavailable && <p className="mt-5">上次试读的依据已失效，可重新试读。</p>}
          <header className="mb-9 mt-12">
            <BookOpenText className="mb-4 size-6 text-primary" />
            <h1 className="font-serif text-3xl font-semibold leading-snug">{chapter.title}</h1>
          </header>
          {chapter.plain_text && !run?.action?.revision_id &&
            <p className="mb-6 whitespace-pre-wrap break-words font-serif text-lg leading-9">{chapter.plain_text}</p>}
          {run ? <Pages key={run.run_id + ':' + attempt} initial={run} previous={target?.previous} outOfDate={outOfDate}
            positionKey={['ouki', owner, projectId, run.run_id].join(':')} open={open} />
            : enabled ? <Begin key={chapter.id + ':' + state.data?.state_version} project={projectId} chapter={chapter.id}
              openings={chapter.plain_text || chapter.order_index !== 1 ? [] : state.data?.openings ?? []} open={open} />
              : <p>试读暂未开放，已采纳的章节仍可编辑。</p>}
        </>}
      </div>
    </main>
  )
}

function Begin({ project, chapter, open, openings }: {
  project: string; chapter: string; open: (id: string) => void; openings: { id: string; text: string }[]
}) {
  const [setup, setSetup] = useState(false)
  const [opening, setOpening] = useState('')
  const [key, setKey] = useState(() => crypto.randomUUID())
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  return <>
    <ModelSetup open={setup} close={() => setSetup(false)} />
    {!!openings.length && <fieldset disabled={busy} className="mb-6 space-y-3 rounded-xl border p-4">
      <legend>选择开篇草稿</legend>
      <label className="block"><input type="radio" name="opening" checked={!opening}
        onChange={() => { setOpening(''); setKey(crypto.randomUUID()) }} /> 直接生成</label>
      {openings.map(item => <label key={item.id} className="flex gap-3">
        <input type="radio" name="opening" checked={opening === item.id}
          onChange={() => { setOpening(item.id); setKey(crypto.randomUUID()) }} />
        <span className="max-h-36 overflow-auto whitespace-pre-wrap break-words">{item.text}</span>
      </label>)}
      <p className="text-sm text-muted-foreground">开始试读后，选中的开篇会和续写一起进入草稿。采纳后才写入正文。</p>
    </fieldset>}
    <Button disabled={busy} onClick={async () => {
    setBusy(true)
    try {
      if (!(await getAIRuntimeSettings()).api_key_masked) return setSetup(true)
      open(await startRun(project, chapter, key, opening || undefined))
    }
    catch { setFailed(true) }
    finally { setBusy(false) }
  }}>{busy ? '正在准备试读…' : failed ? '重试' : '开始试读'}</Button>
  </>
}

interface PageProps {
  outOfDate: boolean
  initial: Run
  previous?: Run
  positionKey: string
  open: (id: string, previous?: Run) => void
}

function Pages({ initial, previous, positionKey, open, outOfDate }: PageProps) {
  const [run, setRun] = useState(initial)
  const [disconnected, setDisconnected] = useState(false)
  const [retry, setRetry] = useState(0)
  const [stopping, setStopping] = useState(false)
  const subscription = useRef<AbortController | null>(null)
  const active = ['running', 'queued'].includes(run.status)
  const [offset] = useState(() => ({ seq: initial.last_seq }))
  useEffect(() => {
    const restore = requestAnimationFrame(() => window.scrollTo(0, Number(localStorage.getItem(positionKey)) || 0))
    const save = () => localStorage.setItem(positionKey, String(window.scrollY))
    window.addEventListener('scroll', save, { passive: true })
    return () => {
      cancelAnimationFrame(restore)
      window.removeEventListener('scroll', save)
    }
  }, [positionKey])

  useEffect(() => {
    if (outOfDate || !active || stopping) return
    const controller = new AbortController()
    subscription.current = controller
    const { signal } = controller
    async function watch() {
      try {
        for await (const event of subscribeRun(initial.run_id, offset.seq, signal)) {
          if (signal.aborted) return
          offset.seq = event.seq
          const terminal = ['done', 'cancelled', 'blocked'].includes(event.kind)
          setRun(current => current.status === 'cancelled' ? current : {
            ...current, status: terminal ? event.kind : 'running', last_seq: event.seq,
            events: [...current.events, event],
          })
          if (terminal) return
        }
      } catch {
        // Retain visible text. A reconnect resumes at the last complete frame.
      }
      if (!signal.aborted) setDisconnected(true)
    }
    void watch()
    return () => controller.abort()
  }, [initial.run_id, offset, retry, outOfDate, active, stopping])

  async function stop() {
    // Freeze at the rendered prefix before waiting for the server acknowledgement.
    subscription.current?.abort()
    setStopping(true)
    setDisconnected(false)
    try {
      const status = await cancelRun(initial.run_id)
      setRun(current => ({ ...current, status }))
    } catch (error) {
      // Replay from the last complete frame even if React batched the busy states.
      setRetry(n => n + 1)
      throw error
    } finally {
      setStopping(false)
    }
  }

  return <>
    <ReaderControls run={run} outOfDate={outOfDate} previous={previous} open={open}
      stopping={stopping} onCancel={stop} />
    {!outOfDate && disconnected && active && !stopping &&
      <Button variant="outline" onClick={() => { setDisconnected(false); setRetry(n => n + 1) }}>重新连接</Button>}
  </>
}
