<script setup lang="ts">
import { Lock, Monitor } from '@element-plus/icons-vue'
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="header-inner">
        <router-link to="/" class="brand">
          <span class="brand-mark"><el-icon><Monitor /></el-icon></span>
          <span>
            <strong>SSH 运维 Agentic Copilot</strong>
            <small>智能诊断 · 受控变更 · 全链路审计</small>
          </span>
        </router-link>
        <div class="header-meta">
          <span class="secure-label"><el-icon><Lock /></el-icon>命令受控执行</span>
          <el-divider direction="vertical" />
          <span class="environment">运维控制台</span>
        </div>
      </div>
    </header>

    <main class="app-main">
      <el-alert class="security-alert" type="warning" :closable="false" show-icon>
        <template #title>
          安全提示：禁止直接执行高危命令，本系统所有命令均经过受控校验，关键变更须审批后执行。
        </template>
      </el-alert>
      <router-view />
    </main>

    <footer class="app-footer">SSH Agentic Copilot · 状态机驱动 · 操作全程留痕</footer>
  </div>
</template>
