import { createRouter, createWebHistory } from 'vue-router'
import TaskListView from '../views/TaskListView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'task-list',
      component: TaskListView,
      meta: { title: '运维任务' },
    },
    {
      path: '/tasks/:id',
      name: 'task-detail',
      component: () => import('../views/TaskDetailView.vue'),
      meta: { title: '任务详情' },
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  document.title = `${to.meta.title || '运维任务'} · SSH Agentic Copilot`
})

export default router
