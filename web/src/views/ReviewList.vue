<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import http from '@/api/http'

interface ReviewRow {
  id: number
  ticket: number
  ticket_no: string
  reason_label: string
  status: string
  status_label: string
  decision_label?: string
  note?: string
  created_at: string
}

const router = useRouter()
const rows = ref<ReviewRow[]>([])
const loading = ref(false)
const onlyPending = ref(true)

const pendingCount = computed(() => rows.value.filter((r) => r.status !== 'done').length)

const STATUS_TAG: Record<string, string> = {
  pending: 'warning',
  in_progress: 'primary',
  done: 'success',
}

const fmtRelative = (v?: string) => {
  if (!v) return '—'
  const diffMin = Math.floor((Date.now() - new Date(v).getTime()) / 60000)
  if (diffMin < 1) return '刚刚'
  if (diffMin < 60) return `${diffMin} 分钟前`
  const hours = Math.floor(diffMin / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} 天前`
  return v.slice(0, 10)
}

async function load() {
  loading.value = true
  try {
    const params = onlyPending.value ? { status: 'pending' } : {}
    const { data } = await http.get('/api/reviews/', { params })
    rows.value = data.results ?? []
  } catch {
    rows.value = []
    ElMessage.error('复核队列加载失败，请确认后端已启动')
  } finally {
    loading.value = false
  }
}

async function claim(row: ReviewRow) {
  try {
    await http.post(`/api/reviews/${row.id}/claim/`)
    ElMessage.success('已领取')
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail ?? '领取失败')
  }
}

async function decide(row: ReviewRow, decision: 'approved' | 'rejected') {
  let note = ''
  try {
    const result = await ElMessageBox.prompt('复核备注（可选）', decision === 'approved' ? '同意判定' : '驳回判定', {
      inputPlaceholder: '例如：证据齐全，同意退款',
      confirmButtonText: '提交',
      cancelButtonText: '取消',
    })
    note = result.value ?? ''
  } catch {
    return
  }
  try {
    await http.post(`/api/reviews/${row.id}/decide/`, { decision, note })
    ElMessage.success('已提交复核结论')
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail ?? '提交失败')
  }
}

onMounted(load)
</script>

<template>
  <el-card shadow="never">
    <template #header>
      <div class="head">
        <span class="title">人工复核队列</span>
        <el-tag size="small" type="warning">待处理 {{ pendingCount }}</el-tag>
        <span class="spacer" />
        <el-switch v-model="onlyPending" active-text="只看待复核" @change="load" />
        <el-button size="small" @click="load">刷新</el-button>
      </div>
    </template>

    <el-table v-loading="loading" :data="rows" stripe>
      <el-table-column label="工单号" width="320" show-overflow-tooltip>
        <template #default="{ row }">
          <el-link type="primary" @click="router.push(`/tickets/${row.ticket}`)">{{ row.ticket_no }}</el-link>
        </template>
      </el-table-column>
      <el-table-column prop="reason_label" label="转人工原因" width="140" />
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="STATUS_TAG[row.status] ?? 'info'" size="small">{{ row.status_label }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="创建" width="130">
        <template #default="{ row }">{{ fmtRelative(row.created_at) }}</template>
      </el-table-column>
      <el-table-column prop="note" label="复核备注" show-overflow-tooltip />
      <el-table-column label="操作" width="260" fixed="right">
        <template #default="{ row }">
          <el-space v-if="row.status !== 'done'">
            <el-button v-if="row.status === 'pending'" size="small" @click="claim(row)">领取</el-button>
            <el-button size="small" type="success" @click="decide(row, 'approved')">同意</el-button>
            <el-button size="small" type="danger" @click="decide(row, 'rejected')">驳回</el-button>
          </el-space>
          <el-tag v-else size="small" type="info">{{ row.decision_label || '已完成' }}</el-tag>
        </template>
      </el-table-column>
    </el-table>

    <el-empty v-if="!loading && !rows.length" description="当前没有待复核任务" :image-size="80" />
  </el-card>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.title {
  font-weight: 600;
}
.spacer {
  margin-left: auto;
}
</style>
