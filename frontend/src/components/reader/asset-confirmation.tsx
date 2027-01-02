import { useRef, useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useAuth } from '@/contexts/auth-context'
import { applyAsset, listAssets, removeAsset } from '@/services/canon'
import type { AssetItem, AssetPreview, AssetVisibility } from '@/types/canon'

type Saved = (projectId: string) => Promise<void>
const audiences = { manual: '仅供我查阅', everyone: '所有人物都知道', named: '仅指定人物知道' }

function Scope({ item, pinned }: { item: AssetItem; pinned: boolean }) {
  const [scope, setScope] = useState('manual')
  const opening = item.kind === 'opening'
  return <fieldset className="space-y-2 rounded-lg bg-muted/40 p-3">
    <legend className="font-medium">{item.destination} · {item.path}</legend>
    <label className="grid gap-1">适用范围
      <select aria-label="适用范围" name={item.path} className="h-10 rounded-lg border bg-background px-2"
        value={scope} onChange={event => setScope(event.target.value)}>
        <option value="manual">{audiences.manual}</option>
        <option value="everyone">{opening ? '允许用作公开视角开篇' : audiences.everyone}</option>
        {!opening && <option value="named">{audiences.named}</option>}
      </select>
    </label>
    {scope === 'named' && <label className="block">知情人（用逗号分隔）
      <Input name={item.path + '-names'} required placeholder="仅匹配指定人物视角" />
    </label>}
    {scope !== 'manual' && !opening && <>
      <div className="flex flex-wrap gap-3">
        <label>从本篇第几章起
          <Input className="w-32" name={item.path + '-chapter'} type="number" min={1} max={2147483647} defaultValue={1} required />
        </label>
        {pinned && <label>原作至少读到第几节
          <Input className="w-36" name={item.path + '-canon'} type="number" min={0} max={2147483647} defaultValue={0} required />
        </label>}
      </div>
      {!item.conflicts.length && <label className="flex gap-2">
        <input type="checkbox" name={item.path + '-lock'} />锁定为本篇要求
      </label>}
    </>}
  </fieldset>
}

export function AssetConfirmation({ file, preview, selected, consent, onSaved }: {
  file: File; preview: AssetPreview; selected: string[]; consent: boolean; onSaved: Saved
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const request = useRef<{ id: string; payload: string } | null>(null)
  const items = preview.items.filter(item => selected.includes(item.path))
  const conflict = items.some(item => item.conflicts.length)
  async function confirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    const visibility: Record<string, AssetVisibility> = {}
    for (const { path } of items) {
      const names = String(form.get(path + '-names') ?? '').split(/[,，、]/).map(name => name.trim()).filter(Boolean)
      visibility[path] = {
        audience: form.get(path) as AssetVisibility['audience'], knowers: names,
        from_chapter: Number(form.get(path + '-chapter') ?? 1), canon_from: Number(form.get(path + '-canon') ?? 0),
        locked: form.has(path + '-lock'),
      }
    }
    const data = {
      digest: preview.digest, paths: selected, accept_truncation: consent,
      expected_version: preview.state_version, visibility, acknowledge_conflicts: form.has('acknowledge'),
      story: preview.project_id ? undefined : { title: String(form.get('title')).trim(), wish: String(form.get('wish')).trim() },
    }
    const payload = JSON.stringify(data)
    if (request.current?.payload !== payload) request.current = { id: crypto.randomUUID(), payload }
    setBusy(true)
    setError('')
    try {
      const saved = await applyAsset(preview.project_id ?? undefined, file, { ...data, request_id: request.current.id })
      await onSaved(saved.project_id)
    } catch (err) {
      setError(err instanceof Error ? err.message : '未能确认保存，请重新核对。')
    } finally { setBusy(false) }
  }
  return <form onSubmit={confirm} className="space-y-3 border-t pt-4">
    <fieldset className="space-y-3" disabled={busy}>
      {!preview.project_id && <>
        <label className="block">故事标题<Input name="title" defaultValue={preview.name} maxLength={200} required /></label>
        <label className="block">这一篇想看什么<Input name="wish" maxLength={4000} required /></label>
      </>}
      <p>逐条确认哪些内容可以交给模型。默认仅供查阅。未锁定的资料只作参考，已有锁定设定优先。</p>
      {items.map(item => <Scope key={item.path} item={item} pinned={!!preview.revision_id} />)}
      {(conflict || !preview.project_id) && <label className="flex gap-2">
        <input type="checkbox" name="acknowledge" required={conflict} />
        {conflict ? '已核对重复或冲突，保留已有设定' : '如有同名人物，优先保留愿望中的设定'}
      </label>}
      <Button type="submit">{busy ? '正在保存…' : preview.project_id ? '确认保存到本篇' : '保存并创建故事'}</Button>
    </fieldset>
    {error && <p role="alert" className="text-destructive">{error}</p>}
  </form>
}

export function SavedAssets({ projectId, version, onSaved }: { projectId: string; version: number; onSaved: Saved }) {
  const { user } = useAuth()
  const [remove, setRemove] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const assets = useQuery({
    queryKey: ['canon', user?.id, projectId, 'assets', version], gcTime: 0, retry: false,
    queryFn: ({ signal }) => listAssets(projectId, signal),
  })
  if (assets.isError) return <Button variant="outline" onClick={() => assets.refetch()}>重新读取本篇资料</Button>
  if (!assets.data?.length) return null
  return <section className="space-y-2">
    <h4 className="font-serif text-lg">已保存的本篇资料</h4>
    {assets.data.map(asset => <details key={asset.id} className="space-y-2 rounded-lg border p-3">
      <summary className="cursor-pointer">{asset.name} · {asset.entries.length} 项{!asset.current && ' · 原作版本不符，已停用'}</summary>
      {asset.entries.map(({ id, item, visibility: scope }) => <div key={id} className="border-t pt-2">
        <p>{item.destination} · {item.path}</p>
        <p className="text-muted-foreground">{audiences[scope.audience]} {scope.knowers.join('、')}
          {scope.audience !== 'manual' && ' · 第 ' + scope.from_chapter + ' 章起'}
          {scope.canon_from > 0 && ' · 原作第 ' + scope.canon_from + ' 节起'}{scope.locked && ' · 已锁定'}</p>
        <p className="max-h-32 overflow-auto whitespace-pre-wrap">{item.text}</p>
      </div>)}
      {remove === asset.id ? <>
        <p>移除整份资料后，旧试读将失效。已采纳的正文保留。</p>
        <Button disabled={busy} onClick={async () => {
          setBusy(true)
          try { await removeAsset(projectId, asset.id, version); await onSaved(projectId) }
          catch { setError('无法移除，请重新核对资料版本。') }
          finally { setBusy(false) }
        }}>确认移除</Button>
        <Button variant="ghost" disabled={busy} onClick={() => setRemove('')}>取消</Button>
      </> : <Button variant="outline" disabled={busy} onClick={() => setRemove(asset.id)}>移除资料</Button>}
    </details>)}
    {error && <p role="alert">{error}</p>}
  </section>
}
