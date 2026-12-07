<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft, Download, Refresh, View } from '@element-plus/icons-vue'
import { approveTask, getTaskDetail } from '../api/tasks'
import ReportPreviewDialog from '../components/ReportPreviewDialog.vue'
import WorkflowSteps from '../components/WorkflowSteps.vue'
import { RISK_META, STATUS_META } from '../constants/task'
import type { ApprovePayload, TaskDetail, TaskStatus } from '../types/task'
import { downloadMarkdown, formatDateTime } from '../utils'

const route = useRoute()
const router = useRouter()
const detail = ref<TaskDetail>()
const loading = ref(true)
const refreshing = ref(false)
const loadError = ref('')
const reportVisible = ref(false)
const logWindow = ref<HTMLElement>()
const actionLoading = ref<ApprovePayload['decision'] | ''>('')
const approval = reactive({ approver: '', comment: '' })
const taskId = computed(() => String(route.params.id))
let requestSequence = 0
let pollingTimer: number | undefined

const latestAudits = computed(() => [...(detail.value?.audits || [])].reverse())
const hasHighRisk = computed(() => detail.value?.plan?.steps.some((step) => step.riskLevel === 'high') ?? false)
const isActive = computed(() => ['DIAGNOSING', 'EXECUTING', 'VERIFYING', 'ROLLING_BACK'].includes(detail.value?.status || ''))
const currentStepName = computed(() => {
  if (!detail.value?.plan) return ''
  return `变更方案 v${detail.value.plan.version}`
})

function formatLogTime(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleTimeString('zh-CN', { hour12: false })
}

function scrollLogsToBottom() {
  nextTick(() => {
    if (logWindow.value) logWindow.value.scrollTop = logWindow.value.scrollHeight
  })
}

async function loadTask(silent = false) {
  const id = taskId.value
  const sequence = ++requestSequence
  if (!silent) loading.value = true
  refreshing.value = true
  loadError.value = ''

  try {
    const data = await getTaskDetail(id)
    if (sequence !== requestSequence || id !== taskId.value) return
    const previousLogCount = detail.value?.logs.length || 0
    detail.value = data
    if (data.logs.length !== previousLogCount) scrollLogsToBottom()
  } catch (error) {
    const message = error instanceof Error ? error.message : '任务详情加载失败'
    loadError.value = message
    if (!silent) ElMessage.error(message)
  } finally {
    if (sequence === requestSequence) {
      loading.value = false
      refreshing.value = false
    }
  }
}

