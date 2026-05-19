<template>
  <section class="space-y-6 px-20 pb-4">
    <div v-if="error" class="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-600">
      {{ error }}
    </div>
    <div
      v-if="successMessage"
      class="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700"
    >
      {{ successMessage }}
    </div>

    <section class="surface-panel-soft overflow-hidden rounded-[30px] border border-slate-200/70">
      <button
        type="button"
        class="flex min-h-[5.75rem] w-full items-center justify-between px-6 py-5 text-left"
        @click="generalOpen = !generalOpen"
      >
        <span class="text-base font-semibold text-slate-900">通用设置</span>
        <ChevronDown class="size-5 text-slate-400 transition" :class="generalOpen ? 'rotate-180' : ''" />
      </button>

      <div v-if="generalOpen" class="border-t border-slate-200/70 px-6 pb-6 pt-2">
        <div class="grid gap-4 lg:grid-cols-2">
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">默认连接超时（秒）</span>
            <input
              v-model.number="profileForm.timeout"
              type="number"
              min="10"
              max="300"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
            />
          </label>
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">默认工作目录</span>
            <input
              v-model="profileForm.working_dir"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
            />
          </label>
        </div>

        <div class="mt-6 space-y-3">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-medium text-slate-700">环境变量配置</h3>
            <button class="rounded-full border border-slate-200 px-3 py-1.5 text-xs text-slate-600" @click="addProfileEnvRow">
              添加环境变量
            </button>
          </div>

          <div class="space-y-3">
            <div
              v-for="(env, index) in profileEnvRows"
              :key="`profile-env-${index}`"
              class="grid gap-3 md:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_6rem]"
            >
              <input
                v-model="env.key"
                class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                placeholder="变量名"
              />
              <input
                v-model="env.value"
                class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                placeholder="变量值"
              />
              <button class="rounded-2xl border border-rose-200 px-3 py-3 text-sm text-rose-600" @click="removeProfileEnvRow(index)">
                删除
              </button>
            </div>

            <div v-if="!profileEnvRows.length" class="rounded-[24px] bg-blue-50/80 px-5 py-6 text-sm text-blue-700">
              当前没有环境变量配置。
            </div>
          </div>
        </div>

        <div class="mt-6 flex flex-wrap gap-3">
          <button class="rounded-full bg-slate-900 px-5 py-2.5 text-sm font-medium text-white" @click="saveProfile">
            保存设置
          </button>
          <button class="rounded-full border border-slate-200 px-5 py-2.5 text-sm text-slate-600" @click="resetProfile">
            重置默认
          </button>
        </div>
      </div>
    </section>

    <section class="surface-panel-soft overflow-hidden rounded-[30px] border border-slate-200/70">
      <button
        type="button"
        class="flex min-h-[5.75rem] w-full items-center justify-between px-6 py-5 text-left"
        @click="presetsOpen = !presetsOpen"
      >
        <span class="inline-flex items-center gap-2 text-base font-semibold text-slate-900">
          <Sparkles class="size-4 text-blue-600" />
          <span>浏览连接器</span>
        </span>
        <ChevronDown class="size-5 text-slate-400 transition" :class="presetsOpen ? 'rotate-180' : ''" />
      </button>

      <div v-if="presetsOpen" class="border-t border-slate-200/70 px-6 pb-6 pt-5">
        <div class="mb-4 flex flex-wrap items-center gap-2">
          <button
            v-for="category in presetCategories"
            :key="category"
            type="button"
            class="rounded-full px-3 py-1.5 text-xs transition"
            :class="selectedPresetCategory === category ? 'bg-slate-900 text-white' : 'border border-slate-200 bg-white text-slate-600'"
            @click="selectedPresetCategory = category"
          >
            {{ category }}
          </button>
        </div>

        <div class="grid gap-4 xl:grid-cols-2">
          <article
            v-for="preset in visiblePresets"
            :key="preset.id"
            class="rounded-[28px] border border-slate-200/80 bg-white/90 px-5 py-5 shadow-[0_12px_30px_rgba(148,163,184,0.08)]"
          >
            <div class="flex items-start justify-between gap-4">
              <div>
                <div class="flex flex-wrap items-center gap-2">
                  <h3 class="text-base font-semibold text-slate-900">{{ preset.title }}</h3>
                  <span class="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] text-slate-500">{{ preset.category }}</span>
                  <span
                    v-if="preset.recommended"
                    class="rounded-full bg-blue-100 px-2.5 py-1 text-[11px] text-blue-700"
                  >
                    推荐
                  </span>
                </div>
                <div class="mt-2 text-sm text-slate-500">{{ preset.description }}</div>
              </div>
              <span class="rounded-full border border-slate-200 px-3 py-1 text-xs text-slate-500">
                {{ preset.transport }}
              </span>
            </div>

            <div class="mt-4 grid gap-3 lg:grid-cols-4">
              <div class="rounded-2xl bg-slate-50 px-3 py-3">
                <div class="text-xs text-slate-400">服务名</div>
                <div class="mt-1 text-sm font-medium text-slate-800">{{ preset.serverName }}</div>
              </div>
              <div class="rounded-2xl bg-slate-50 px-3 py-3">
                <div class="text-xs text-slate-400">启动命令</div>
                <div class="mt-1 text-sm font-medium text-slate-800">{{ preset.command || '-' }}</div>
              </div>
              <div class="rounded-2xl bg-slate-50 px-3 py-3">
                <div class="text-xs text-slate-400">超时</div>
                <div class="mt-1 text-sm font-medium text-slate-800">{{ preset.timeout }}s</div>
              </div>
              <div class="rounded-2xl bg-slate-50 px-3 py-3">
                <div class="text-xs text-slate-400">参数数</div>
                <div class="mt-1 text-sm font-medium text-slate-800">{{ preset.args.length }}</div>
              </div>
            </div>

            <div class="mt-4">
              <div class="text-sm font-medium text-slate-800">适用场景</div>
              <ul class="mt-2 space-y-2 text-sm text-slate-500">
                <li v-for="highlight in preset.highlights" :key="highlight" class="flex items-start gap-2">
                  <span class="mt-[7px] size-1.5 rounded-full bg-blue-500"></span>
                  <span>{{ highlight }}</span>
                </li>
              </ul>
            </div>

            <div class="mt-5 flex flex-wrap gap-3">
              <button
                class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white"
                @click="applyPreset(preset)"
              >
                一键填入表单
              </button>
              <button
                class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600"
                @click="togglePresetDetail(preset.id)"
              >
                {{ expandedPresetId === preset.id ? '收起详情' : '查看详情' }}
              </button>
            </div>

            <div v-if="expandedPresetId === preset.id" class="mt-5 rounded-[24px] border border-slate-200 bg-slate-50/70 px-4 py-4">
              <div class="grid gap-4 lg:grid-cols-3">
                <div>
                  <div class="text-xs text-slate-400">启动命令</div>
                  <pre class="mt-2 overflow-auto rounded-2xl bg-slate-900 px-3 py-3 text-xs leading-6 text-slate-100">{{ preset.command || '(无)' }}</pre>
                </div>
                <div>
                  <div class="text-xs text-slate-400">参数</div>
                  <pre class="mt-2 overflow-auto rounded-2xl bg-slate-900 px-3 py-3 text-xs leading-6 text-slate-100">{{ preset.args.join('\n') || '(无)' }}</pre>
                </div>
                <div>
                  <div class="text-xs text-slate-400">默认高级配置</div>
                  <pre class="mt-2 overflow-auto rounded-2xl bg-white px-3 py-3 text-xs leading-6 text-slate-600">{{ JSON.stringify(preset.config, null, 2) }}</pre>
                </div>
              </div>
            </div>
          </article>
        </div>
      </div>
    </section>

    <section class="space-y-4">
      <div class="flex items-center justify-between gap-4 px-2">
        <h3 class="pl-4 text-base font-semibold text-slate-900">已启用连接器</h3>
        <button class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600" @click="loadConnections">
          刷新连接列表
        </button>
      </div>

      <div v-if="enabledConnections.length" class="grid gap-4 lg:grid-cols-2">
        <article
          v-for="connection in enabledConnections"
          :key="connection.id"
          class="surface-panel-soft rounded-[30px] border border-slate-200/70 px-6 py-5"
        >
          <div class="flex items-start justify-between gap-3">
            <div>
              <div class="text-base font-semibold text-slate-900">{{ connection.server_name }}</div>
              <div class="mt-2 flex flex-wrap gap-2 text-xs text-slate-400">
                <span>{{ connection.transport }}</span>
                <span>timeout {{ connection.timeout }}s</span>
                <span>{{ connection.cwd || '未设置工作目录' }}</span>
              </div>
            </div>
            <span class="rounded-full bg-emerald-50 px-3 py-1 text-xs text-emerald-700 whitespace-nowrap">已启用</span>
          </div>
          <p class="mt-4 text-sm leading-6 text-slate-500">{{ connection.description || '暂无描述' }}</p>
          <div class="mt-4 flex flex-wrap gap-3">
            <button
              class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600"
              @click="prefillConnectionForm(connection)"
            >
              复制到新建表单
            </button>
            <button
              class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600"
              @click="toggleConnection(connection.id, false)"
            >
              禁用
            </button>
            <button
              class="rounded-full border border-rose-200 px-4 py-2 text-sm text-rose-600"
              @click="removeConnection(connection.id)"
            >
              删除
            </button>
          </div>
        </article>
      </div>

      <div
        v-else
        class="flex min-h-[5rem] items-center rounded-[30px] bg-blue-100/80 px-6 text-base text-blue-700"
      >
        暂无已启用连接器
      </div>
    </section>

    <section class="space-y-4">
      <div class="px-2">
        <h3 class="pl-4 text-base font-semibold text-slate-900">未启用连接器</h3>
      </div>

      <div v-if="disabledConnections.length" class="grid gap-4 lg:grid-cols-2">
        <article
          v-for="connection in disabledConnections"
          :key="connection.id"
          class="surface-panel-soft rounded-[30px] border border-slate-200/70 px-6 py-5"
        >
          <div class="flex items-start justify-between gap-3">
            <div>
              <div class="text-base font-semibold text-slate-900">{{ connection.server_name }}</div>
              <div class="mt-2 flex flex-wrap gap-2 text-xs text-slate-400">
                <span>{{ connection.transport }}</span>
                <span>timeout {{ connection.timeout }}s</span>
                <span>{{ connection.cwd || '未设置工作目录' }}</span>
              </div>
            </div>
            <span class="rounded-full bg-amber-50 px-3 py-1 text-xs text-amber-700">未启用</span>
          </div>
          <p class="mt-4 text-sm leading-6 text-slate-500">{{ connection.description || '暂无描述' }}</p>
          <div class="mt-4 flex flex-wrap gap-3">
            <button
              class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600"
              @click="toggleConnection(connection.id, true)"
            >
              启用
            </button>
            <button
              class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600"
              @click="prefillConnectionForm(connection)"
            >
              复制配置
            </button>
          </div>
        </article>
      </div>

      <div
        v-else
        class="flex min-h-[5rem] items-center rounded-[30px] bg-blue-100/80 px-6 text-base text-blue-700"
      >
        暂无其他连接器
      </div>
    </section>

    <section class="surface-panel-soft overflow-hidden rounded-[30px] border border-slate-200/70">
      <div class="flex min-h-[5.75rem] items-center justify-between px-6 py-5">
        <h3 class="text-base font-semibold text-slate-900">连接器操作</h3>
        <button class="rounded-full bg-blue-500 px-5 py-2.5 text-sm font-medium text-white" @click="showCreateForm = !showCreateForm">
          {{ showCreateForm ? '收起新建表单' : '添加新连接器' }}
        </button>
      </div>

      <form v-if="showCreateForm" class="border-t border-slate-200/70 px-6 pb-6 pt-2" @submit.prevent="createConnection">
        <div class="grid gap-4 lg:grid-cols-2">
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">服务名称</span>
            <input
              v-model="connectionForm.server_name"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              placeholder="例如：math"
            />
          </label>
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">传输方式</span>
            <select
              v-model="connectionForm.transport"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
            >
              <option value="stdio">stdio</option>
              <option value="sse">sse</option>
            </select>
          </label>

          <label v-if="connectionForm.transport === 'stdio'" class="space-y-2">
            <span class="text-sm font-medium text-slate-700">启动命令</span>
            <input
              v-model="commandText"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              placeholder="例如：python / npx / uvx"
            />
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">
              {{ connectionForm.transport === 'stdio' ? '参数（每行一个）' : '附加参数（每行一个，可选）' }}
            </span>
            <textarea
              v-model="argsText"
              rows="5"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              :placeholder="connectionForm.transport === 'stdio' ? '例如：\nF:/path/to/server.py' : '通常可留空'"
            ></textarea>
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">工作目录</span>
            <input
              v-model="connectionForm.cwd"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              placeholder="可选"
            />
          </label>
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">连接超时</span>
            <input
              v-model.number="connectionForm.timeout"
              type="number"
              min="1"
              max="300"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
            />
          </label>
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">描述</span>
            <input
              v-model="connectionForm.description"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              placeholder="连接器用途说明"
            />
          </label>
        </div>

        <div class="mt-4 grid gap-4 lg:grid-cols-2">
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">环境变量（JSON）</span>
            <textarea
              v-model="connectionEnvText"
              rows="6"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 font-mono text-sm outline-none"
            ></textarea>
          </label>
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">高级配置（JSON）</span>
            <textarea
              v-model="connectionConfigText"
              rows="6"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 font-mono text-sm outline-none"
            ></textarea>
          </label>
        </div>

        <div class="mt-6 flex flex-wrap gap-3">
          <button class="rounded-full bg-slate-900 px-5 py-2.5 text-sm font-medium text-white" type="submit">
            创建连接器
          </button>
          <button
            class="rounded-full border border-blue-200 px-5 py-2.5 text-sm text-blue-700"
            type="button"
            :disabled="testingConnection"
            @click="testConnection"
          >
            {{ testingConnection ? '测试中...' : '测试连接' }}
          </button>
          <button class="rounded-full border border-slate-200 px-5 py-2.5 text-sm text-slate-600" type="button" @click="resetCreateForm">
            清空表单
          </button>
        </div>
      </form>
    </section>

    <section class="surface-panel-soft overflow-hidden rounded-[30px] border border-slate-200/70">
      <button
        type="button"
        class="flex min-h-[5.75rem] w-full items-center justify-between px-6 py-5 text-left"
        @click="usageOpen = !usageOpen"
      >
        <span class="inline-flex items-center gap-2 text-base font-semibold text-slate-900">
          <BookOpen class="size-4 text-blue-600" />
          <span>使用说明</span>
        </span>
        <ChevronDown class="size-5 text-slate-400 transition" :class="usageOpen ? 'rotate-180' : ''" />
      </button>

      <div v-if="usageOpen" class="border-t border-slate-200/70 px-6 pb-6 pt-5 text-[15px] leading-8 text-slate-800">
        <h3 class="text-2xl font-semibold tracking-tight text-slate-950">连接器管理</h3>
        <div class="mt-6 space-y-4">
          <p><strong>已启用连接器：</strong>显示当前已配置并启用的连接器，支持直接查看和继续调整。</p>
          <p><strong>浏览连接器：</strong>提供常见 MCP 连接器模板，可一键填入下方表单，减少手工录入成本。</p>
          <p><strong>测试连接：</strong>不会写入数据库，只会尝试启动当前表单里的连接器并列出可发现的工具。</p>
          <div>
            <div class="font-semibold">状态指示：</div>
            <ul class="mt-3 list-disc space-y-2 pl-6">
              <li>✅ 正常运行</li>
              <li>⚠️ 配置未完成或格式错误</li>
              <li>❌ 连接失败</li>
            </ul>
          </div>
          <div>
            <div class="font-semibold">支持的连接器类型：</div>
            <ul class="mt-3 list-disc space-y-2 pl-6">
              <li>仓库自带示例：Math Server</li>
              <li>文档协作：Canva、Notion</li>
              <li>代码托管：GitHub</li>
              <li>沟通工具：Slack、邮件类服务</li>
              <li>远程服务：SSE 网关与自定义 MCP Server</li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <div class="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      💡 提示：连接器需要正确的 API 权限和网络访问才能正常工作。
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { BookOpen, ChevronDown, Sparkles } from 'lucide-vue-next'
import {
  createMcpConnection,
  deleteMcpConnection,
  disableMcpConnection,
  enableMcpConnection,
  getMcpProfile,
  listMcpConnections,
  resetMcpProfile,
  testMcpConnection,
  updateMcpProfile,
  type McpConnection,
  type McpConnectionPayload,
} from '@/api/mcp'
import { mcpPresets, type McpPreset } from '@/config/mcp-presets'

