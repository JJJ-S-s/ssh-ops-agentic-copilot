import type { ApprovePayload, CreateTaskPayload, TaskDetail, TaskSummary } from '../types/task'

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options?.headers },
  })

  if (!response.ok) {
    const text = await response.text()
    let message = text
    try {
      // FastAPI 错误格式：{"detail": "..."}
      const parsed = JSON.parse(text) as { detail?: string }
      message = parsed.detail || text
    } catch {
      // 非 JSON 响应时保留原始文本
    }
    throw new Error(message || `请求失败（${response.status}）`)
  }
  return response.json() as Promise<T>
}

export function getTasks(): Promise<TaskSummary[]> {
  return request<TaskSummary[]>('/api/tasks')
}

export function createTask(payload: CreateTaskPayload): Promise<TaskDetail> {
  return request<TaskDetail>('/api/tasks', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getTaskDetail(id: string): Promise<TaskDetail> {
  return request<TaskDetail>(`/api/tasks/${id}`)
}

export function approveTask(id: string, payload: ApprovePayload): Promise<TaskDetail> {
  return request<TaskDetail>(`/api/tasks/${id}/approve`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}
