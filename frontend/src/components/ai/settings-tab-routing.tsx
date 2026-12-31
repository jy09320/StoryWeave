import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { listRoutingProfiles } from '@/services/ai'
import type { StepModelOverrides, RoutingProfile } from '@/types/api'

const STEP_KEYS: Array<keyof StepModelOverrides> = ['planner', 'retriever', 'writer', 'checker', 'reviser', 'observer']

const STEP_LABELS: Record<string, string> = {
  planner: '规划器',
  retriever: '检索器',
  writer: '写手',
  checker: '检查器',
  reviser: '改写器',
  observer: '观察器',
}

const LS_PROFILE_KEY = 'storyweave.routing-profile'
const LS_OVERRIDES_KEY = 'storyweave.routing-overrides'

function loadProfileFromStorage(): string | null {
  try {
    return localStorage.getItem(LS_PROFILE_KEY)
  } catch {
    return null
  }
}

function loadOverridesFromStorage(): Partial<StepModelOverrides> {
  try {
    const raw = localStorage.getItem(LS_OVERRIDES_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

export function SettingsTabRouting() {
  const profilesQuery = useQuery({
    queryKey: ['routing-profiles'],
    queryFn: listRoutingProfiles,
  })

  const [selectedProfile, setSelectedProfile] = useState<string | null>(loadProfileFromStorage)
  const [overrides, setOverrides] = useState<Record<string, string>>(() => {
    const saved = loadOverridesFromStorage()
    const result: Record<string, string> = {}
    for (const key of STEP_KEYS) {
      result[key] = saved[key]?.model_id ?? ''
    }
    return result
  })

  // Persist selected profile to localStorage
  useEffect(() => {
    try {
      if (selectedProfile) {
        localStorage.setItem(LS_PROFILE_KEY, selectedProfile)
      } else {
        localStorage.removeItem(LS_PROFILE_KEY)
      }
    } catch {
      // ignore storage errors
    }
  }, [selectedProfile])

  function handleProfileSelect(profileKey: string, profile: RoutingProfile) {
    setSelectedProfile(profileKey)
    // Pre-fill overrides from the selected profile
    const next: Record<string, string> = {}
    for (const key of STEP_KEYS) {
      next[key] = profile.steps[key]?.model_id ?? ''
    }
    setOverrides(next)
  }

  function handleOverrideChange(step: string, value: string) {
    setOverrides((prev) => ({ ...prev, [step]: value }))
  }

  function handleSave() {
    const payload: Partial<StepModelOverrides> = {}
    for (const key of STEP_KEYS) {
      const modelId = overrides[key]?.trim()
      if (modelId) {
        payload[key] = { model_id: modelId }
      }
    }
    try {
      localStorage.setItem(LS_OVERRIDES_KEY, JSON.stringify(payload))
      toast.success('路由配置已保存')
    } catch {
      toast.error('保存失败')
    }
  }

  const profiles = profilesQuery.data?.profiles ?? {}

  return (
    <div className="space-y-6">
      {/* Section 1: Routing Profile Cards */}
      <Card className="border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
        <CardHeader>
          <CardDescription className="text-primary/80">路由配置</CardDescription>
          <CardTitle className="text-2xl text-foreground">选择路由方案</CardTitle>
        </CardHeader>
        <CardContent>
          {profilesQuery.isLoading ? (
            <div className="text-sm text-muted-foreground">正在加载路由方案...</div>
          ) : profilesQuery.isError ? (
            <div className="text-sm text-destructive">
              {profilesQuery.error instanceof Error ? profilesQuery.error.message : '加载路由方案失败'}
            </div>
          ) : Object.keys(profiles).length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-muted/20 p-8 text-center text-sm text-muted-foreground">
              暂无可用的路由方案。
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {Object.entries(profiles).map(([key, profile]) => {
                const isSelected = selectedProfile === key
                return (
                  <button
                    key={key}
                    type="button"
                    className={[
                      'rounded-xl border p-4 text-left transition',
                      isSelected
                        ? 'border-primary bg-primary/8 shadow-[0_0_0_1px_rgba(var(--primary),0.15)]'
                        : 'border-border bg-muted/35 hover:border-primary/25',
                    ].join(' ')}
                    onClick={() => handleProfileSelect(key, profile)}
                  >
                    <div className="text-sm font-semibold text-foreground">{key}</div>
                    <div className="mt-1 text-xs leading-5 text-muted-foreground">{profile.description}</div>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {Object.entries(profile.steps).map(([step, stepConfig]) => {
                        if (!stepConfig.model_id) return null
                        return (
                          <Badge key={step} variant="outline" className="text-xs">
                            {step} → {stepConfig.model_id}
                          </Badge>
                        )
                      })}
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Section 2: Per-Step Model Router */}
      <Card className="border border-border bg-card/95 shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
        <CardHeader>
          <CardDescription className="text-primary/80">步骤级覆盖</CardDescription>
          <CardTitle className="text-2xl text-foreground">Per-Step 模型路由</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {STEP_KEYS.map((step) => (
              <div key={step} className="grid items-center gap-3 sm:grid-cols-[120px_1fr]">
                <label className="text-sm font-medium text-foreground/85" htmlFor={`step-${step}`}>
                  {STEP_LABELS[step]}
                  <span className="ml-1.5 text-xs text-muted-foreground">({step})</span>
                </label>
                <Input
                  id={`step-${step}`}
                  value={overrides[step] ?? ''}
                  onChange={(e) => handleOverrideChange(step, e.target.value)}
                  placeholder="跟随全局配置"
                />
              </div>
            ))}
          </div>
          <div className="mt-6 flex justify-end">
            <Button onClick={handleSave}>保存路由配置</Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
