import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { ModelSetup } from '@/components/ai/model-setup'
import { getAIRuntimeSettings } from '@/services/ai'
import { Button } from '@/components/ui/button'
import { SourceEvidence } from './source-evidence'
import { Textarea } from '@/components/ui/textarea'
import { ReaderConflict } from '@/lib/api-client'
import { queryClient } from '@/lib/query-client'
import { applyAction, nextInstruction, reviewRun, saveDraft, startRun } from '@/services/reading'
import type { Draft, ReaderAction, Run } from '@/types/reading'

const blockedHints = {
  configuration: '模型配置已失效，请确认个人 Key 和服务地址。',
  credentials: 'API Key 无效或已过期，请重新填写。',
  quota: '余额或可用额度不足，请检查提供商账户。',
  model: '模型不可用，请检查模型 ID 或更换模型。',
  throttled: '请求过多，请稍后重试。',
  connection: '连接失败或超时，请检查连接和 Base URL。',
  conflict: '后续内容与资料冲突，已暂停。',
  interrupted: '续写中断，已显示的段落仍保留。',
  incomplete: '短篇尚未完成。可以重试，或手改补齐结尾后保存全文。',
}

interface Props {
  outOfDate: boolean
  run: Run
  previous?: Run
  open: (id: string, previous?: Run) => void
  stopping: boolean
  onCancel: () => Promise<void>
}

function ReviewNotes({ id, visible, version }: { id: string; visible: number; version: number }) {
  const [pending, setPending] = useState(false)
  const [notes, setNotes] = useState<string[]>()
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  async function review() {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller
    setPending(true)
    setError('')
    try {
      const result = await reviewRun(id, visible, version, controller.signal)
      if (!controller.signal.aborted) setNotes(result)
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof ReaderConflict
        ? '内容已更新，建议已丢弃。' : '这次检查未完成，正文已保留。')
    } finally {
      request.current = null
      if (!controller.signal.aborted) setPending(false)
    }
  }

  return <aside className="space-y-2 text-muted-foreground" aria-live="polite">
    {notes ? <>
      <p>{notes.length ? '供改稿参考' : '本次检查没有发现明显问题。'}</p>
      <ul className="list-disc space-y-1 pl-5">{notes.map((note, i) => <li key={i}>{note}</li>)}</ul>
    </> : pending ? <p>正在检查，仍可继续阅读或手改。</p> : <>
      <Button variant="link" className="px-0" onClick={review}>深度检查（调用一次模型）</Button>
      <p>结合前 12 章的结尾和当前候选末尾 8000 字，检查人物变化和伏笔。只提供建议。</p>
    </>}
    {error && <p>{error}</p>}
  </aside>
}

