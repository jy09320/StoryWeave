import { useMemo, useState, type FormEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Spinner, PencilSimple, Plus, HardDrives, Star, Trash, X } from '@phosphor-icons/react'
import { toast } from 'sonner'

import { ModelPickerDialog } from '@/components/ai/model-picker-dialog'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import {
  clearAIRuntimeCapabilitySnapshot,
  getCapabilityStatusMeta,
  readAIRuntimeCapabilitySnapshot,
  saveAIRuntimeCapabilitySnapshot,
} from '@/lib/ai-runtime-capabilities'
import { queryClient } from '@/lib/query-client'
import { buildRuntimeModelOptions, MODEL_PROVIDER_OPTIONS } from '@/lib/ai-runtime'
import {
  activateAIRuntimeConfig,
  checkAIRuntimeCapabilities,
  createAIRuntimeConfig,
  deleteAIRuntimeConfig,
  getAIRuntimeSettings,
  listAIRuntimeConfigs,
  listAIRuntimeModels,
  listProviders,
  updateAIRuntimeConfig,
  type AIRuntimeCapabilityCheckResponse,
  type AIRuntimeCapabilityItem,
  type AIRuntimeConfig,
  type AIModelOption,
} from '@/services/ai'

interface ConfigFormState {
  name: string
  provider: string
  modelId: string
  baseUrl: string
  apiKey: string
}

const emptyFormState: ConfigFormState = {
  name: '',
  provider: 'openai',
  modelId: 'gpt-4o',
  baseUrl: '',
  apiKey: '',
}

function capabilityBadgeClassName(status: AIRuntimeCapabilityItem['status']) {
  return getCapabilityStatusMeta(status).className
}

function CapabilityRow({ label, item }: { label: string; item: AIRuntimeCapabilityItem }) {
  return (
    <div className="rounded-xl border border-border bg-muted/35 p-4">
      <div className="flex items-center justify-between gap-3">
        <div className="text-sm font-medium text-foreground">{label}</div>
        <Badge variant="outline" className={capabilityBadgeClassName(item.status)}>
          {item.summary}
        </Badge>
      </div>
      {item.detail ? <div className="mt-2 text-xs leading-5 text-muted-foreground">{item.detail}</div> : null}
    </div>
  )
}

function ProviderLabel({ provider }: { provider: string }) {
  const option = MODEL_PROVIDER_OPTIONS.find((o) => o.value === provider)
  return <>{option?.label ?? provider}</>
}

type ModelCategory = '大语言模型' | '视觉模型' | '全模态模型' | '向量模型' | '其他'

function classifyModel(modelId: string): ModelCategory {
  const id = modelId.toLowerCase()
  if (/text-embedding|embedding/.test(id)) return '向量模型'
  if (/qwen.*vl|vl.*qwen|vision/.test(id)) return '视觉模型'
  if (/audio|speech|tts|asr|cosyvoice|sambert|paraformer/.test(id)) return '全模态模型'
  if (/qwen|gpt|deepseek|llama|mistral|gemini|claude|baichuan|yi-|internlm|chatglm|glm/.test(id)) return '大语言模型'
  return '其他'
}

const CATEGORY_ORDER: ModelCategory[] = ['大语言模型', '视觉模型', '全模态模型', '向量模型', '其他']