interface EnvRow {
  key: string
  value: string
}

const error = ref('')
const successMessage = ref('')
const generalOpen = ref(false)
const usageOpen = ref(false)
const presetsOpen = ref(true)
const showCreateForm = ref(false)
const expandedPresetId = ref('')
const selectedPresetCategory = ref('全部')
const connections = ref<McpConnection[]>([])
const profileEnvRows = ref<EnvRow[]>([])
const testingConnection = ref(false)

const profileForm = reactive({
  timeout: 30,
  working_dir: '',
})

const connectionForm = reactive({
  server_name: '',
  cwd: '',
  transport: 'stdio' as 'stdio' | 'sse',
  timeout: 30,
  description: '',
})

const commandText = ref('')
const argsText = ref('')
const connectionEnvText = ref('{}')
const connectionConfigText = ref('{}')

const enabledConnections = computed(() => connections.value.filter((item) => item.enabled))
const disabledConnections = computed(() => connections.value.filter((item) => !item.enabled))

const presetCategories = computed(() => [
  '全部',
  ...Array.from(new Set(mcpPresets.map((item) => item.category))),
])

const visiblePresets = computed(() =>
  selectedPresetCategory.value === '全部'
    ? mcpPresets
    : mcpPresets.filter((item) => item.category === selectedPresetCategory.value),
)

