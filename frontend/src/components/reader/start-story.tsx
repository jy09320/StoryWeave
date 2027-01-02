import { useRef, useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, BookOpenText } from '@phosphor-icons/react'

import { AssetPreviewPanel } from './asset-preview'
import { storyState } from '@/services/canon'
import { ModelSetup } from '@/components/ai/model-setup'
import { getAIRuntimeSettings } from '@/services/ai'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { useAuth } from '@/contexts/auth-context'
import { ReaderConflict } from '@/lib/api-client'
import { queryClient } from '@/lib/query-client'
import { libraryChoices, readerEnabled, startRun, startStory } from '@/services/reading'
import type { LibraryChoice, StartStory } from '@/types/reading'

export function StoryEntry() {
  const { user } = useAuth()
  const location = useLocation()
  const reuse = location.state?.reuse
  const capability = useQuery({ queryKey: ['reader-enabled', user?.id], queryFn: () => readerEnabled(), retry: false })
  const requested = !!user && reuse?.owner === user.id && !!reuse.projectId && !!reuse.revisionId
  const library = useQuery({
    queryKey: ['reuse', user?.id, reuse?.projectId, reuse?.revisionId],
    queryFn: ({ signal }) => storyState(reuse.projectId, signal),
    enabled: requested && !!capability.data, retry: false, gcTime: 0,
  })
  if (!capability.data || !user) return null
  if (!requested) return <StartStoryForm key={user.id} />
  if (library.isPending) return <p>正在核对原作版本…</p>
  const state = library.data
  const version = state?.versions.find(item => item.revision_id === reuse.revisionId && item.status === 'confirmed')
  if (!state?.library_id || !version) return <p>所选版本已不可用，请重新选择原作。</p>
  return <StartStoryForm key={user.id + version.revision_id} preset={{
    title: state.title, edition: state.edition, library_id: state.library_id, ...version,
  }} />
}

function StartStoryForm({ preset }: { preset?: LibraryChoice }) {
  const navigate = useNavigate()
  const [setup, setSetup] = useState(false)
  const [fromCard, setFromCard] = useState(false)
  const [choices, setChoices] = useState<LibraryChoice[]>([])
  const [revision, setRevision] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const request = useRef<StartStory | null>(null)

  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const values = new FormData(event.currentTarget)
    const title = String(values.get('title')).trim()
    const wish = String(values.get('wish')).trim()
    const point = values.get('point') ? Number(values.get('point')) : undefined
    if (!title || !wish) return setError('请填写原作名称和愿望。')
    setBusy(true)
    setError('')
    try {
      if (!request.current) {
        const versions = preset ? [preset] : choices.length ? choices : await libraryChoices(title)
        if (versions.length > 1 && !revision) {
          setChoices(versions)
          return
        }
        const choice = versions.find(item => item.revision_id === revision) ?? versions[0]
        request.current = {
          title, wish, divergence_at: point, canon_cutoff: point, edition: choice?.edition,
          revision_id: choice?.revision_id, request_id: crypto.randomUUID(),
        }
      }
      if (!(await getAIRuntimeSettings()).api_key_masked) {
        setSetup(true)
        return
      }
      const { project_id, chapter_id } = await startStory(request.current)
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
      await startRun(project_id, chapter_id, request.current.request_id)
      navigate('/projects/' + project_id + '/read')
    } catch (err) {
      if (err instanceof ReaderConflict && err.details.candidates) {
        setChoices(err.details.candidates)
        setRevision('')
        request.current = null
      } else {
        setError('暂时无法开读。可重试，已创建的作品仍保留在工作台。')
      }
    } finally {
      setBusy(false)
    }
  }

  if (fromCard) return <section className="space-y-4 rounded-xl border p-5 text-sm leading-6">
    <Button variant="outline" onClick={() => setFromCard(false)}>返回选择原作</Button>
    <h2 className="font-serif text-xl">从角色卡或世界书开篇</h2>
    <AssetPreviewPanel onSaved={async id => {
      void queryClient.invalidateQueries({ queryKey: ['projects'] })
      navigate('/projects/' + id + '/read')
    }} />
  </section>

  return (
    <>
    <form onSubmit={start} onChange={() => { request.current = null }} className="border-y border-primary/20 bg-surface-accent/60 px-5 py-6 sm:px-7">
      <h2 className="flex items-center gap-2 font-serif text-xl font-semibold text-primary"><BookOpenText />从这里改写命运</h2>
      {preset ? <p className="my-3 text-sm text-primary">
        新故事 · {preset.edition || '未标版次'} · {preset.revision_id.slice(-6)}，仅使用原作资料。
        <Button type="button" variant="link" onClick={() => navigate('/workspace', { replace: true })}>重新选原作</Button>
      </p> : <p className="my-3 text-sm leading-6 text-muted-foreground">比如，想看《海灯纪》的守塔人在第 3 节幸存，妹妹先查清谁熄了灯，两人再重逢。</p>}
      <fieldset className="flex flex-wrap items-end gap-4 text-sm" disabled={busy}>
        {!preset && <Button type="button" variant="outline" className="h-11" onClick={() => setFromCard(true)}>用角色卡开篇</Button>}
        <label className="grid min-w-40 grow gap-2">原作名称
          <Input name="title" defaultValue={preset?.title} readOnly={!!preset} maxLength={200} required className="h-11 bg-background"
            onChange={() => { setChoices([]); setRevision('') }} />
        </label>
        <label className="grid w-36 gap-2">从第几节改写
          <Input name="point" type="number" min={0} max={2147483647} placeholder="可选" className="h-11 bg-background" />
        </label>
        {choices.length > 1 && <label className="grid gap-2">原作版本
          <select aria-label="原作版本" value={revision} required onChange={event => setRevision(event.target.value)}
            className="h-11 rounded-lg border border-border bg-background px-3">
            <option value="">请选择同名版本</option>
            {choices.map(item => <option key={item.revision_id} value={item.revision_id}>
              {item.edition || '未标版次'} · {item.revision_id.slice(-6)}
            </option>)}
          </select>
        </label>}
        <label className="grid min-w-48 flex-[3] gap-2">你的愿望
          <Textarea name="wish" rows={1} required maxLength={4000} className="min-h-11 bg-background py-3" />
        </label>
        <Button type="button" variant="outline" className="h-11" onClick={() => setSetup(true)}>配置模型</Button>
        <Button type="submit" className="h-11">{busy ? '正在开读…' : '开始试读'}<ArrowRight /></Button>
      </fieldset>
      {error && <p className="mt-2 text-sm text-destructive" role="alert">{error}</p>}
    </form>
    <ModelSetup open={setup} close={() => setSetup(false)} />
    </>
  )
}
