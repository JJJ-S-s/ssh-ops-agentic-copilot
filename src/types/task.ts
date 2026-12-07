export type TaskStatus =
  | 'CREATED'
  | 'DIAGNOSING'
  | 'PLAN_READY'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'EXECUTING'
  | 'VERIFYING'
  | 'ROLLING_BACK'
  | 'COMPLETED'
  | 'FAILED'
  | 'ARCHIVED'

export type RiskLevel = 'high' | 'medium' | 'low'

export interface TaskSummary {
  id: string
  host: string
  description: string
  status: TaskStatus
  createdAt: string
}

export interface Diagnosis {
  conclusion: string
  causes: string[]
  evidence: string[]
}

export interface PlanStep {
  title: string
  command: string
  riskLevel: RiskLevel
  purpose: string
}

export interface ChangePlan {
  version: number
  summary: string
  steps: PlanStep[]
  verifyCommands: string[]
  rollbackCommands: string[]
}

export interface CommandLog {
  id: number
  time: string
  command: string
  stdout: string
  stderr: string
  exitCode: number | null
}

export interface AuditEvent {
  id: number
  time: string
  event: string
  operator: string
  detail: string
}

export interface OpsReport {
  title: string
  generatedAt: string
  summary: string
  content: string
}

export interface TaskDetail extends TaskSummary {
  account: string
  diagnosis?: Diagnosis
  plan?: ChangePlan
  logs: CommandLog[]
  audits: AuditEvent[]
  report?: OpsReport
  failedStep?: number
}

export interface CreateTaskPayload {
  host: string
  account: string
  description: string
}

export interface ApprovePayload {
  decision: 'approve' | 'reject'
  approver: string
  comment: string
  plan_version: number
}
