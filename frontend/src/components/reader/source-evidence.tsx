import { useQuery } from '@tanstack/react-query'
import { useAuth } from '@/contexts/auth-context'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogTitle, DialogDescription } from '@/components/ui/dialog'
import { loadEvidence } from '@/services/canon'
import type { EvidenceReference } from '@/types/canon'

export function ReferenceList({ items, inspect }: { items: EvidenceReference[]; inspect: (id: string) => void }) {
  return <ul className="divide-y">
    {items.map(item => <li key={item.id} className="flex items-center justify-between gap-3 py-2">
      <div className="min-w-0 break-words">
        <p className="font-medium">{item.name}</p>
        <p className="text-xs leading-5 text-muted-foreground">{item.location === 'paste' ? '粘贴文本' : item.location} · 第 {item.paragraph} 段 · 来源版本 {item.source_version}</p>
      </div>
      <Button variant="link" className="shrink-0" onClick={() => inspect(item.id)}>查看原段</Button>
    </li>)}
  </ul>
}

export function SourceEvidence({ id, projectId, close }: { id: string; projectId: string; close: () => void }) {
  const { user } = useAuth()
  const query = useQuery({
    queryKey: ['evidence', user?.id, projectId, id],
    queryFn: ({ signal }) => loadEvidence(id, projectId, signal),
    retry: false, gcTime: 0, staleTime: 0, refetchOnWindowFocus: 'always',
  })
  const source = query.data
  const labels = { confirmed: '已确认', candidate: '待核实', project: '本篇资料', preview: '本篇预览', empty: '空库', expired: '已失效' }
  return <Dialog open onOpenChange={value => { if (!value) close() }}>
    <DialogContent className="max-h-[85dvh] w-[calc(100%-2rem)] overflow-y-auto break-words">
      <DialogTitle>原文依据</DialogTitle>
      <DialogDescription>按来源中的段落位置核对。</DialogDescription>
      {query.isFetching ? <p>正在核对来源…</p> :
        query.isError || !source || source.status === 'expired' ? <p role="alert">依据已失效或无法访问。</p> :
        <>
          <p className="font-medium">{source.title} · {source.edition || '未标版次'} · {labels[source.status]}</p>
          <p className="text-sm text-muted-foreground">{source.location === 'paste' ? '粘贴文本' : source.location}
            {source.paragraph && ' · 第 ' + source.paragraph + ' 段'}{source.source_version && ' · 来源版本 ' + source.source_version}</p>
          <blockquote className="whitespace-pre-wrap border-l-2 border-primary pl-4 font-serif text-lg leading-8">{source.paragraph_text || source.quote}</blockquote>
          {source.revision_id && <p className="text-xs text-muted-foreground">资料版本 {source.revision_id}</p>}
        </>}
      <Button variant="outline" onClick={close}>关闭依据</Button>
    </DialogContent>
  </Dialog>
}
