<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Plus, Refresh, Search, View } from '@element-plus/icons-vue'
import { createTask, getTasks } from '../api/tasks'
import { STATUS_META } from '../constants/task'
import type { CreateTaskPayload, TaskStatus, TaskSummary } from '../types/task'
import { formatDateTime } from '../utils'

const router = useRouter()
const tasks = ref<TaskSummary[]>([])
const loading = ref(false)
const creating = ref(false)
const dialogVisible = ref(false)
const keyword = ref('')
const statusFilter = ref<TaskStatus | ''>('')
const formRef = ref<FormInstance>()
const createForm = reactive<CreateTaskPayload>({ host: '', account: 'ops_admin', description: '' })

const statusOptions = Object.entries(STATUS_META).map(([value, meta]) => ({ value, label: meta.label }))
const filteredTasks = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  return tasks.value.filter((task) => {
    const matchesKeyword = !query || `${task.id} ${task.host} ${task.description}`.toLowerCase().includes(query)
    return matchesKeyword && (!statusFilter.value || task.status === statusFilter.value)
  })
})

const validateHost = (_rule: unknown, value: string, callback: (error?: Error) => void) => {
  const parts = value.split('.')
  const valid = parts.length === 4 && parts.every((part) => /^\d{1,3}$/.test(part) && Number(part) <= 255)
  callback(valid ? undefined : new Error('请输入有效的 IPv4 地址'))
}

const rules: FormRules = {
  host: [{ required: true, message: '请输入主机 IP', trigger: 'blur' }, { validator: validateHost, trigger: 'blur' }],
  account: [{ required: true, message: '请输入 SSH 账号', trigger: 'blur' }],
  description: [
    { required: true, message: '请输入故障描述', trigger: 'blur' },
    { min: 10, max: 200, message: '故障描述长度应为 10–200 个字符', trigger: 'blur' },
  ],
}

async function loadTasks() {
  loading.value = true
  try {
    tasks.value = await getTasks()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '任务列表加载失败')
  } finally {
    loading.value = false
  }
}

function openCreateDialog() {
  dialogVisible.value = true
  nextTick(() => formRef.value?.clearValidate())
}

async function submitTask() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  creating.value = true
  try {
    const task = await createTask({
      host: createForm.host.trim(),
      account: createForm.account.trim(),
      description: createForm.description.trim(),
    })
    dialogVisible.value = false
    ElMessage.success('任务创建成功')
    router.push(`/tasks/${task.id}`)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '任务创建失败')
  } finally {
    creating.value = false
  }
}

function resetForm() {
  Object.assign(createForm, { host: '', account: 'ops_admin', description: '' })
  formRef.value?.clearValidate()
}

function resetFilters() {
  keyword.value = ''
  statusFilter.value = ''
}

onMounted(loadTasks)
</script>

<template>
  <section class="page-container">
    <div class="page-heading">
      <div>
        <h1>运维任务</h1>
        <p>统一管理诊断、变更审批与受控执行流程</p>
      </div>
      <div class="heading-actions">
        <el-button :icon="Refresh" :loading="loading" @click="loadTasks">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreateDialog">新增任务</el-button>
      </div>
    </div>

    <el-card shadow="never" class="table-card">
      <div class="table-toolbar">
        <div class="filters">
          <el-input v-model="keyword" :prefix-icon="Search" clearable placeholder="搜索任务 ID、主机 IP 或问题描述" class="keyword-input" />
          <el-select v-model="statusFilter" clearable placeholder="全部状态" class="status-select">
            <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button v-if="keyword || statusFilter" link type="primary" @click="resetFilters">清空筛选</el-button>
        </div>
        <span class="task-count">共 {{ filteredTasks.length }} 条任务</span>
      </div>

      <el-table v-loading="loading" :data="filteredTasks" row-key="id" class="task-table">
        <el-table-column prop="id" label="任务 ID" min-width="176" fixed>
          <template #default="{ row }">
            <router-link :to="`/tasks/${row.id}`" class="task-id">{{ row.id }}</router-link>
          </template>
        </el-table-column>
        <el-table-column prop="host" label="主机 IP" width="140">
          <template #default="{ row }"><code class="host-code">{{ row.host }}</code></template>
        </el-table-column>
        <el-table-column prop="description" label="问题描述" min-width="300" show-overflow-tooltip />
        <el-table-column label="当前状态" width="132" align="center">
          <template #default="{ row }">
            <el-tag :type="STATUS_META[row.status as TaskStatus].type" effect="light" class="status-tag">
              {{ STATUS_META[row.status as TaskStatus].label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="178">
          <template #default="{ row }">{{ formatDateTime(row.createdAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="112" align="center" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link :icon="View" @click="router.push(`/tasks/${row.id}`)">查看详情</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无符合条件的运维任务" :image-size="88" /></template>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" title="新增运维任务" width="520px" :close-on-click-modal="false" @closed="resetForm">
      <div class="dialog-tip">创建后将进入诊断流程，SSH 凭据与命令执行均由后端受控管理。</div>
      <el-form ref="formRef" :model="createForm" :rules="rules" label-position="top" @submit.prevent="submitTask">
        <el-form-item label="主机 IP" prop="host">
          <el-input v-model="createForm.host" placeholder="例如：10.20.8.15" />
        </el-form-item>
        <el-form-item label="SSH 账号" prop="account">
          <el-input v-model="createForm.account" placeholder="例如：ops_admin" />
        </el-form-item>
        <el-form-item label="故障描述" prop="description">
          <el-input v-model="createForm.description" type="textarea" :rows="4" maxlength="200" show-word-limit placeholder="请描述故障现象、影响范围及已知信息" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitTask">创建任务</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 24px 0 18px;
}

.page-heading h1 {
  margin: 0 0 7px;
  color: #18233a;
  font-size: 24px;
  font-weight: 600;
  letter-spacing: -0.3px;
}

.page-heading p {
  margin: 0;
  color: #7a8598;
  font-size: 13px;
}

.heading-actions,
.filters,
.table-toolbar {
  display: flex;
  align-items: center;
}

.heading-actions {
  gap: 10px;
}

.table-card {
  overflow: hidden;
}

.table-card :deep(.el-card__body) {
  padding: 0;
}

.table-toolbar {
  justify-content: space-between;
  min-height: 68px;
  padding: 14px 18px;
  border-bottom: 1px solid #e9edf3;
}

.filters {
  gap: 12px;
}

.keyword-input {
  width: 330px;
}

.status-select {
  width: 158px;
}

.task-count {
  color: #8a94a6;
  font-size: 12px;
}

.task-table {
  width: 100%;
}

.task-table :deep(.el-table__cell) {
  padding: 14px 0;
}

.task-table :deep(th.el-table__cell) {
  background: #f8f9fb;
  color: #5f6c80;
  font-size: 12px;
  font-weight: 600;
}

.task-table :deep(.el-table__row) {
  color: #4b5870;
  font-size: 13px;
}

.task-id {
  color: #315fb6;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
}

.task-id:hover {
  text-decoration: underline;
}

.host-code {
  color: #34425a;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 13px;
}

.status-tag {
  min-width: 74px;
  border: 0;
}

.dialog-tip {
  margin: -4px 0 20px;
  padding: 10px 12px;
  border-radius: 4px;
  background: #f5f7fa;
  color: #788499;
  font-size: 12px;
  line-height: 1.6;
}
</style>
