<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import { Search } from '@element-plus/icons-vue'

import { useTicketStore } from '@/stores/ticket'

const router = useRouter()
const route = useRoute()
const store = useTicketStore()
const { tickets, loading, offline, total } = storeToRefs(store)

const page = ref(1)
const pageSize = ref(20)
const status = ref('')
const durability = ref(String(route.query.durability ?? ''))
const keyword = ref('')

const STATUS_OPTIONS = [
  { value: 'pending', label: '待判定' },
  { value: 'judging', label: '判定中' },
  { value: 'auto', label: '自动处置' },
  { value: 'suggest', label: '建议处置' },
  { value: 'manual', label: '待人工审批' },
  { value: 'closed', label: '已关闭' },
]

const DURABILITY_OPTIONS = [
  { value: 'durable', label: '耐用品' },
  { value: 'non_durable', label: '非耐用品' },
  { value: 'unknown', label: '耐用品未知' },
]

const DURABILITY_TEXT: Record<string, string> = {
  durable: '是',
  non_durable: '否',
  unknown: '未知',
}

const DURABILITY_TAG: Record<string, string> = {
  durable: 'success',
  non_durable: 'info',
  unknown: 'warning',
}

const STATUS_TAG: Record<string, string> = {
  pending: 'info',
  judging: 'warning',
  auto: 'success',
  suggest: 'primary',
  manual: 'danger',
  closed: 'info',
}

const statusText = (s: string) => STATUS_OPTIONS.find((o) => o.value === s)?.label ?? s

/** 源数据是"日期"粒度（评论时间恒为 00:00），只展示到天，避免误导 */
const fmtDay = (v?: string) => (v ? v.slice(0, 10) : '—')

function load() {
  store.fetchTickets({
    page: page.value,
    pageSize: pageSize.value,
    status: status.value,
    durability: durability.value,
    search: keyword.value.trim(),
  })
}

function search() {
  page.value = 1
  load()
}

function reset() {
  status.value = ''
  durability.value = ''
  keyword.value = ''
  page.value = 1
  load()
}

onMounted(load)
</script>

<template>
  <el-card shadow="never">
    <template #header>
      <div class="head">
        <span class="title">工单队列</span>
        <el-tag v-if="offline" type="warning" size="small">演示数据（后端未连接）</el-tag>
        <span class="total">共 {{ total.toLocaleString() }} 条</span>
      </div>
    </template>

    <div class="filters">
      <el-input
        v-model="keyword"
        placeholder="工单号 / 订单号"
        clearable
        class="w-260"
        @keyup.enter="search"
      >
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
      <el-select v-model="status" placeholder="全部状态" clearable class="w-160">
        <el-option v-for="o in STATUS_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
      </el-select>
      <el-select v-model="durability" placeholder="耐用品：全部" clearable class="w-160">
        <el-option v-for="o in DURABILITY_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
      </el-select>
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="reset">重置</el-button>
    </div>

    <el-table
      v-loading="loading"
      :data="tickets"
      stripe
      highlight-current-row
      @row-click="(row: any) => router.push(`/tickets/${row.id}`)"
    >
      <el-table-column prop="ticket_no" label="工单号" width="170" show-overflow-tooltip />
      <el-table-column prop="tenant_id" label="店铺" width="110" show-overflow-tooltip />
      <el-table-column prop="platform" label="平台" width="80" />
      <el-table-column prop="country" label="国家" width="60" />
      <el-table-column prop="order_no" label="订单号" width="250" show-overflow-tooltip />
      <el-table-column prop="buyer_lang" label="语言" width="60" />
      <el-table-column label="耐用品" width="90">
        <template #default="{ row }">
          <el-tag :type="DURABILITY_TAG[row.durability] ?? 'info'" size="small">
            {{ DURABILITY_TEXT[row.durability] ?? row.durability }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="纠纷日期" width="110">
        <template #default="{ row }">{{ fmtDay(row.opened_at) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="STATUS_TAG[row.status] ?? 'info'" size="small">
            {{ statusText(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
    </el-table>

    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :total="total"
        :page-sizes="[20, 50, 100]"
        layout="total, sizes, prev, pager, next, jumper"
        background
        @current-change="load"
        @size-change="search"
      />
    </div>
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
.total {
  margin-left: auto;
  color: #6b7280;
  font-size: 13px;
}
.filters {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}
.w-260 {
  width: 260px;
}
.w-160 {
  width: 160px;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
