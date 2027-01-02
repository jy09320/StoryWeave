import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { Books, ArrowsClockwise } from '@phosphor-icons/react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { useAuth } from '@/contexts/auth-context'
import { useSourceJob } from '@/hooks/use-source-job'
import { queryClient } from '@/lib/query-client'
import { checkUpdates, confirmRevision, revisionDiff, storyState, switchRevision } from '@/services/canon'
import { readerEnabled } from '@/services/reading'
import type { Chapter } from '@/types/api'
import type { StoryState, VersionOption } from '@/types/canon'
import { AssetPreviewPanel } from './asset-preview'
import { CanonImport } from './canon-import'
import { ReferenceList, SourceEvidence } from './source-evidence'

const statusLabels = { empty: '空库', confirmed: '已确认', candidate: '待核对', expired: '已失效' }
const versionName = (v: VersionOption) => statusLabels[v.status] + ' · ' + v.revision_id.slice(-6)

interface CanonPanelProps {
  projectId: string
  revisionId?: string
  chapters: Chapter[]
  workspace?: boolean
  updates?: number
  onSwitch?: (state: StoryState) => void
}

export function CanonPanel(props: CanonPanelProps) {
  const [open, setOpen] = useState(false)
  const { user } = useAuth()
  return <Dialog open={open} onOpenChange={setOpen}>
    <Button variant={props.workspace ? 'outline' : 'ghost'} className="shrink-0 px-2" onClick={() => setOpen(true)}>
      <Books />{props.workspace ? '导入资料' : '资料与版本'}
      {!!props.updates && <span aria-hidden className="size-2 rounded-full bg-primary" />}
    </Button>
    <DialogContent className="max-h-[90dvh] w-[calc(100%-1.5rem)] max-w-2xl overflow-y-auto overscroll-contain break-words p-5 sm:p-7">
      <DialogTitle className="font-serif text-xl">资料与版本</DialogTitle>
      <DialogDescription>核对原作来源，或给这篇故事补充私设。已有正文会保留。</DialogDescription>
      {user && open && <Library key={user.id + props.projectId} {...props} owner={user.id} />}
    </DialogContent>
  </Dialog>
}

