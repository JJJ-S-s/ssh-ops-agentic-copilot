import type { RiskLevel, TaskStatus } from '../types/task'

type TagType = 'primary' | 'success' | 'info' | 'warning' | 'danger'

export const STATUS_META: Record<TaskStatus, { label: string; type: TagType }> = {
  CREATED: { label: '已创建', type: 'info' },
  DIAGNOSING: { label: '诊断中', type: 'primary' },
  PLAN_READY: { label: '方案已生成', type: 'primary' },
  PENDING_APPROVAL: { label: '待审批', type: 'warning' },
  APPROVED: { label: '已审批', type: 'success' },
  EXECUTING: { label: '执行中', type: 'primary' },
  VERIFYING: { label: '验证中', type: 'warning' },
  ROLLING_BACK: { label: '回滚中', type: 'danger' },
  COMPLETED: { label: '已完成', type: 'success' },
  FAILED: { label: '失败', type: 'danger' },
  ARCHIVED: { label: '已归档', type: 'info' },
}

export const WORKFLOW_STEPS = ['诊断', '生成方案', '待审批', '执行', '验证', '回滚', '生成报告']

const STATUS_STEP: Record<TaskStatus, number> = {
  CREATED: 0,
  DIAGNOSING: 0,
  PLAN_READY: 1,
  PENDING_APPROVAL: 2,
  APPROVED: 3,
  EXECUTING: 3,
  VERIFYING: 4,
  ROLLING_BACK: 5,
  COMPLETED: 7,
  FAILED: 0,
  ARCHIVED: 7,
}

// active 表示已完成的步骤数，确保步骤严格按状态机顺序推进。
export function getWorkflowActive(status: TaskStatus, failedStep = 0): number {
  return status === 'FAILED' ? failedStep : STATUS_STEP[status]
}

export const RISK_META: Record<RiskLevel, { label: string; type: TagType }> = {
  high: { label: '高风险', type: 'danger' },
  medium: { label: '中风险', type: 'warning' },
  low: { label: '低风险', type: 'success' },
}