export function SettingsTabBasic({ setup = false, firstConfig = false }: { setup?: boolean; firstConfig?: boolean }) {
  const [picker, setPicker] = useState(false)
  const runtimeSettingsQuery = useQuery({
    queryKey: ['ai-runtime-settings'],
    queryFn: getAIRuntimeSettings,
  })

  const configsQuery = useQuery({
    queryKey: ['ai-runtime-configs'],
    queryFn: listAIRuntimeConfigs,
  })

  const presets = useQuery({ queryKey: ['model-provider-presets'], queryFn: listProviders })
  const [form, setForm] = useState<ConfigFormState>(firstConfig
    ? { ...emptyFormState, name: '我的模型', provider: 'openai_compatible', modelId: '' }
    : emptyFormState)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [showForm, setShowForm] = useState(firstConfig)
  const [availableModels, setAvailableModels] = useState<AIModelOption[]>([])
  const [isLoadingModels, setIsLoadingModels] = useState(false)
  const [probe, setProbe] = useState<AIRuntimeCapabilityCheckResponse | null>(readAIRuntimeCapabilitySnapshot)
  const activeConfig = configsQuery.data?.find((c) => c.is_active) ?? null
  const capabilityResult = activeConfig?.api_key_masked && probe?.config_id === activeConfig.id &&
    probe.config_updated_at === activeConfig.updated_at ? probe : null

  const modelOptions = useMemo(
    () =>
      buildRuntimeModelOptions({
        selectedModelId: form.modelId,
        runtimeModelId: runtimeSettingsQuery.data?.model_id,
        provider: form.provider,
        availableModels,
      }),
    [availableModels, form.modelId, form.provider, runtimeSettingsQuery.data?.model_id],
  )

  const editingConfig = configsQuery.data?.find((config) => config.id === editingId)
  const hasSavedKey = Boolean(editingConfig?.api_key_masked)
  const destinationChanged = editingConfig && (editingConfig.provider !== form.provider ||
    (editingConfig.base_url ?? '') !== form.baseUrl.trim())
  const selectedAddress = form.baseUrl.trim() || (form.provider === 'anthropic'
    ? 'https://api.anthropic.com'
    : presets.data?.find((p) => p.id === form.provider)?.base_url)
  const canLoadModels = hasSavedKey && !destinationChanged && !form.apiKey && form.provider !== 'anthropic'

  function resetProbe() {
    clearAIRuntimeCapabilitySnapshot()
    setProbe(null)
  }

  // --- mutations ---

  const createMutation = useMutation({
    mutationFn: createAIRuntimeConfig,
    gcTime: 0,
    onSuccess: async () => {
      resetProbe()
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-configs'] })
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-settings'] })
      handleCancel()
      toast.success('配置已创建')
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : '创建配置失败')
    },
  })

  const patchMutation = useMutation({
    gcTime: 0,
    mutationFn: ({ id, ...payload }: { id: string } & Record<string, unknown>) => updateAIRuntimeConfig(id, payload),
    onSuccess: async () => {
      resetProbe()
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-configs'] })
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-settings'] })
      handleCancel()
      toast.success('配置已更新')
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : '更新配置失败')
    },
  })

  const deleteMutation = useMutation({
    mutationFn: deleteAIRuntimeConfig,
    onSuccess: async () => {
      resetProbe()
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-configs'] })
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-settings'] })
      handleCancel()
      toast.success('配置已删除')
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : '删除配置失败')
    },
  })

  const activateMutation = useMutation({
    mutationFn: activateAIRuntimeConfig,
    onSuccess: async () => {
      resetProbe()
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-configs'] })
      await queryClient.invalidateQueries({ queryKey: ['ai-runtime-settings'] })
      toast.success('已切换活跃配置')
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : '切换配置失败')
    },
  })

  const capabilityMutation = useMutation({
    mutationFn: (config: AIRuntimeConfig) =>
      checkAIRuntimeCapabilities({ config_id: config.id, provider: config.provider, model_id: config.model_id }),
    onSuccess: (result, config) => {
      const snapshot = { ...result, config_id: config.id, config_updated_at: config.updated_at }
      saveAIRuntimeCapabilitySnapshot(snapshot)
      setProbe(snapshot)
      if (result.text_generation.status === 'available') toast.success('连接成功')
      else toast.error(result.text_generation.detail || '连接测试失败，请检查配置。')
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : '运行时能力检测失败')
    },
  })

  // --- handlers ---

  function handleNew() {
    setEditingId(null)
    setForm(setup ? { ...emptyFormState, provider: 'openai_compatible', modelId: '', name: '我的模型' } : emptyFormState)
    setAvailableModels([])
    setShowForm(true)
  }

  function handleEdit(config: AIRuntimeConfig) {
    setEditingId(config.id)
    setForm({
      name: config.name,
      provider: config.provider,
      modelId: config.model_id,
      baseUrl: config.base_url ?? '',
      apiKey: '',
    })
    setAvailableModels([])
    setShowForm(true)
  }

  function handleCancel() {
    setPicker(false)
    setShowForm(false)
    setEditingId(null)
    setForm(emptyFormState)
    setAvailableModels([])
  }

  function handleDelete(config: AIRuntimeConfig) {
    if (window.confirm(`确定要删除配置「${config.name}」吗？`)) {
      deleteMutation.mutate(config.id)
    }
  }

  function handleActivate(config: AIRuntimeConfig) {
    if (config.is_active) return
    activateMutation.mutate(config.id)
  }

  async function handleLoadModels() {
    if (!canLoadModels || !editingId) return
    setIsLoadingModels(true)
    try {
      const response = await listAIRuntimeModels(editingId)
      setAvailableModels(response.models)
      toast.success(`已获取 ${response.models.length} 个可用模型`)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : '获取可用模型失败')
    } finally {
      setIsLoadingModels(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    event.stopPropagation()

    const name = form.name.trim()
    const modelId = form.modelId.trim()
    const apiKey = form.apiKey.trim()

    if (createMutation.isPending || patchMutation.isPending) return
    if (!name) {
      toast.error('请填写配置名称')
      return
    }
    if (!modelId) {
      toast.error('请先选择或填写默认模型')
      return
    }

    if (form.provider === 'openai_compatible' && !form.baseUrl.trim()) {
      toast.error('请填写兼容服务的 Base URL')
      return
    }
    if (destinationChanged && !apiKey) {
      toast.error('更换服务商或地址，请重新填写 Key')
      return
    }

    if (editingId) {
      const patch: Record<string, unknown> = { name, provider: form.provider, model_id: modelId, base_url: form.baseUrl.trim() || null }
      if (apiKey) patch.api_key = apiKey
      patchMutation.mutate({ id: editingId, ...patch })
    } else {
      if (!apiKey) {
        toast.error('首次保存时必须填写 API Key')
        return
      }
      createMutation.mutate({
        name,
        provider: form.provider,
        model_id: modelId,
        base_url: form.baseUrl.trim() || null,
        api_key: apiKey,
      })
    }
  }

  function handleCheckCapabilities() {
    if (activeConfig) {
      resetProbe()
      capabilityMutation.mutate(activeConfig)
    }
  }

  // --- loading / error states ---

  if (runtimeSettingsQuery.isLoading || configsQuery.isLoading) {
    return (
      <Card className="border border-border bg-card/95">
        <CardContent className="flex min-h-65 items-center justify-center">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Spinner className="size-4 animate-spin" />
            正在加载 AI 运行时配置...
          </div>
        </CardContent>
      </Card>
    )
  }

  if (runtimeSettingsQuery.isError || !runtimeSettingsQuery.data) {
    return (
      <Card className="border border-border bg-card/95">
        <CardContent className="flex min-h-65 flex-col items-center justify-center gap-4 text-center">
          <div className="space-y-2">
            <div className="text-lg font-semibold text-foreground">设置中心加载失败</div>
            <div className="text-sm text-muted-foreground">
              {runtimeSettingsQuery.error instanceof Error ? runtimeSettingsQuery.error.message : '未能获取 AI 运行时配置。'}
            </div>
          </div>
          <Button variant="outline" onClick={() => { runtimeSettingsQuery.refetch(); configsQuery.refetch() }}>
            重新加载
          </Button>
        </CardContent>
      </Card>
    )
  }

  const configs = configsQuery.data ?? []
  const starting = setup && showForm && !configs.length
  const isSaving = createMutation.isPending || patchMutation.isPending

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1.2fr)_360px] [&>*]:min-w-0">
      {/* Left: config list + form */}
      <div className={starting ? "space-y-4 xl:col-span-2" : "space-y-4"}>
        {/* Config list card */}
        <Card className={starting ? "hidden" : "border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]"}>
          <CardHeader>
            <div className="flex items-center justify-between gap-3">
              <div>
                <CardDescription className="text-primary/80">配置管理</CardDescription>
                <CardTitle className="text-2xl text-foreground">API 配置列表</CardTitle>
              </div>
              <Button size="sm" onClick={handleNew} disabled={showForm}>
                <Plus className="size-4 mr-1" />
                新增配置
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {configs.length === 0 ? (
              <div className="rounded-xl border border-dashed border-border bg-muted/20 p-8 text-center text-sm text-muted-foreground">
                {showForm ? '请填写服务商提供的地址、模型 ID 和 API Key。' : '还没有任何配置，点击「新增配置」创建第一个 API 配置。'}
              </div>
            ) : (
              <div className="space-y-2">
                {configs.map((config) => {
                  const active = config.is_active
                  const editing = editingId === config.id
                  return (
                    <div
                      key={config.id}
                      className={[
                        'flex items-center gap-3 rounded-xl border p-4 transition cursor-pointer',
                        active
                          ? 'border-primary/30 bg-primary/8'
                          : editing
                            ? 'border-primary/20 bg-primary/5'
                            : 'border-border bg-muted/35 hover:border-primary/20',
                      ].join(' ')}
                      onClick={() => handleActivate(config)}
                    >
                      <div className="flex items-center gap-2 shrink-0">
                        {active ? (
                          <Star className="size-4 text-primary fill-primary" />
                        ) : (
                          <Star className="size-4 text-muted-foreground/30" />
                        )}
                      </div>

                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-foreground truncate">{config.name}</span>
                          {active ? (
                            <Badge variant="outline" className="border-primary/30 text-primary text-xs">活跃</Badge>
                          ) : null}
                        </div>
                        <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                          <ProviderLabel provider={config.provider} />
                          <span>·</span>
                          <span className="truncate">{config.model_id}</span>
                          {config.api_key_masked ? (
                            <>
                              <span>·</span>
                              <span>{config.api_key_masked}</span>
                            </>
                          ) : null}
                        </div>
                      </div>

                      <div className="flex items-center gap-1 shrink-0">
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-8"
                          onClick={(e) => { e.stopPropagation(); handleEdit(config) }}
                          title="编辑"
                        >
                          <PencilSimple className="size-3.5" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-8 text-destructive hover:text-destructive"
                          onClick={(e) => { e.stopPropagation(); handleDelete(config) }}
                          disabled={deleteMutation.isPending}
                          title="删除"
                        >
                          <Trash className="size-3.5" />
                        </Button>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Edit/Create form */}
        {showForm ? (
          <Card className="border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
            <CardHeader>
              <div className="flex items-center justify-between gap-3">
                <CardTitle className="text-lg text-foreground">
                  {editingId ? '编辑配置' : '新增配置'}
                </CardTitle>
                <Button variant="ghost" size="icon" className="size-8" onClick={handleCancel}>
                  <X className="size-4" />
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              <form className="space-y-5" onSubmit={handleSubmit}>
                <div className="space-y-2">
                  <label className="text-sm font-medium text-foreground/85" htmlFor="config-name">配置名称</label>
                  <Input
                    id="config-name"
                    value={form.name}
                    onChange={(event) => setForm((prev) => ({ ...prev, name: event.target.value }))}
                    placeholder="例如 OpenAI 官方、Deepseek、本地网关"
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <label className="text-sm font-medium text-foreground/85">模型提供商</label>
                    <Select value={form.provider} onValueChange={(value) => {
                      setAvailableModels([])
                      setForm((prev) => ({ ...prev, provider: value, baseUrl: '', apiKey: '', modelId: '' }))
                    }}>
                      <SelectTrigger>
                        <SelectValue placeholder="选择模型提供商" />
                      </SelectTrigger>
                      <SelectContent>
                        {MODEL_PROVIDER_OPTIONS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-2">
                    <label className="text-sm font-medium text-foreground/85">默认模型</label>
                    <Input aria-label="默认模型" list="runtime-models" value={form.modelId}
                      placeholder="选择或输入模型 ID"
                      onChange={(event) => setForm((prev) => ({ ...prev, modelId: event.target.value }))} />
                    <datalist id="runtime-models">
                      {modelOptions.map((id) => <option key={id} value={id} />)}
                    </datalist>
                  </div>
                </div>

                <div className={starting ? "grid gap-4" : "grid gap-4 sm:grid-cols-[minmax(0,1fr)_180px]"}>
                  <div className="space-y-2">
                    <label className="text-sm font-medium text-foreground/85" htmlFor="config-base-url">
                      Base URL
                    </label>
                    <Input
                      id="config-base-url"
                      value={form.baseUrl}
                      onChange={(event) => {
                        setAvailableModels([])
                        setForm((prev) => ({ ...prev, baseUrl: event.target.value, apiKey: '' }))
                      }}
                      placeholder={form.provider === 'anthropic' ? '例如 https://api.anthropic.com' : '例如 https://api.openai.com/v1'}
                    />
                  </div>

                  <div className={starting ? "hidden" : "space-y-2"}>
                    <label className="text-sm font-medium text-foreground/85">可用模型</label>
                    <Button
                      variant="outline"
                      className="w-full"
                      onClick={handleLoadModels}
                      disabled={isLoadingModels || !canLoadModels}
                      type="button"
                    >
                      {isLoadingModels ? '获取中...' : '刷新模型列表'}
                    </Button>
                    {canLoadModels && <Button type="button" variant="link" onClick={() => setPicker(true)}>选择模型</Button>}
                    {!canLoadModels ? (
                      <div className="text-xs leading-5 text-muted-foreground">
                        {form.provider === 'anthropic' ? '请手动填写模型 ID。' : '保存后可在编辑时刷新列表。'}
                      </div>
                    ) : null}
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium text-foreground/85" htmlFor="config-api-key">
                    API Key
                  </label>
                  <Input
                    id="config-api-key"
                    type="password"
                    autoComplete="new-password"
                    value={form.apiKey}
                    onChange={(event) => setForm((prev) => ({ ...prev, apiKey: event.target.value }))}
                    placeholder={destinationChanged ? '地址已变更，请重新填写 Key' : hasSavedKey ? '留空保留本配置的 Key' : '请填入自己的 Key'}
                  />
                  {hasSavedKey && editingId ? (
                    <Button type="button" variant="outline" size="sm" disabled={isSaving} onClick={() => {
                      if (window.confirm('清除本配置的 Key？该配置将暂停模型调用，未保存的修改将丢弃。')) {
                        patchMutation.mutate({ id: editingId, clear_api_key: true })
                      }
                    }}>
                      清除已保存的 Key
                    </Button>
                  ) : null}
                  <div className="space-y-1 rounded-lg border border-border bg-muted/30 p-3 text-xs leading-5 text-muted-foreground">
                    <p className="break-all">请求将发往 {selectedAddress || (form.provider === 'openai_compatible'
                      ? '待填写的兼容服务地址' : form.provider + ' 默认地址')}，模型为 {form.modelId.trim() || '待填写'}。调用费用由你承担。</p>
                    <p>Key 以明文保存在服务端数据库，站点管理员及数据库或备份访问者可能读取。建议自部署，使用单独、有限额、可撤销的 Key。</p>
                  </div>
                </div>

                {availableModels.length > 0 ? (
                  <div className="rounded-xl border border-border bg-muted/35 p-4">
                    <div className="mb-3 text-sm font-medium text-foreground">
                      当前可用模型
                      <span className="ml-2 text-xs font-normal text-muted-foreground">共 {availableModels.length} 个</span>
                    </div>
                    <div className="space-y-3">
                      {CATEGORY_ORDER.map((category) => {
                        const models = availableModels.filter((m) => classifyModel(m.id) === category)
                        if (models.length === 0) return null
                        return (
                          <div key={category}>
                            <div className="mb-1.5 text-xs font-medium text-muted-foreground/70">{category}</div>
                            <div className="flex flex-wrap gap-2">
                              {models.map((model) => {
                                const selected = model.id === form.modelId
                                return (
                                  <button
                                    key={model.id}
                                    type="button"
                                    className={[
                                      'rounded-full border px-3 py-1.5 text-xs transition',
                                      selected
                                        ? 'border-primary bg-primary/15 text-primary'
                                        : 'border-border bg-background text-muted-foreground hover:border-primary/25 hover:text-foreground',
                                    ].join(' ')}
                                    onClick={() => setForm((prev) => ({ ...prev, modelId: model.id }))}
                                  >
                                    {model.id}
                                  </button>
                                )
                              })}
                            </div>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                ) : null}

                <div className="flex justify-end gap-2">
                  <Button type="button" variant="outline" onClick={handleCancel}>
                    取消
                  </Button>
                  <Button type="submit" disabled={isSaving}>
                    {isSaving ? '保存中...' : editingId ? '保存修改' : '创建配置'}
                  </Button>
                </div>
              </form>
              <ModelPickerDialog open={picker} onOpenChange={setPicker} hideSettingsLink
                selectedModelId={form.modelId} availableModels={availableModels} isLoadingModels={isLoadingModels}
                hasSavedRuntimeKey={canLoadModels} onRefresh={handleLoadModels}
                onSelect={modelId => { setForm(prev => ({ ...prev, modelId })); setPicker(false) }} />
            </CardContent>
          </Card>
        ) : null}
      </div>

      {/* Right: active config + capabilities */}
      <div className={starting ? "hidden" : "space-y-4"}>
        <Card className="border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
          <CardHeader>
            <div className="flex items-start justify-between gap-3">
              <CardTitle className="flex items-center gap-2 text-lg text-foreground">
                <HardDrives className="size-4 text-primary" />
                当前生效配置
              </CardTitle>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleCheckCapabilities}
                disabled={showForm || isSaving || capabilityMutation.isPending || !activeConfig?.api_key_masked}
              >
                {capabilityMutation.isPending ? '检测中...' : setup ? '测试连接' : '检测能力'}
              </Button>
            </div>
            <CardDescription>
              检测会使用当前配置发起模型请求，提供商可能收费。
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-foreground/85">
            {activeConfig ? (
              <>
                <div className="rounded-xl border border-primary/18 bg-primary/8 p-4">
                  <div>配置名：{activeConfig.name}</div>
                  <div className="mt-2">提供商：<ProviderLabel provider={activeConfig.provider} /></div>
                  <div className="mt-2">默认模型：{activeConfig.model_id}</div>
                  <div className="mt-2">来源：个人配置</div>
                </div>
                <div className="rounded-xl border border-border bg-muted/35 p-4">
                  <div>Base URL：{activeConfig.base_url || '使用默认地址'}</div>
                  <div className="mt-2">Key：{activeConfig.api_key_masked || '未配置'}</div>
                </div>
              </>
            ) : (
              <div className="rounded-xl border border-dashed border-border bg-muted/20 p-4 text-sm text-muted-foreground">
                当前没有生效的配置。请选择已有配置或新增配置。
              </div>
            )}
            {!activeConfig?.api_key_masked ? <div className="text-xs text-amber-300">请先保存可用的 API Key，再进行能力检测。</div> : null}

            {capabilityResult ? (
              <div className="space-y-2 pt-1">
                <div className="text-xs text-muted-foreground">
                  已检测 {capabilityResult.provider} / {capabilityResult.model_id}
                  <span className="ml-2">{new Date(capabilityResult.checked_at).toLocaleString('zh-CN')}</span>
                </div>
                {setup && capabilityResult.text_generation.status === 'available' &&
                  <p role="status" className="text-sm text-primary">连接成功，可以返回草稿继续试读。</p>}
                <CapabilityRow label="文本生成" item={capabilityResult.text_generation} />
                <CapabilityRow label="结构化助手" item={capabilityResult.structured_output} />
                <CapabilityRow label="Tool Calling" item={capabilityResult.tool_calling} />
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-border bg-muted/20 p-4 text-sm leading-6 text-muted-foreground">
                保存配置后点击「{setup ? '测试连接' : '检测能力'}」，可验证该模型是否支持文本生成与结构化输出。
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
