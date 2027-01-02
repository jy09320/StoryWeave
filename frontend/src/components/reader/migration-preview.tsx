import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useAuth } from '@/contexts/auth-context'
import { libraryChoices } from '@/services/reading'
import type { ProjectDetail } from '@/types/api'

const modes = ['选择原作版本', '仅本篇', '暂不迁移'] as const

export function MigrationPreview({ project }: { project: ProjectDetail }) {
  const [open, setOpen] = useState(false)
  return <Dialog open={open} onOpenChange={setOpen}>
    <Button variant="outline" onClick={() => setOpen(true)}>迁移预览</Button>
    <DialogContent className="max-h-[90dvh] w-[calc(100%-2rem)] overflow-y-auto">
      <DialogTitle>旧作品迁移预览</DialogTitle>
      <DialogDescription>当前仅供核对，不会修改绑定、角色卡或章节。正式迁移尚未开放。</DialogDescription>
      {open && <Preview project={project} />}
      <Button variant="outline" onClick={() => setOpen(false)}>取消预览</Button>
    </DialogContent>
  </Dialog>
}

function Preview({ project }: { project: ProjectDetail }) {
  const { user } = useAuth()
  const [mode, setMode] = useState<typeof modes[number]>('暂不迁移')
  const [title, setTitle] = useState(project.source_work ?? '')
  const [revision, setRevision] = useState('')
  const choices = useQuery({
    queryKey: ['migration-preview', user?.id, project.id, title.trim()],
    enabled: mode === '选择原作版本' && !!title.trim(), gcTime: 0, retry: false,
    queryFn: ({ signal }) => libraryChoices(title.trim(), signal),
  })
  const options = choices.data?.filter(item => item.status === 'confirmed') ?? []
  return <div className="space-y-4 break-words text-sm leading-6">
    <div className="flex flex-wrap gap-2">
      {modes.map(value => <Button key={value} onClick={() => setMode(value)}
        aria-pressed={value === mode} variant={value === mode ? 'default' : 'outline'}>{value}</Button>)}
    </div>
    {mode === '选择原作版本' ? <>
      <label className="grid gap-1">原作名称<Input value={title} maxLength={200}
        onChange={event => { setTitle(event.target.value); setRevision('') }} /></label>
      <label className="grid gap-1">拟使用版本
        <select aria-label="拟使用版本" value={revision} onChange={e => setRevision(e.target.value)}
          className="h-10 rounded-lg border bg-background px-2">
          <option value="">请选择已确认的原作版本</option>
          {options.map(item => <option key={item.revision_id} value={item.revision_id}>
            {item.edition || '未标版次'} · {item.revision_id.slice(-6)}
          </option>)}
        </select>
      </label>
      {choices.isError ? <p>暂时无法读取原作版本。</p> : !choices.isFetching && !options.length && <p>尚无可选版本。</p>}
      {revision && <p>拟引用所选版本，原有设定仍需逐条核对。</p>}
    </> : <p>{mode === '仅本篇' ? '拟只使用本篇资料和已采纳正文，不引用原作库。' : '保留现有编辑和导入方式。'}</p>}
    <section className="rounded-lg bg-muted/50 p-3">
      <p>现有正文 · {project.chapters.length} 章</p>
      <p>关联角色 · {project.project_characters.map(item => item.character.name).join('、') || '暂无'}</p>
      <p>待核对的本篇设定 · {project.premise || '暂无'}</p>
      <p>未分类资料 · {[project.world_setting?.title, project.description].filter(Boolean).join('、') || '暂无'}</p>
    </section>
  </div>
}