async function submitApproval(decision: ApprovePayload['decision']) {
  if (!detail.value?.plan || detail.value.status !== 'PENDING_APPROVAL') return
  if (!approval.approver.trim()) {
    ElMessage.warning('请填写审批人')
    return
  }
  if (decision === 'reject' && !approval.comment.trim()) {
    ElMessage.warning('驳回时必须填写审批意见')
    return
  }

  const approved = decision === 'approve'
  const message = approved
    ? `确认按${currentStepName.value}执行？${hasHighRisk.value ? '方案包含高风险命令，所有操作仅可由受控执行器运行。' : ''}`
    : '驳回后任务将终止并标记为失败，确认驳回该变更方案？'

  try {
    await ElMessageBox.confirm(message, approved ? '确认审批通过' : '确认驳回', {
      type: 'warning',
      confirmButtonText: approved ? '通过审批' : '确认驳回',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }

  requestSequence++
  actionLoading.value = decision
  try {
    const updated = await approveTask(taskId.value, {
      decision,
      approver: approval.approver.trim(),
      comment: approval.comment.trim(),
      plan_version: detail.value.plan.version,
    })
    detail.value = updated
    approval.comment = ''
    ElMessage.success(approved ? '审批通过，任务将进入受控执行流程' : '方案已驳回，任务已终止')
    scrollLogsToBottom()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '审批操作失败')
  } finally {
    actionLoading.value = ''
    refreshing.value = false
  }
}

function saveReport() {
  if (!detail.value?.report) return
  downloadMarkdown(`${detail.value.id}-运维报告`, detail.value.report.content)
  ElMessage.success('Markdown 报告已下载')
}

watch(taskId, () => loadTask(), { immediate: true })

onMounted(() => {
  pollingTimer = window.setInterval(() => loadTask(true), 3000)
  scrollLogsToBottom()
})

onBeforeUnmount(() => {
  if (pollingTimer) window.clearInterval(pollingTimer)
  requestSequence++
})
</script>

<template>
  <section class="detail-page">
    <div class="detail-nav">
      <el-button link :icon="ArrowLeft" @click="router.push('/')">返回任务列表</el-button>
      <el-button :icon="Refresh" :loading="refreshing && !loading" @click="loadTask()">刷新详情</el-button>
    </div>

    <el-skeleton v-if="loading && !detail" :rows="8" animated class="detail-skeleton" />

    <el-result v-else-if="loadError && !detail" icon="error" title="无法加载任务详情" :sub-title="loadError">
      <template #extra>
        <el-button type="primary" @click="loadTask()">重新加载</el-button>
        <el-button @click="router.push('/')">返回列表</el-button>
      </template>
    </el-result>

    <template v-else-if="detail">
      <el-card shadow="never" class="task-overview">
        <div class="overview-main">
          <div class="overview-title">
            <h1>{{ detail.id }}</h1>
            <el-tag :type="STATUS_META[detail.status].type" effect="light" size="large">{{ STATUS_META[detail.status].label }}</el-tag>
          </div>
          <p>{{ detail.description }}</p>
        </div>
        <div class="overview-meta">
          <div><span>目标主机</span><code>{{ detail.host }}</code></div>
          <div><span>SSH 账号</span><strong>{{ detail.account }}</strong></div>
          <div><span>创建时间</span><strong>{{ formatDateTime(detail.createdAt) }}</strong></div>
        </div>
      </el-card>

      <div class="detail-layout">
        <aside class="left-column">
          <el-card shadow="never" class="content-card workflow-card">
            <template #header>
              <div class="card-header"><h2>状态流转</h2><span>状态机管控</span></div>
            </template>
            <WorkflowSteps :status="detail.status" :failed-step="detail.failedStep" />
          </el-card>

          <el-card shadow="never" class="content-card log-card">
            <template #header>
              <div class="card-header">
                <h2>实时命令日志</h2>
                <span class="live-status" :class="{ active: isActive }"><i></i>{{ isActive ? '流式刷新中' : '3 秒自动刷新' }}</span>
              </div>
            </template>
            <div ref="logWindow" class="log-window" aria-live="polite">
              <div v-for="entry in detail.logs" :key="entry.id" class="log-entry">
                <div class="log-meta">
                  <time>{{ formatLogTime(entry.time) }}</time>
                  <span v-if="entry.exitCode === null" class="exit-code running">运行中</span>
                  <span v-else class="exit-code" :class="entry.exitCode === 0 ? 'success' : 'error'">exit_code: {{ entry.exitCode }}</span>
                </div>
                <div class="log-command"><span>$</span>{{ entry.command }}</div>
                <pre v-if="entry.stdout" class="log-stdout">{{ entry.stdout }}</pre>
                <pre v-if="entry.stderr" class="log-stderr">{{ entry.stderr }}</pre>
              </div>
              <el-empty v-if="!detail.logs.length && !isActive" description="暂无命令执行日志" :image-size="72" />
              <div v-if="isActive" class="stream-waiting"><span class="terminal-cursor"></span>等待受控执行器输出</div>
            </div>
            <div class="log-footer">命令、stdout、stderr 与 exit_code 均由后端返回</div>
          </el-card>
        </aside>

        <div class="right-column">
          <el-card shadow="never" class="content-card">
            <template #header>
              <div class="card-header"><h2>诊断结果</h2><span>诊断 Agent</span></div>
            </template>
            <template v-if="detail.diagnosis">
              <div class="diagnosis-conclusion">
                <span>故障结论</span>
                <p>{{ detail.diagnosis.conclusion }}</p>
              </div>
              <div class="info-section">
                <h3>可能原因</h3>
                <ol class="cause-list">
                  <li v-for="cause in detail.diagnosis.causes" :key="cause">{{ cause }}</li>
                </ol>
              </div>
              <div class="info-section">
                <h3>诊断证据</h3>
                <div class="evidence-list">
                  <div v-for="item in detail.diagnosis.evidence" :key="item" class="evidence-item">{{ item }}</div>
                </div>
              </div>
            </template>
            <el-empty v-else description="诊断结果尚未生成" :image-size="70" />
          </el-card>

          <el-card shadow="never" class="content-card plan-card">
            <template #header>
              <div class="card-header">
                <h2>变更方案</h2>
                <el-tag v-if="detail.plan" effect="plain" type="info">版本 v{{ detail.plan.version }}</el-tag>
              </div>
            </template>
            <template v-if="detail.plan">
              <p class="plan-summary">{{ detail.plan.summary }}</p>
              <el-alert v-if="hasHighRisk" class="risk-alert" type="error" :closable="false" show-icon title="方案包含高风险命令，须经审批后由受控执行器运行，禁止绕过校验直接执行。" />

              <div class="plan-steps">
                <div v-for="(step, index) in detail.plan.steps" :key="`${index}-${step.command}`" class="plan-step" :class="`risk-${step.riskLevel}`">
                  <div class="step-heading">
                    <span class="step-index">{{ index + 1 }}</span>
                    <div class="step-title"><strong>{{ step.title }}</strong><p>{{ step.purpose }}</p></div>
                    <el-tag :type="RISK_META[step.riskLevel].type" effect="light" size="small">{{ RISK_META[step.riskLevel].label }}</el-tag>
                  </div>
                  <div class="command-block"><span>$</span><code>{{ step.command }}</code></div>
                </div>
              </div>

              <div class="command-groups">
                <div class="command-group verify-group">
                  <h3>验证命令</h3>
                  <div v-for="command in detail.plan.verifyCommands" :key="command" class="light-command"><span>$</span><code>{{ command }}</code></div>
                </div>
                <div class="command-group rollback-group">
                  <h3>回滚命令</h3>
                  <div v-for="command in detail.plan.rollbackCommands" :key="command" class="light-command"><span>$</span><code>{{ command }}</code></div>
                </div>
              </div>
            </template>
            <el-empty v-else description="变更方案尚未生成" :image-size="70" />
          </el-card>

          <el-card v-if="detail.status === 'PENDING_APPROVAL'" shadow="never" class="content-card approval-card">
            <template #header>
              <div class="card-header"><h2>变更审批</h2><el-tag type="warning" effect="light">等待处理</el-tag></div>
            </template>
            <div class="approval-notice">请核对诊断证据、命令风险与回滚方案。审批绑定当前方案版本，方案变化后需重新审批。</div>
            <el-form label-position="top" @submit.prevent>
              <el-form-item label="审批人" required>
                <el-input v-model="approval.approver" placeholder="请输入审批人姓名" />
              </el-form-item>
              <el-form-item label="审批意见">
                <el-input v-model="approval.comment" type="textarea" :rows="3" maxlength="200" show-word-limit placeholder="填写审批意见；驳回时必填" />
              </el-form-item>
            </el-form>
            <div class="approval-actions">
              <el-button type="danger" plain :loading="actionLoading === 'reject'" :disabled="actionLoading === 'approve'" @click="submitApproval('reject')">驳回方案</el-button>
              <el-button type="primary" :loading="actionLoading === 'approve'" :disabled="actionLoading === 'reject'" @click="submitApproval('approve')">通过审批</el-button>
            </div>
          </el-card>

          <el-card shadow="never" class="content-card audit-card">
            <template #header>
              <div class="card-header"><h2>审计事件流水</h2><span>共 {{ detail.audits.length }} 条记录</span></div>
            </template>
            <el-table :data="latestAudits" max-height="340" size="small">
              <el-table-column label="时间" width="164">
                <template #default="{ row }">{{ formatDateTime(row.time) }}</template>
              </el-table-column>
              <el-table-column prop="event" label="事件" width="94">
                <template #default="{ row }"><span class="audit-event">{{ row.event }}</span></template>
              </el-table-column>
              <el-table-column prop="operator" label="操作方" width="100" show-overflow-tooltip />
              <el-table-column prop="detail" label="事件详情" min-width="240" show-overflow-tooltip />
              <template #empty><el-empty description="暂无审计事件" :image-size="64" /></template>
            </el-table>
          </el-card>

          <el-card v-if="detail.report" shadow="never" class="content-card report-card">
            <template #header>
              <div class="card-header"><h2>运维报告</h2><el-tag type="success" effect="light">已生成</el-tag></div>
            </template>
            <div class="report-summary">
              <div>
                <h3>{{ detail.report.title }}</h3>
                <p>{{ detail.report.summary }}</p>
                <span>生成时间：{{ formatDateTime(detail.report.generatedAt) }}</span>
              </div>
              <div class="report-actions">
                <el-button :icon="View" @click="reportVisible = true">预览报告</el-button>
                <el-button type="primary" :icon="Download" @click="saveReport">下载报告</el-button>
              </div>
            </div>
          </el-card>
        </div>
      </div>

      <ReportPreviewDialog v-model="reportVisible" :task-id="detail.id" :report="detail.report" />
    </template>
  </section>
</template>

<style scoped>
.detail-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 15px 0;
}