const clearMessages = () => {
  error.value = ''
  successMessage.value = ''
}

const normalizeEnvRows = (envVars: Record<string, string>) => {
  const rows = Object.entries(envVars || {}).map(([key, value]) => ({ key, value }))
  profileEnvRows.value = rows.length ? rows : []
}

const profileEnvToObject = () =>
  profileEnvRows.value.reduce<Record<string, string>>((acc, item) => {
    if (item.key.trim()) {
      acc[item.key.trim()] = item.value
    }
    return acc
  }, {})

const loadProfile = async () => {
  const profile = await getMcpProfile()
  profileForm.timeout = profile.timeout
  profileForm.working_dir = profile.working_dir
  normalizeEnvRows(profile.env_vars || {})
}

const loadConnections = async () => {
  const payload = await listMcpConnections(false)
  connections.value = payload.connections || []
}

const saveProfile = async () => {
  clearMessages()
  try {
    await updateMcpProfile({
      timeout: profileForm.timeout,
      working_dir: profileForm.working_dir,
      env_vars: profileEnvToObject(),
    })
    successMessage.value = '通用设置已保存。'
    await loadProfile()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '通用设置保存失败。'
  }
}

const resetProfile = async () => {
  clearMessages()
  try {
    await resetMcpProfile()
    successMessage.value = '通用设置已重置。'
    await loadProfile()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '通用设置重置失败。'
  }
}