export function ReaderControls({ run, previous, open, onCancel, outOfDate, stopping }: Props) {
  const [setup, setSetup] = useState(false)
  const article = useRef<HTMLElement>(null)
  const parts = run.events.filter(e => e.kind === 'segment' || e.kind === 'unverified')
  if (run.draft?.draft_version === 0) {
    parts.unshift({ seq: 0, kind: 'unverified', text: run.draft.text, evidence_ids: [] })
  }
  const generated = parts.map(e => e.text).join('\n')
  const [draft, setDraft] = useState<Draft | null>(run.draft?.draft_version ? run.draft : null)
  const [saved, setSaved] = useState(draft)
  const [saving, setSaving] = useState(false)
  const [busy, setBusy] = useState(false)
  const [warning, setWarning] = useState('')
  const [confirmation, setConfirmation] = useState<ReaderAction>()
  const [conflict, setConflict] = useState<{ chapter: string; retry: () => void }>()
  const [source, setSource] = useState<string>()
  const [direction, setDirection] = useState('')
  const [mode, setMode] = useState<'redirect' | 'next'>()
  const [cut, setCut] = useState<number>()
  const [selection, setSelection] = useState<number>()
  const retryKey = useRef<{ payload: string; key: string } | null>(null)
  const visible = draft?.visible_seq ?? parts.at(-1)?.seq ?? 0
  const uncertain = parts.some(e => e.kind === 'unverified' && e.seq <= visible)
  const evidenceIds = [...new Set(parts.flatMap(e => e.evidence_ids))]
  const active = !outOfDate && ['running', 'queued'].includes(run.status)
  const historical = run.status === 'superseded'
  const short = run.mode === 'short'
  const unfinished = short && (run.status !== 'done' || visible < run.last_seq - 1) && !saved?.draft_version
  const editable = !historical && !outOfDate && !run.action
  const unsaved = draft?.text !== saved?.text
  const locked = busy || saving || unsaved
  const undo = previous ?? (run.action?.revision_id || run.action?.kind === 'redirect' ? run : undefined)
  const reason = run.events.at(-1)?.reason

  useEffect(() => {
    function select() {
      const el = article.current
      const range = window.getSelection()
      if (!el || !range?.rangeCount || range.isCollapsed || !el.contains(range.anchorNode) || !el.contains(range.focusNode)) {
        setSelection(undefined)
        return
      }
      const end = range.getRangeAt(0)
      let length = 0
      for (const p of el.querySelectorAll('p')) {
        if (p.contains(end.endContainer)) {
          const prefix = document.createRange()
          prefix.selectNodeContents(p)
          prefix.setEnd(end.endContainer, end.endOffset)
          setSelection(length + Array.from(prefix.toString()).length)
          return
        }
        length += Array.from(p.textContent ?? '').length + 1
      }
    }
    document.addEventListener('selectionchange', select)
    return () => document.removeEventListener('selectionchange', select)
  }, [])

  async function persist(value: Draft) {
    setSaving(true)
    try {
      const result = await saveDraft(run.run_id, value)
      setSaved(result)
      setDraft(current => current && { ...current, draft_version: result.draft_version })
    } catch {
      setWarning('草稿未保存，请先复制保留你的改文，再核对最新版本。')
    } finally { setSaving(false) }
  }

  useEffect(() => {
    if (!draft || !unsaved || saving || warning || !editable) return
    const timer = window.setTimeout(() => void persist(draft), 350)
    return () => window.clearTimeout(timer)
  })
  useEffect(() => {
    if (!unsaved && !saving) return
    const prevent = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', prevent)
    return () => window.removeEventListener('beforeunload', prevent)
  }, [unsaved, saving])

  async function perform(work: () => Promise<void>, retry?: () => void) {
    setBusy(true)
    setWarning('')
    setConflict(undefined)
    try { await work() }
    catch (error) {
      if (error instanceof ReaderConflict && error.details.code === 'history_conflict' && retry) {
        setConflict({ chapter: error.details.chapter_id ?? run.chapter_id, retry })
      } else {
        setWarning(error instanceof ReaderConflict ? error.message : '操作未完成，原文已保留，请重试。')
      }
    } finally { setBusy(false) }
  }

  function act(kind: ReaderAction['kind'], confirmed = false, resolution?: 'from_now', retryWhole = false) {
    const target = kind === 'undo' ? undo : run
    if (!target || locked) return
    const action: ReaderAction = {
      kind, request_id: '', stamp: kind === 'undo' ? target.action!.stamp : target.stamp,
      visible_seq: target === run ? visible : target.draft?.visible_seq ?? 0,
      draft_version: (target === run ? saved : target.draft)?.draft_version ?? 0,
      resolution,
    }
    if (kind === 'redirect' && !retryWhole) {
      action.cut_codepoints = cut
      action.confirm_prefix = !!cut
      action.instruction = direction.trim() || undefined
    }
    if (uncertain && (kind === 'continue' || kind === 'save' || action.cut_codepoints)) {
      if (!confirmed) return setConfirmation(action)
      action.confirm_unverified = true
    }
    setConfirmation(undefined)
    const payload = JSON.stringify(action)
    if (retryKey.current?.payload !== payload) retryKey.current = { payload, key: crypto.randomUUID() }
    action.request_id = retryKey.current.key
    void perform(async () => {
      if ((kind === 'continue' || kind === 'redirect') && !(await getAIRuntimeSettings()).api_key_masked) {
        setSetup(true)
        return
      }
      const result = await applyAction(target.run_id, action)
      void queryClient.invalidateQueries({ queryKey: ['project', run.project_id] })
      if (result.next_run_id) open(result.next_run_id, { ...run, draft: saved, action: result })
      else if (result.next_chapter_id && result.next_chapter_id !== run.chapter_id) {
        window.location.assign('/projects/' + run.project_id + '/editor/' + result.next_chapter_id)
      } else open(target.run_id)
    }, () => act(kind, confirmed, 'from_now'))
  }

  function instruct(resolution?: 'from_now') {
    void perform(async () => {
      await nextInstruction(run.run_id, direction.trim(), run.stamp.state_version, resolution)
      setMode(undefined)
      setDirection('')
      setWarning('已记下下一章的要求。')
    }, () => instruct('from_now'))
  }

  let offset = 0
  return <>
    {draft ? <label className="grid gap-3 text-sm">手写草稿
      <Textarea aria-label="手写草稿" className="min-h-64 font-serif text-lg leading-9" value={draft.text} readOnly={!editable || busy}
        onSelect={e => {
          const field = e.currentTarget
          if (field.selectionStart !== field.selectionEnd) setSelection(Array.from(field.value.slice(0, field.selectionEnd)).length)
        }}
        onChange={e => {
          setDraft({ ...draft, text: e.target.value })
          setConfirmation(undefined)
          setConflict(undefined)
          setCut(undefined)
        }} />
    </label> : <article ref={article} className="space-y-5 break-words font-serif text-[1.18rem] leading-[1.95] tracking-wide">
      {parts.map(event => {
        const chars = Array.from(event.text ?? '')
        const n = Math.max(0, (cut ?? 0) - offset)
        offset += chars.length + 1
        return <p key={event.seq} className="whitespace-pre-wrap">
          {n > 0 && <mark className="bg-primary/20 text-foreground">{chars.slice(0, n).join('')}</mark>}{chars.slice(n).join('')}
        </p>
      })}
    </article>}
    <section className="mt-9 space-y-4 border-t py-5 text-sm">
      <div role="status" className="space-y-2 leading-6 text-muted-foreground">
        {outOfDate && !historical && <p>依据已变化，旧候选仅供对照。重新试读会使用当前资料。</p>}
        {historical && <p>已被替代，仅供对照。可复制保留私人草稿。</p>}
        {run.status === 'cancelled' && <p>已取消生成，已显示的段落仍保留。</p>}
        {run.status === 'blocked' && <p>{blockedHints[reason ?? 'interrupted']}</p>}
        {stopping ? <p>正在停止，已显示的段落会保留。</p>
          : active && <p>{parts.length ? '正在续写…' : '正在准备第一段…'}</p>}
        {draft && editable && <p>{unsaved || saving ? '手改尚未保存' : '私人草稿已保存'}</p>}
        {uncertain && <p>本段含未核实内容，请核对后再采纳。</p>}
        {editable && !short && <p>继续读会保存当前可见的正文，随后打开下一章。</p>}
      </div>
      <div className="flex flex-wrap gap-2">
        {editable && (draft?.text ?? generated) && <>
          {!short && <Button disabled={locked} onClick={() => act('continue')}>继续读</Button>}
          <Button variant={short ? 'default' : 'outline'} disabled={locked || unfinished} onClick={() => act('save')}>
            {short ? '保存全文' : '采纳正文'}
          </Button>
          {!draft && <Button variant="outline" disabled={busy} onClick={() => {
            setConfirmation(undefined)
            setDraft({ text: generated, draft_version: 0, visible_seq: visible })
          }}>手改</Button>}
        </>}
        {editable && <>
          <Button variant="outline" disabled={locked} onMouseDown={e => e.preventDefault()}
            onClick={() => { setCut(selection); setMode('redirect'); setConfirmation(undefined) }}>
            {selection ? '到这里改走向' : '改走向'}
          </Button>
          {!short && <Button variant="outline" disabled={locked}
            onClick={() => { setCut(undefined); setMode('next') }}>下一章要求</Button>}
          <Button variant="ghost" disabled={locked} onClick={() => act('reject')}>放弃候选</Button>
        </>}
        {active && <Button variant="outline" disabled={busy} onClick={() => perform(onCancel)}>取消生成</Button>}
        {!historical && !outOfDate && undo && <Button variant="outline" disabled={locked} onClick={() => act('undo')}>撤销</Button>}
        {short && editable && !active && run.status !== 'done' &&
          <Button variant="outline" disabled={locked} onClick={() => act('redirect', false, undefined, true)}>重试</Button>}
        {!historical && !active && (outOfDate || (short ? run.action?.kind === 'reject' : run.status !== 'done' || run.action)) &&
          <Button variant="outline" disabled={locked} onClick={() => perform(async () => {
            if (!(await getAIRuntimeSettings()).api_key_masked) return setSetup(true)
            open(await startRun(run.project_id, run.chapter_id, crypto.randomUUID(), undefined, run.mode))
          })}>{outOfDate ? '重新试读' : '重试'}</Button>}
        {!historical && <Button variant="link" onClick={() => setSetup(true)}>配置模型</Button>}
        {evidenceIds.map((id, i) => <Button key={id} variant="link" onClick={() => setSource(id)}>
          {evidenceIds.length === 1 ? '查看依据' : '查看依据 ' + (i + 1)}
        </Button>)}
      </div>
      {editable && mode && <div className="space-y-3">
        <label className="grid gap-2">{mode === 'next' ? '下一章要求' : '新的走向'}
          <Textarea aria-label={mode === 'next' ? '下一章要求' : '新的走向'} maxLength={1000} value={direction} onChange={e => {
            setDirection(e.target.value); setConfirmation(undefined); setConflict(undefined)
          }} />
        </label>
        <Button disabled={locked || !direction.trim()} onClick={() => mode === 'next' ? instruct() : act('redirect')}>
          {mode === 'next' ? '记下要求' : cut ? '保留前文并重写' : '重写本段'}
        </Button>
        <Button variant="ghost" onClick={() => { setMode(undefined); setCut(undefined); setConfirmation(undefined) }}>取消</Button>
      </div>}
      {editable && confirmation && <Button disabled={locked} onClick={() => act(confirmation.kind, true)}>确认采纳未核实内容</Button>}
      {editable && conflict && <div>与已有情节冲突。
        <Button variant="link" disabled={locked} onClick={conflict.retry}>从现在改变</Button>
        <Link to={'/projects/' + run.project_id + '/editor/' + conflict.chapter}>回改旧章</Link>
      </div>}
      {warning && <p role="alert">{warning}</p>}
      {editable && !active && !locked && (draft?.text ?? generated).trim() &&
        <ReviewNotes key={draft?.draft_version ?? 'original'} id={run.run_id}
          visible={visible} version={draft?.draft_version ?? 0} />}
      {warning && unsaved && draft && <Button disabled={saving} onClick={() => { setWarning(''); void persist(draft) }}>重试保存</Button>}
    </section>
    <ModelSetup open={setup} close={() => setSetup(false)} />
    {source && <SourceEvidence id={source} projectId={run.project_id} close={() => setSource(undefined)} />}
  </>
}