.detail-skeleton {
  padding: 28px;
  border: 1px solid #e5eaf0;
  border-radius: 8px;
  background: #fff;
}

.task-overview {
  margin-bottom: 16px;
}

.task-overview :deep(.el-card__body) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 28px;
  padding: 20px 22px;
}

.overview-main {
  min-width: 0;
  flex: 1;
}

.overview-title {
  display: flex;
  align-items: center;
  gap: 12px;
}

.overview-title h1 {
  margin: 0;
  color: #1a263c;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 20px;
  font-weight: 600;
}

.overview-main > p {
  margin: 9px 0 0;
  color: #5c6a80;
  font-size: 13px;
  line-height: 1.6;
}

.overview-meta {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.overview-meta > div {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 128px;
  padding: 0 22px;
  border-left: 1px solid #e8ecf2;
}

.overview-meta span {
  color: #929bad;
  font-size: 11px;
}

.overview-meta strong,
.overview-meta code {
  color: #344159;
  font-size: 12px;
  font-weight: 500;
}

.overview-meta code {
  font-family: 'SFMono-Regular', Consolas, monospace;
}

.detail-layout {
  display: grid;
  grid-template-columns: minmax(390px, 0.88fr) minmax(0, 1.72fr);
  gap: 16px;
  align-items: start;
}

.left-column,
.right-column {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 16px;
}

.left-column {
  position: sticky;
  top: 16px;
}

.content-card {
  width: 100%;
}

.content-card :deep(.el-card__header) {
  padding: 15px 18px;
  border-bottom-color: #e9edf2;
  background: #fbfcfd;
}

.content-card :deep(.el-card__body) {
  padding: 18px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.card-header h2 {
  margin: 0;
  color: #27344b;
  font-size: 15px;
  font-weight: 600;
}

.card-header > span:not(.live-status) {
  color: #8c96a8;
  font-size: 11px;
}

.log-card :deep(.el-card__body) {
  padding: 0;
}

.live-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #8993a5;
  font-size: 11px;
}

.live-status i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #a6afbd;
}

