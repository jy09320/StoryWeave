import { useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { applyImport, previewImport } from '@/services/canon'
import type { EvidenceReference, ImportPreview, ImportScope } from '@/types/canon'
import { ReferenceList } from './source-evidence'

interface Props {
  projectId: string
  revisionId: string
  stateVersion: number
  references: EvidenceReference[]
  inspect: (id: string) => void
  review: (id: string) => void
  changed: () => Promise<void>
}

export function CanonImport({ projectId, revisionId, stateVersion, references, inspect, review, changed }: Props) {
  const [scope, setScope] = useState<ImportScope>('project')
  const [text, setText] = useState('')
  const [file, setFile] = useState<File>()
  const [version, setVersion] = useState('1')
  const [preview, setPreview] = useState<ImportPreview>()
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const applied = useRef(new Set<string>())

  function reset() {
    setPreview(undefined)
    setNotice('')
  }

  async function inspectImport() {
    reset()
    setBusy(true)
    try {
      const data = await previewImport(projectId, revisionId, scope, version.trim(), file ?? text)
      if (data.scope !== scope || data.revision_id !== revisionId) throw new Error()
      if (applied.current.has(data.import_id) ||
        (scope === 'project' && data.state_version !== stateVersion)) {
        setNotice('这份资料已导入过或本篇已更新，请核对当前版本。')
        return
      }
      setPreview(data)
    } catch {
      setNotice('暂时无法预览。请核对资料版本、文件格式和大小，来源撤销后不可复用。')
    } finally { setBusy(false) }
  }

  async function apply(id: string) {
    setBusy(true)
    try {
      await applyImport(id)
      applied.current.add(id)
      setPreview(undefined)
      setNotice('已应用到本篇，其他作品不受影响。')
      await changed()
    } catch {
      setPreview(undefined)
      setNotice('资料或作品已变化，请重新预览。')
    } finally { setBusy(false) }
  }

  return <div className="space-y-4">
    <fieldset disabled={busy} className="min-w-0 space-y-3">
      <div className="flex flex-wrap gap-2">
        <Button variant={scope === 'project' ? 'default' : 'outline'} aria-pressed={scope === 'project'}
          onClick={() => { reset(); setScope('project') }}>仅本篇</Button>
        <Button variant={scope === 'library' ? 'default' : 'outline'} aria-pressed={scope === 'library'}
          onClick={() => { reset(); setScope('library') }}>更正原作资料</Button>
      </div>
      <p className="text-muted-foreground">{scope === 'project'
        ? '本篇资料只在这篇故事中生效，不会改动原作库或共享角色卡。'
        : '请仅提交可核实的原作材料。预览会创建候选修订，确认后才可复用。'}</p>
      <label className="grid gap-2">资料内容
        <Textarea aria-label="资料内容" value={text} disabled={!!file} rows={4} placeholder="例如，第3节 守塔人失踪。"
          onChange={e => { reset(); setText(e.target.value) }} />
      </label>
      <div className="grid gap-3 sm:grid-cols-[1fr_8rem]">
        <label className="grid min-w-0 gap-2">或上传 TXT、Markdown（最多 500 KB）
          <Input type="file" accept=".txt,.md" onChange={e => { reset(); setFile(e.target.files?.[0]) }} />
        </label>
        <label className="grid gap-2">来源版本<Input value={version} maxLength={200} onChange={e => { reset(); setVersion(e.target.value) }} /></label>
      </div>
      <Button disabled={!version.trim() || (!file && !text.trim())} onClick={inspectImport}>{busy ? '处理中…' : '预览资料'}</Button>
    </fieldset>
    {notice && <p role="status">{notice}</p>}
    {scope === 'project' && !!references?.length && <section className="border-t pt-3">
      <h3 className="font-semibold">已采用的本篇资料</h3>
      <ReferenceList items={references} inspect={inspect} />
    </section>}
    {preview && <section className="space-y-3 border-t pt-4">
      <h3 className="font-semibold">{scope === 'library' ? '原作修订预览' : '本篇资料预览'}</h3>
      {preview.evidence.map(item => <p key={item.id}>{item.name} · {item.value} · 从第 {item.valid_from} 节起</p>)}
      <ReferenceList items={preview.evidence} inspect={inspect} />
      {preview.unverified.map((line, i) => <p className="text-muted-foreground" key={i}>未识别，暂不采用 · {line}</p>)}
      {preview.conflicts.map(line => <p role="alert" key={line} className="text-destructive">{line}</p>)}
      {scope === 'project' ?
        <Button disabled={busy || !!preview.conflicts.length || !preview.proposed_rules.length || preview.state_version !== stateVersion}
          onClick={() => apply(preview.import_id)}>应用到本篇</Button>
        : preview.candidate_revision_id && <Button onClick={() => review(preview.candidate_revision_id!)}>核对修订</Button>}
    </section>}
  </div>
}