const addProfileEnvRow = () => {
  profileEnvRows.value.push({ key: '', value: '' })
}

const removeProfileEnvRow = (index: number) => {
  profileEnvRows.value.splice(index, 1)
}

const resetCreateForm = () => {
  connectionForm.server_name = ''
  connectionForm.cwd = ''
  connectionForm.transport = 'stdio'
  connectionForm.timeout = 30
  connectionForm.description = ''
  commandText.value = ''
  argsText.value = ''
  connectionEnvText.value = '{}'
  connectionConfigText.value = '{}'
}

const parseJsonText = (value: string, fieldName: string) => {
  try {
    return JSON.parse(value || '{}') as Record<string, unknown>
  } catch {
    throw new Error(`${fieldName} 不是合法 JSON。`)
  }
}

const splitArgsText = () =>
  argsText.value
    .split('\n')
    .map((item) => item.trim())
    .filter(Boolean)

const buildConnectionPayload = (): McpConnectionPayload => {
  const config = parseJsonText(connectionConfigText.value, '高级配置')
  const args = splitArgsText()

  if (connectionForm.transport === 'stdio') {
    if (!commandText.value.trim()) {
      throw new Error('stdio 连接必须填写启动命令。')
    }
    config.command = commandText.value.trim()
  } else {
    delete config.command
  }

  return {
    server_name: connectionForm.server_name.trim(),
    args,
    env: parseJsonText(connectionEnvText.value, '环境变量') as Record<string, string>,
    cwd: connectionForm.cwd.trim() || null,
    transport: connectionForm.transport,
    timeout: connectionForm.timeout,
    enabled: true,
    description: connectionForm.description.trim() || null,
    config,
  }
}