.live-status.active {
  color: #3c9a6c;
}

.live-status.active i {
  background: #42a875;
  box-shadow: 0 0 0 3px rgb(66 168 117 / 12%);
}

.log-window {
  box-sizing: border-box;
  height: 410px;
  padding: 16px;
  overflow-y: auto;
  background: #111827;
  color: #d4dbea;
  scrollbar-color: #3b465a #111827;
  scrollbar-width: thin;
}

.log-entry {
  padding: 0 0 15px;
  margin-bottom: 15px;
  border-bottom: 1px solid #263042;
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', monospace;
  font-size: 11px;
  line-height: 1.65;
}

.log-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 7px;
  color: #6f7e96;
  font-size: 10px;
}

.exit-code {
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 9px;
}

.exit-code.success {
  background: rgb(52 168 112 / 12%);
  color: #66c796;
}

.exit-code.error {
  background: rgb(239 91 91 / 14%);
  color: #ff8989;
}

.exit-code.running {
  background: rgb(234 179 8 / 12%);
  color: #eac95f;
}

.log-command {
  display: flex;
  gap: 8px;
  color: #e3e9f4;
  word-break: break-all;
}

.log-command > span,
.command-block > span,
.light-command > span {
  color: #6ea8fe;
  user-select: none;
}

.log-stdout,
.log-stderr {
  margin: 7px 0 0;
  font: inherit;
  white-space: pre-wrap;
  word-break: break-word;
}

.log-stdout {
  color: #9caec6;
}

.log-stderr {
  color: #ff8d8d;
}

.stream-waiting {
  display: flex;
  align-items: center;
  gap: 7px;
  color: #728199;
  font-family: Consolas, monospace;
  font-size: 10px;
}

.terminal-cursor {
  width: 6px;
  height: 12px;
  background: #79a9e9;
  animation: blink 1.1s step-end infinite;
}

@keyframes blink {
  50% { opacity: 0; }
}

.log-window :deep(.el-empty__description) {
  color: #77859b;
}

.log-footer {
  padding: 9px 14px;
  background: #f8f9fb;
  color: #939cac;
  font-size: 10px;
  text-align: center;
}

.diagnosis-conclusion {
  padding: 13px 15px;
  border-left: 3px solid #4b78cb;
  border-radius: 0 5px 5px 0;
  background: #f5f8fd;
}

