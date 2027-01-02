import { useEffect, useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { previewAsset } from '@/services/canon'
import type { AssetItem, AssetPreview } from '@/types/canon'
import { AssetConfirmation, SavedAssets } from './asset-confirmation'

const formats = { chara_card_v2: '角色卡 V2', chara_card_v3: '角色卡 V3', world_info: '世界书' }
const conditions = { and_any: '至少命中一个', and_all: '全部命中', not_any: '均不命中', not_all: '不能全部命中', none: '无' }

function Entry({ item, selected, toggle }: { item: AssetItem; selected: boolean; toggle: () => void }) {
  return <article className="min-w-0 space-y-1 rounded-xl border p-3">
    <label className="flex items-start gap-2 font-medium">
      <input type="checkbox" className="mt-1 size-4 shrink-0 accent-primary" disabled={!item.enabled}
        checked={selected} onChange={toggle} />
      <span>{item.destination} · {item.path}</span>
    </label>
    {item.kind === 'world' && <div className="text-muted-foreground">
      {item.constant ? '常驻条件' : item.keys.length > 0 && '关键词 · ' + item.keys.join('、')}
      {!!item.secondary_keys.length && <p>次关键词（{conditions[item.condition]}）· {item.secondary_keys.join('、')}</p>}
    </div>}
    {item.text && <p className="max-h-36 overflow-y-auto whitespace-pre-wrap rounded-md bg-muted/50 p-2">{item.text}</p>}
    <p className="text-xs text-muted-foreground">原文 {item.original_length} 字 · 保留 {item.kept_length} 字
      {item.needs_consent && ' · 超出上限，需确认裁剪'}</p>
    {item.reason && <p>不可选 · {item.reason}</p>}
    {item.conflicts.map(message => <p key={message} className="text-destructive">{message}</p>)}
  </article>
}

export function AssetPreviewPanel({ projectId, version, onSaved }: {
  projectId?: string; version?: number; onSaved: (projectId: string) => Promise<void>
}) {
  const input = useRef<HTMLInputElement>(null)
  const pending = useRef<AbortController | null>(null)
  const [file, setFile] = useState<File>()
  const [preview, setPreview] = useState<AssetPreview>()
  const [selected, setSelected] = useState<string[]>([])
  const [consent, setConsent] = useState(false)
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => () => pending.current?.abort(), [])

  const needsConsent = preview?.items.some(item => item.needs_consent && selected.includes(item.path))

  function reset(next?: File) {
    pending.current?.abort()
    if (!next && input.current) input.current.value = ''
    setFile(next)
    setPreview(undefined)
    setSelected([])
    setConsent(false)
    setChecked(false)
    setBusy(false)
    setError(next && next.size > 8 * 1024 * 1024 ? '文件不能超过 8 MiB' : '')
  }

  function toggle(item: AssetItem) {
    setChecked(false)
    if (item.needs_consent) setConsent(false)
    if (selected.includes(item.path)) {
      setSelected(selected.filter(path => path !== item.path))
    } else {
      const others = item.kind === 'opening'
        ? selected.filter(path => !preview?.items.some(row => row.path === path && row.kind === 'opening'))
        : selected
      setSelected([...others, item.path])
    }
  }

  async function submit() {
    if (!file || busy) return
    const request = new AbortController()
    pending.current = request
    setBusy(true)
    setError('')
    try {
      const result = await previewAsset(projectId, file, request.signal, preview ? {
        digest: preview.digest, paths: selected, accept_truncation: !!needsConsent && consent,
      } : undefined)
      if (request.signal.aborted) return
      setPreview(result)
      setChecked(!!preview)
    } catch (err) {
      if (request.signal.aborted) return
      reset(file)
      setError(err instanceof Error ? err.message : '无法读取文件，请检查格式后重试。')
    } finally {
      if (!request.signal.aborted) setBusy(false)
    }
  }

  return <section className="min-w-0 space-y-3 [overflow-wrap:anywhere]">
    {projectId && version !== undefined && <SavedAssets projectId={projectId} version={version} onSaved={onSaved} />}
    <p>文件会发送到当前服务器核对。确认保存前不写入作品。所选资料仅用于本篇，不加入原作库。</p>
    <label className="grid min-w-0 gap-1 text-muted-foreground">
      角色卡 V2 / V3（JSON 或 PNG）或世界书（JSON）。文件上限 8 MiB，JSON 上限 1 MiB。
      <input ref={input} type="file" accept=".json,.png" disabled={busy}
        className="min-w-0 w-full rounded-lg border p-2 file:mr-2 file:font-medium file:text-foreground"
        onChange={event => reset(event.target.files?.[0])} />
    </label>
    {preview && <>
      <header className="space-y-1">
        <h4 className="font-serif text-lg font-medium">{preview.name} · {formats[preview.spec]} · {preview.source}</h4>
        {preview.fallback_reason && <p role="status">{preview.fallback_reason}</p>}
        <p>开篇最多选一个。世界书条目还需核对适用时间和人物知情范围。</p>
      </header>
      {!!preview.ignored.length && <details className="rounded-lg bg-muted/50 px-3 py-2">
        <summary className="cursor-pointer">已忽略或停用（{preview.ignored.length}）</summary>
        <ul className="max-h-36 overflow-auto">{preview.ignored.map((line, i) => <li key={i}>{line}</li>)}</ul>
      </details>}
      <fieldset disabled={busy} className="max-h-[38dvh] min-w-0 space-y-3 overflow-y-auto">
        {preview.items.map(item => <Entry key={item.path} item={item} selected={selected.includes(item.path)}
          toggle={() => toggle(item)} />)}
      </fieldset>
      {!preview.items.length && <p>没有可预览的资料。</p>}
      {needsConsent && <label className="flex items-center gap-2">
        <input type="checkbox" className="size-4 accent-primary" checked={consent} disabled={busy}
          onChange={event => { setConsent(event.target.checked); setChecked(false) }} />我同意裁剪所选内容
      </label>}
    </>}
    {error && <p role="alert" className="text-destructive">{error}</p>}
    {checked && <p role="status">已选 {selected.length} 项，核对通过，未保存。</p>}
    <div className="flex flex-wrap gap-2">
      <Button disabled={busy || !file || file.size > 8 * 1024 * 1024 || checked ||
        (!!preview && (!selected.length || (needsConsent && !consent)))} onClick={submit}>
        {busy ? '核对中…' : preview ? '核对所选' : '预览文件'}
      </Button>
      {file && <Button variant="outline" onClick={() => reset()}>取消预览</Button>}
    </div>
    {checked && file && preview && <AssetConfirmation file={file} preview={preview} selected={selected}
      consent={!!needsConsent && consent} onSaved={async id => { reset(); await onSaved(id) }} />}
  </section>
}
