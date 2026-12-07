<script setup lang="ts">
import { computed } from 'vue'
import { getWorkflowActive, WORKFLOW_STEPS } from '../constants/task'
import type { TaskStatus } from '../types/task'

const props = withDefaults(defineProps<{
  status: TaskStatus
  failedStep?: number
}>(), { failedStep: 0 })

const active = computed(() => getWorkflowActive(props.status, props.failedStep))
const processStatus = computed<'process' | 'error'>(() => props.status === 'FAILED' ? 'error' : 'process')
const currentLabel = computed(() => {
  if (props.status === 'FAILED') return `${WORKFLOW_STEPS[props.failedStep] || '流程'}失败`
  if (props.status === 'COMPLETED' || props.status === 'ARCHIVED') return '全部流程已完成'
  return WORKFLOW_STEPS[Math.min(active.value, WORKFLOW_STEPS.length - 1)]
})
</script>

<template>
  <div class="workflow">
    <div class="workflow-summary">
      <div>
        <span class="summary-label">当前环节</span>
        <strong :class="{ 'is-error': status === 'FAILED' }">{{ currentLabel }}</strong>
      </div>
      <span class="step-count">{{ Math.min(active + 1, 7) }} / 7</span>
    </div>

    <el-steps
      :active="active"
      :process-status="processStatus"
      finish-status="success"
      align-center
      class="workflow-steps"
    >
      <el-step v-for="step in WORKFLOW_STEPS" :key="step" :title="step" />
    </el-steps>

    <div class="workflow-note">流程由状态机顺序管控，不可跳步；异常时仅允许进入受控回滚或终止。</div>
  </div>
</template>

<style scoped>
.workflow-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 25px;
}

.workflow-summary > div {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.summary-label {
  color: #8a94a6;
  font-size: 12px;
}

.workflow-summary strong {
  color: #315fb6;
  font-size: 17px;
}

.workflow-summary strong.is-error {
  color: #d34a4a;
}

.step-count {
  padding: 4px 9px;
  border-radius: 4px;
  background: #f0f4fa;
  color: #63718a;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.workflow-note {
  margin-top: 23px;
  padding-top: 14px;
  border-top: 1px dashed #e2e7ef;
  color: #8a94a6;
  font-size: 12px;
  line-height: 1.7;
}

.workflow-steps {
  width: 100%;
}

.workflow-steps :deep(.el-step__icon) {
  width: 22px;
  height: 22px;
  font-size: 11px;
}

.workflow-steps :deep(.el-step__line) {
  top: 11px;
}

.workflow-steps :deep(.el-step__title) {
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.35;
  white-space: nowrap;
}

.workflow-steps :deep(.el-step__title.is-process) {
  font-weight: 600;
}

.workflow-steps :deep(.el-step__head) {
  padding: 0;
}
</style>
