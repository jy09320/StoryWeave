import { useQuery } from '@tanstack/react-query'
import { SettingsTabBasic } from '@/components/ai/settings-tab-basic'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { listAIRuntimeConfigs } from '@/services/ai'

export function ModelSetup({ open, close }: { open: boolean; close: () => void }) {
  const configs = useQuery({
    queryKey: ['ai-runtime-configs'], queryFn: listAIRuntimeConfigs, enabled: open,
    refetchOnMount: 'always',
  })
  const hasKey = configs.data?.some(config => config.is_active && config.api_key_masked)
  return <Dialog open={open} onOpenChange={value => { if (!value) close() }}>
    <DialogContent className="max-h-[94dvh] w-[calc(100%-1rem)] max-w-5xl grid-rows-[auto_minmax(0,1fr)_auto] gap-3 p-4 sm:p-6">
      <div className="pr-7">
        <DialogTitle>{hasKey ? '配置模型' : '请填入自己的 Key'}</DialogTitle>
        <DialogDescription>保存配置后可测试连接。你的草稿留在原处，返回后由你决定何时生成。</DialogDescription>
      </div>
      <div className="min-w-0 overflow-y-auto overscroll-contain">
        {configs.isError ? <Button onClick={() => configs.refetch()}>重新加载配置</Button> :
          configs.data ? <SettingsTabBasic setup firstConfig={!configs.data.length} /> : <p>正在读取个人配置…</p>}
      </div>
      <div className="flex justify-end border-t pt-3">
        <Button type="button" onClick={close}>返回草稿</Button>
      </div>
    </DialogContent>
  </Dialog>
}