const createConnection = async () => {
  clearMessages()
  try {
    await createMcpConnection(buildConnectionPayload())
    successMessage.value = '连接器已创建。'
    showCreateForm.value = false
    resetCreateForm()
    await loadConnections()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '连接器创建失败。'
  }
}

const testConnection = async () => {
  clearMessages()
  testingConnection.value = true
  try {
    const result = await testMcpConnection(buildConnectionPayload())
    if (result.success) {
      successMessage.value = result.tool_names.length
        ? `测试成功：发现 ${result.tool_count} 个工具（${result.tool_names.join('、')}）。`
        : '测试成功，但该连接未暴露工具。'
    } else {
      error.value = `测试失败：${result.message}`
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '连接测试失败。'
  } finally {
    testingConnection.value = false
  }
}

const toggleConnection = async (connectionId: string, enabled: boolean) => {
  clearMessages()
  try {
    if (enabled) {
      await enableMcpConnection(connectionId)
      successMessage.value = '连接器已启用。'
    } else {
      await disableMcpConnection(connectionId)
      successMessage.value = '连接器已禁用。'
    }
    await loadConnections()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '连接器状态切换失败。'
  }
}

const removeConnection = async (connectionId: string) => {
  clearMessages()
  try {
    await deleteMcpConnection(connectionId)
    successMessage.value = '连接器已删除。'
    await loadConnections()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '连接器删除失败。'
  }
}

const fillConnectionForm = ({
  serverName,
  cwd,
  transport,
  timeout,
  description,
  command,
  args,
  env,
  config,
}: {
  serverName: string
  cwd?: string | null
  transport: 'stdio' | 'sse'
  timeout: number
  description?: string | null
  command?: string
  args: string[]
  env: Record<string, string>
  config: Record<string, unknown>
}) => {
  showCreateForm.value = true
  connectionForm.server_name = serverName
  connectionForm.cwd = cwd || ''
  connectionForm.transport = transport
  connectionForm.timeout = timeout
  connectionForm.description = description || ''
  commandText.value = command || ''
  argsText.value = args.join('\n')
  connectionEnvText.value = JSON.stringify(env || {}, null, 2)
  connectionConfigText.value = JSON.stringify(config || {}, null, 2)
}

const prefillConnectionForm = (connection: McpConnection) => {
  const config = (connection.config || {}) as Record<string, unknown>
  const configCommand = typeof config.command === 'string' ? config.command : ''
  const rawArgs = Array.isArray(connection.args) ? [...connection.args] : []
  const isStdio = connection.transport === 'stdio'
  const command = isStdio ? (configCommand || rawArgs[0] || '') : ''
  const args = isStdio && !configCommand ? rawArgs.slice(1) : rawArgs

  fillConnectionForm({
    serverName: `${connection.server_name}-copy`,
    cwd: connection.cwd || '',
    transport: isStdio ? 'stdio' : 'sse',
    timeout: connection.timeout,
    description: connection.description || '',
    command,
    args,
    env: connection.env || {},
    config,
  })
}

const applyPreset = (preset: McpPreset) => {
  fillConnectionForm({
    serverName: preset.serverName,
    cwd: preset.cwd || '',
    transport: preset.transport,
    timeout: preset.timeout,
    description: preset.description,
    command: preset.command,
    args: preset.args,
    env: preset.env,
    config: preset.config,
  })
  successMessage.value = `已将「${preset.title}」模板填入下方表单。`
  error.value = ''
}

const togglePresetDetail = (presetId: string) => {
  expandedPresetId.value = expandedPresetId.value === presetId ? '' : presetId
}

void Promise.all([loadProfile(), loadConnections()]).catch((err) => {
  error.value = err instanceof Error ? err.message : 'MCP 页面初始化失败。'
})
</script>
