import { useState } from 'react'
import { SettingsTabBasic } from '@/components/ai/settings-tab-basic'
import { SettingsTabRouting } from '@/components/ai/settings-tab-routing'
import { SettingsTabDoctor } from '@/components/ai/settings-tab-doctor'

type SettingsTab = 'basic' | 'routing' | 'doctor'

const TABS: { key: SettingsTab; label: string }[] = [
  { key: 'basic', label: '基础配置' },
  { key: 'routing', label: '模型路由' },
  { key: 'doctor', label: '诊断工具' },
]

export function RuntimeSettingsPanel() {
  const [activeTab, setActiveTab] = useState<SettingsTab>('basic')

  return (
    <div className="space-y-6">
      {/* Tab bar */}
      <div className="flex gap-1 rounded-xl border border-border bg-muted/35 p-1">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            type="button"
            className={[
              'flex-1 rounded-lg px-4 py-2.5 text-sm font-medium transition',
              activeTab === tab.key
                ? 'bg-background text-foreground shadow-sm'
                : 'text-muted-foreground hover:text-foreground',
            ].join(' ')}
            onClick={() => setActiveTab(tab.key)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {activeTab === 'basic' && <SettingsTabBasic />}
      {activeTab === 'routing' && <SettingsTabRouting />}
      {activeTab === 'doctor' && <SettingsTabDoctor />}
    </div>
  )
}