.diagnosis-conclusion span,
.info-section h3,
.command-group h3 {
  color: #7a8699;
  font-size: 11px;
  font-weight: 600;
}

.diagnosis-conclusion p {
  margin: 7px 0 0;
  color: #2f3d54;
  font-size: 13px;
  line-height: 1.8;
}

.info-section {
  margin-top: 18px;
}

.info-section h3,
.command-group h3 {
  margin: 0 0 10px;
  color: #4c5a70;
  font-size: 12px;
}

.cause-list {
  margin: 0;
  padding-left: 20px;
  color: #5e6b7e;
  font-size: 12px;
  line-height: 1.9;
}

.cause-list li::marker {
  color: #6683b3;
  font-weight: 600;
}

.evidence-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.evidence-item {
  padding: 9px 11px;
  border: 1px solid #e8ecf2;
  border-radius: 4px;
  background: #fafbfc;
  color: #657188;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 11px;
  line-height: 1.6;
  word-break: break-word;
}

.plan-summary {
  margin: 0 0 14px;
  color: #59667a;
  font-size: 12px;
  line-height: 1.8;
}

.risk-alert {
  margin-bottom: 15px;
}

.risk-alert :deep(.el-alert__title) {
  font-size: 11px;
  line-height: 1.6;
}

.plan-steps {
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.plan-step {
  padding: 13px;
  border: 1px solid #e6eaf0;
  border-left: 3px solid #67a67f;
  border-radius: 5px;
  background: #fff;
}

.plan-step.risk-medium {
  border-left-color: #df9b45;
}

.plan-step.risk-high {
  border-left-color: #d85757;
  background: #fffafa;
}

.step-heading {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.step-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  flex: 0 0 22px;
  border-radius: 50%;
  background: #edf1f7;
  color: #647188;
  font-size: 11px;
}

.step-title {
  min-width: 0;
  flex: 1;
}

.step-title strong {
  color: #354259;
  font-size: 12px;
  font-weight: 600;
}

.step-title p {
  margin: 4px 0 0;
  color: #8a94a5;
  font-size: 11px;
  line-height: 1.6;
}

.command-block {
  display: flex;
  gap: 8px;
  margin-top: 11px;
  padding: 10px 12px;
  overflow-x: auto;
  border-radius: 4px;
  background: #182234;
  color: #d9e2f1;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 11px;
  line-height: 1.65;
}

.command-block code {
  white-space: pre-wrap;
  word-break: break-all;
}

.command-groups {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 17px;
}

.command-group {
  min-width: 0;
  padding: 12px;
  border: 1px solid #e6eaf0;
  border-radius: 5px;
  background: #fafbfc;
}

.rollback-group {
  background: #fffafa;
  border-color: #f1e3e3;
}

.light-command {
  display: flex;
  gap: 7px;
  padding: 6px 0;
  color: #536278;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 10px;
  line-height: 1.6;
}

.light-command code {
  white-space: pre-wrap;
  word-break: break-all;
}

.approval-card {
  border-color: #e8cf9c;
}

.approval-card :deep(.el-card__header) {
  background: #fffaf0;
}

.approval-notice {
  margin-bottom: 16px;
  padding: 10px 12px;
  border-radius: 4px;
  background: #fff8e9;
  color: #8c6a31;
  font-size: 11px;
  line-height: 1.7;
}

.approval-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.audit-card :deep(.el-card__body) {
  padding: 0;
}

.audit-card :deep(th.el-table__cell) {
  background: #fafbfc;
  color: #6b778b;
  font-size: 11px;
}

.audit-card :deep(.el-table__cell) {
  padding: 10px 0;
  color: #667389;
  font-size: 11px;
}

.audit-event {
  color: #3f5f91;
  font-weight: 500;
}

.report-card {
  border-color: #cfe3d6;
}

.report-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
}

.report-summary h3 {
  margin: 0 0 7px;
  color: #2d3b50;
  font-size: 14px;
}

.report-summary p {
  margin: 0 0 7px;
  color: #5d6a7e;
  font-size: 12px;
  line-height: 1.7;
}

.report-summary span {
  color: #939cac;
  font-size: 11px;
}

.report-actions {
  display: flex;
  flex-shrink: 0;
  gap: 8px;
}

@media (max-width: 1180px) {
  .detail-layout {
    grid-template-columns: 360px minmax(0, 1fr);
  }

  .overview-meta > div {
    min-width: 110px;
    padding: 0 14px;
  }

  .command-groups {
    grid-template-columns: 1fr;
  }
}
</style>
