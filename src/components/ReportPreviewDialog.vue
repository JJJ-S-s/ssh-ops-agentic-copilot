<script setup lang="ts">
import { computed } from 'vue'
import { ElMessage } from 'element-plus'
import { CopyDocument, Download } from '@element-plus/icons-vue'
import type { OpsReport } from '../types/task'
import { downloadMarkdown, formatDateTime } from '../utils'

const props = defineProps<{
  modelValue: boolean
  taskId: string
  report?: OpsReport
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

async function copyReport() {
  if (!props.report) return
  try {
    await navigator.clipboard.writeText(props.report.content)
    ElMessage.success('报告内容已复制')
  } catch {
    ElMessage.error('复制失败，请手动选择报告文本复制')
  }
}

function saveReport() {
  if (!props.report) return
  downloadMarkdown(`${props.taskId}-运维报告`, props.report.content)
  ElMessage.success('Markdown 报告已下载')
}
</script>

<template>
  <el-dialog v-model="visible" width="780px" top="5vh" :close-on-click-modal="false" class="report-dialog">
    <template #header>
      <div class="report-dialog-title">
        <strong>{{ report?.title || '运维报告预览' }}</strong>
        <span v-if="report">生成于 {{ formatDateTime(report.generatedAt) }}</span>
      </div>
    </template>

    <div v-if="report" class="report-content">
      <div class="report-meta">
        <span>任务 ID：{{ taskId }}</span>
        <el-tag type="success" effect="light">Markdown</el-tag>
      </div>
      <pre class="report-markdown">{{ report.content }}</pre>
    </div>
    <el-empty v-else description="暂无可预览的报告" />

    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <el-button :icon="CopyDocument" :disabled="!report" @click="copyReport">复制文本</el-button>
      <el-button type="primary" :icon="Download" :disabled="!report" @click="saveReport">下载 Markdown</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.report-dialog-title {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding-right: 24px;
}

.report-dialog-title strong {
  color: #18233a;
  font-size: 17px;
}

.report-dialog-title span {
  color: #8a94a6;
  font-size: 12px;
  font-weight: 400;
}

.report-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
  color: #667085;
  font-size: 13px;
}

.report-markdown {
  box-sizing: border-box;
  max-height: 62vh;
  margin: 0;
  padding: 24px 28px;
  overflow: auto;
  border: 1px solid #e6eaf0;
  border-radius: 6px;
  background: #fafbfc;
  color: #26344d;
  font-family: 'Segoe UI', 'Microsoft YaHei', sans-serif;
  font-size: 14px;
  line-height: 1.85;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