function Library({ projectId, owner, chapters, workspace, revisionId, onSwitch }: CanonPanelProps & { owner: string }) {
  const navigate = useNavigate()
  const [tab, setTab] = useState<'sources' | 'imports' | 'assets'>(workspace ? 'imports' : 'sources')
  const [selection, setSelection] = useState('')
  const [evidence, setEvidence] = useState('')
  const [jobId, setJobId] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState<{ id: string; version: number; epoch: number }>()
  const key = ['canon', owner, projectId]
  const state = useQuery({
    queryKey: [...key, 'state'], queryFn: ({ signal }) => storyState(projectId, signal),
    retry: false, gcTime: 0, staleTime: 0, refetchOnWindowFocus: 'always',
  })
  const enabled = useQuery({ queryKey: ['reader-enabled', owner], queryFn: () => readerEnabled(), retry: false })
  const data = state.data
  const lookup = jobId || data?.lookup_job_id
  const job = useSourceJob(owner, projectId, lookup)
  const result = job.data?.result?.code

  const selected = selection || data?.revision_id || ''
  const diff = useQuery({
    queryKey: [...key, 'diff', selected, data?.state_version, data?.source_epoch],
    enabled: tab === 'sources' && !!selected && selected !== data?.revision_id,
    queryFn: ({ signal }) => revisionDiff(projectId, selected!, signal), retry: false, gcTime: 0,
    refetchOnWindowFocus: 'always',
  })
  if (state.isError || !data) return state.isPending ? <p>正在核对版本…</p> :
    <Button variant="outline" onClick={() => state.refetch()}>无法读取资料，重试</Button>

  const versions: VersionOption[] = [...data.versions,
    ...data.candidate_revision_ids.map(revision_id => ({ revision_id, status: 'candidate' as const }))]
  const active = versions.find(item => item.revision_id === data.revision_id)
  const target = versions.find(item => item.revision_id === selected)
  const change = diff.isError || diff.isFetching ? undefined : diff.data
  const chapterTitles = change?.affected_chapter_ids.map(id => chapters.find(ch => ch.id === id)?.title ?? '未命名章节')
  const ready = target?.status === 'confirmed' && (target === active || change?.status === 'confirmed')
  const stale = pending && (pending.version !== data.state_version || pending.id !== selected || pending.epoch !== data.source_epoch)
  const jobMessage = job.isError || job.data?.status === 'failed' ? '本次检索失败，仍使用当前资料。'
    : result === 'disconnected' ? '来源服务未接通，可直接试读或手动导入。'
    : result === 'budget_exhausted' ? '检索预算已用尽，仍使用当前资料。'
    : result === 'no_updates' ? '暂未发现更新。'
    : lookup && (!job.data || ['running', 'queued'].includes(job.data.status)) ? '正在查找授权来源…' : ''

  async function perform(work: () => Promise<void>) {
    setBusy(true)
    setNotice('')
    try { await work() }
    catch {
      setPending(undefined)
      setNotice('未完成操作，请重新核对资料和作品版本。')
      await queryClient.invalidateQueries({ queryKey: key })
    } finally { setBusy(false) }
  }

  async function changed() {
    const updated = await state.refetch()
    if (updated.data && !updated.isError) onSwitch?.(updated.data)
    await queryClient.invalidateQueries({ queryKey: ['project', projectId] })
  }

  function choose(id: string) {
    setNotice('')
    setPending(undefined)
    setSelection(id)
    setTab('sources')
  }

  const assets = <AssetPreviewPanel projectId={projectId} version={data.state_version}
    key={[data.revision_id, data.state_version, data.source_epoch].join('-')}
    onSaved={async () => { await changed(); setNotice('本篇资料已更新。') }} />
  const { library_id, revision_id } = data
  if (data.project_only || !library_id || !revision_id) return <div className="min-w-0 space-y-4 text-sm leading-6">
    <h3 className="font-serif text-lg">{data.title} · 仅本篇</h3>
    <p>这篇故事没有绑定原作。资料只在本篇使用。</p>
    {assets}
    {notice && <p role="status">{notice}</p>}
    {workspace && <Link className="text-primary underline" to={'/projects/' + projectId + '/read'}>返回阅读页</Link>}
  </div>
  return <div className="min-w-0 space-y-4 text-sm leading-6">
    <header className="rounded-xl bg-muted/50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-serif text-lg font-semibold">{data.title} · {data.edition || '未标版次'}</h3>
        <Button size="sm" variant="outline" disabled={busy || job.isFetching || ['running', 'queued'].includes(job.data?.status ?? '')}
          onClick={() => perform(async () => {
            setJobId(await checkUpdates(library_id, revision_id))
          })}><ArrowsClockwise />检查更新</Button>
      </div>
      <p>本篇使用 {active && versionName(active)}</p>
      {revisionId && revisionId !== data.revision_id && <p>当前候选依据旧版生成，仅供对照。</p>}
      {jobMessage && <p role="status" className="text-muted-foreground">{jobMessage}</p>}
      {!!data.candidate_revision_ids.length && <p className="text-primary">有 {data.candidate_revision_ids.length} 份修订待核对</p>}
    </header>
    <div className="flex flex-wrap gap-2">
      <Button variant={tab === 'sources' ? 'default' : 'outline'} onClick={() => choose(revision_id)}>原作资料</Button>
      <Button variant={tab === 'imports' ? 'default' : 'outline'} onClick={() => {
        setPending(undefined); setNotice(''); setTab('imports')
      }}>导入资料</Button>
      <Button variant={tab === 'assets' ? 'default' : 'outline'} onClick={() => {
        setPending(undefined); setNotice(''); setTab('assets')
      }}>角色卡与世界书</Button>
    </div>
    {tab === 'assets' ? assets
      : tab === 'imports' ? <CanonImport key={revision_id} projectId={projectId} revisionId={revision_id}
      stateVersion={data.state_version} references={data.project_references} inspect={setEvidence} changed={changed}
      review={id => { choose(id); void state.refetch() }} /> : <>
      <label className="grid gap-2 font-medium">核对版本
        <select aria-label="核对版本" value={selected} disabled={busy}
          className="h-11 w-full rounded-lg border bg-background px-3" onChange={e => choose(e.target.value)}>
          {versions.map(item => <option key={item.revision_id} value={item.revision_id}>
            {versionName(item)}{item === active ? ' · 本篇使用中' : ''}
          </option>)}
        </select>
      </label>
      {selected === data.revision_id ? data.references.length
        ? <ReferenceList items={data.references} inspect={setEvidence} />
        : <p className="text-muted-foreground">暂无可用原作依据，试读内容将标记为未核实。</p>
        : diff.isError || !target ? <p role="alert">此版本已失效或不可访问，请重新选择。</p>
        : !change ? <p>正在核对差异…</p> : <>
          <section className="space-y-2 rounded-xl border p-4">
            <h3 className="font-semibold">与本篇当前版本相比</h3>
            <p>新增 {change.added.length} 条 · 移除 {change.removed.length} 条</p>
            {!!change.affected_characters.length && <p>相关人物 · {change.affected_characters.join('、')}</p>}
            {!!chapterTitles?.length && <p>可能影响 · {chapterTitles.join('、')}</p>}
            {change.conflicts.map(line => <p key={line} role="alert" className="text-destructive">{line}</p>)}
            {[...change.added, ...change.removed].map(item => <div key={item.id} className="border-t pt-3">
              <p>{change.added.includes(item) ? '新增' : '移除'} · {item.name} · {item.value}</p>
              <ReferenceList items={[item]} inspect={setEvidence} />
            </div>)}
          </section>
          {change.status === 'candidate' && <Button disabled={busy || !!change.conflicts.length || !change.added.length}
            onClick={() => perform(async () => {
              await confirmRevision(change.revision_id)
              await queryClient.invalidateQueries({ queryKey: key })
              setNotice('版本已确认。本篇仍使用原来的资料。')
            })}>确认原作版本</Button>}
          {['confirmed', 'empty'].includes(change.status) && !change.conflicts.length &&
            (pending && !stale ? <div className="space-y-2 rounded-lg bg-muted p-3">
              <p>确定改用所选版本吗？正文保持不变，旧候选仅供对照。</p>
              <Button disabled={busy} onClick={() => perform(async () => {
                await switchRevision(projectId, pending.id, pending.version)
                setPending(undefined)
                setSelection('')
                setJobId('')
                await changed()
                setNotice('已切换，已有正文保持不变。')
              })}>确认切换</Button>
              <Button variant="ghost" disabled={busy} onClick={() => setPending(undefined)}>取消</Button>
            </div> : <Button disabled={busy || state.isFetching} onClick={() => {
              setNotice('')
              setPending({ id: change.revision_id, version: data.state_version, epoch: data.source_epoch })
            }}>从下次续写起使用</Button>)}
        </>}
      {ready && enabled.data && <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
        <p className="text-muted-foreground">只沿用所选原作版本，不带入本篇私设、愿望和章节。</p>
        <Button variant="outline" disabled={busy} onClick={() => navigate('/workspace', {
          state: { reuse: { owner, projectId, revisionId: selected } },
        })}>新故事</Button>
      </div>}
    </>}
    {notice && <p role="status">{notice}</p>}
    {workspace && <Link className="block text-primary underline" to={'/projects/' + projectId + '/read'}>返回阅读页</Link>}
    {evidence && <SourceEvidence id={evidence} projectId={projectId} close={() => setEvidence('')} />}
  </div>
}
