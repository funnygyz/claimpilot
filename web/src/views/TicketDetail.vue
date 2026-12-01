<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import http from '@/api/http'

const props = defineProps<{ id: string }>()
const router = useRouter()

const loading = ref(false)
const judging = ref(false)
const detail = ref<any>(null)
/** notfound = 工单不存在；offline = 后端/网络异常。两者都不能用假数据糊弄 */
const error = ref<'' | 'notfound' | 'offline'>('')

const STATUS_TEXT: Record<string, string> = {
  pending: '待判定',
  judging: '判定中',
  auto: '自动处置',
  suggest: '建议处置',
  manual: '待人工审批',
  closed: '已关闭',
}

const LIABILITY_TEXT: Record<string, string> = {
  seller: '卖家责任',
  buyer: '买家责任',
  carrier: '物流责任',
  platform: '平台责任',
  unknown: '信息不足',
}

const VERDICT_STATUS_TEXT: Record<string, string> = {
  eligible: '符合退款',
  ineligible: '不符合',
  unknown: '信息不足',
}

const RISK_TEXT: Record<string, string> = { low: '低', medium: '中', high: '高' }
const ROUTE_TEXT: Record<string, string> = { auto: '自动', suggest: '建议', manual: '强制人工' }

const fmtDay = (v?: string) => (v ? v.slice(0, 10) : '—')
const fmtTime = (v?: string) => (v ? v.slice(0, 16).replace('T', ' ') : '—')

const breakdown = computed<any>(() => detail.value?.verdict?.calc_breakdown ?? null)
const citations = computed<any[]>(() => detail.value?.verdict?.citations ?? [])
const actions = computed<string[]>(() => detail.value?.verdict?.actions ?? [])
const advice = computed<string[]>(() => detail.value?.verdict?.advice ?? [])

/** 金额计算式：按引擎返回的 breakdown 字段拼，不再用占位键 */
const formula = computed<string>(() => {
  const b = breakdown.value
  if (!b) return ''
  const discount = Number(b.gross_total ?? 0) - Number(b.cash_paid ?? 0)
  if (b.mode === 'full') {
    return `货值 ${b.goods} + 运费 ${b.freight} − 优惠 ${discount.toFixed(2)} = 应退 ${b.fair_share}`
  }
  return `货值 ${b.goods} + 运费 ${b.freight} × 实付比例 = 应退 ${b.fair_share}（已退 ${b.already}）`
})

async function reload() {
  loading.value = true
  try {
    const { data } = await http.get(`/api/tickets/${props.id}/`)
    detail.value = data
    error.value = ''
  } catch (e: any) {
    error.value = e?.response?.status === 404 ? 'notfound' : 'offline'
  } finally {
    loading.value = false
  }
}

async function runJudge() {
  judging.value = true
  try {
    // 判定要串检索 + 两处 LLM，20s 默认超时不够
    await http.post(`/api/tickets/${props.id}/judge/`, { assume: {} }, { timeout: 120000 })
    ElMessage.success('判定完成')
    await reload()
  } catch (e: any) {
    ElMessage.error(
      e?.response?.status === 503 ? 'AI 服务不可用，请确认 ai-service 已启动' : '判定失败，请稍后重试',
    )
  } finally {
    judging.value = false
  }
}

onMounted(reload)
</script>

<template>
  <div v-loading="loading">
    <el-page-header content="工单详情" @back="router.push('/tickets')">
      <template #extra>
        <el-button type="primary" :loading="judging" @click="runJudge">运行判定</el-button>
      </template>
    </el-page-header>

    <el-empty v-if="error === 'notfound'" description="工单不存在（可能已被删除或 ID 有误）">
      <el-button @click="router.push('/tickets')">返回队列</el-button>
    </el-empty>

    <el-alert
      v-else-if="error === 'offline'"
      type="error"
      :closable="false"
      title="无法连接后端"
      description="请确认 Django 服务已启动（127.0.0.1:8000）。"
      class="block"
    />

    <template v-else-if="detail">
      <el-card shadow="never" class="block">
        <el-descriptions :column="3" border>
          <el-descriptions-item label="工单号">{{ detail.ticket_no }}</el-descriptions-item>
          <el-descriptions-item label="平台">{{ detail.platform }}</el-descriptions-item>
          <el-descriptions-item label="国家">{{ detail.country }}</el-descriptions-item>
          <el-descriptions-item label="订单号">{{ detail.order_no }}</el-descriptions-item>
          <el-descriptions-item label="买家语言">{{ detail.buyer_lang }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag size="small">{{ STATUS_TEXT[detail.status] ?? detail.status }}</el-tag>
          </el-descriptions-item>
        </el-descriptions>

        <div class="section">
          <div class="label">
            买家留言（不可信输入）
            <el-tag
              v-if="detail.buyer_message_source === 'synthetic'"
              size="small"
              type="warning"
              effect="plain"
            >
              示例留言（合成）
            </el-tag>
            <el-tag
              v-else-if="detail.buyer_message_source === 'real'"
              size="small"
              type="info"
              effect="plain"
            >
              真实评论
            </el-tag>
          </div>
          <div class="message">{{ detail.buyer_message || '（无）' }}</div>
        </div>
      </el-card>

      <el-row :gutter="16">
        <el-col :span="10">
          <el-card shadow="never" class="block">
            <template #header>订单时间线</template>
            <el-timeline v-if="detail.timeline?.length">
              <el-timeline-item
                v-for="(ev, i) in detail.timeline"
                :key="i"
                :timestamp="fmtTime(ev.occurred_at)"
              >
                {{ ev.event_type }}
              </el-timeline-item>
            </el-timeline>
            <el-empty v-else description="暂无时间线事件" :image-size="80" />
          </el-card>
        </el-col>

        <el-col :span="14">
          <el-card shadow="never" class="block">
            <template #header>判定结果</template>
            <el-descriptions v-if="detail.verdict" :column="2" border>
              <el-descriptions-item label="判定状态">
                <el-tag
                  size="small"
                  :type="detail.verdict.status === 'eligible' ? 'success' : detail.verdict.status === 'ineligible' ? 'info' : 'warning'"
                >
                  {{ VERDICT_STATUS_TEXT[detail.verdict.status] ?? detail.verdict.status }}
                </el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="责任归属">
                {{ LIABILITY_TEXT[detail.verdict.liability] ?? detail.verdict.liability }}
              </el-descriptions-item>
              <el-descriptions-item label="应退金额">
                {{ detail.verdict.refund_amount }} {{ detail.verdict.currency }}
              </el-descriptions-item>
              <el-descriptions-item label="风险 / 分流">
                {{ RISK_TEXT[detail.verdict.risk] ?? detail.verdict.risk }} /
                {{ ROUTE_TEXT[detail.verdict.route] ?? detail.verdict.route }}
              </el-descriptions-item>
            </el-descriptions>
            <el-empty v-else description="尚未判定（点右上角「运行判定」）" :image-size="80" />

            <div v-if="formula" class="section">
              <div class="label">金额计算式</div>
              <div class="formula">{{ formula }}</div>
            </div>

            <div v-if="actions.length" class="section">
              <div class="label">处置动作</div>
              <el-space wrap>
                <el-tag v-for="a in actions" :key="a" size="small" type="success">{{ a }}</el-tag>
              </el-space>
            </div>

            <div v-if="advice.length" class="section">
              <div class="label">过程建议</div>
              <el-space wrap>
                <el-tag v-for="a in advice" :key="a" size="small" type="info">{{ a }}</el-tag>
              </el-space>
            </div>

            <div v-if="detail.verdict?.reply" class="section">
              <div class="label">买家话术</div>
              <div class="reply">{{ detail.verdict.reply }}</div>
            </div>

            <div v-if="detail.verdict?.route === 'manual'" class="section">
              <el-alert type="warning" :closable="false" show-icon
                title="该工单已转人工复核，复核结论会回写到判定记录" />
              <el-button size="small" style="margin-top: 8px" @click="router.push('/reviews')">
                去复核队列
              </el-button>
            </div>

            <div class="section">
              <div class="label">条款引用</div>
              <el-space v-if="citations.length" wrap>
                <el-tooltip
                  v-for="c in citations"
                  :key="c.rule_id"
                  :content="c.title || c.rule_id"
                  placement="top"
                >
                  <el-tag size="small">{{ c.rule_id }}@{{ c.version }}</el-tag>
                </el-tooltip>
              </el-space>
              <span v-else class="muted">暂无（运行判定后产生）</span>
            </div>
          </el-card>
        </el-col>
      </el-row>
    </template>
  </div>
</template>

<style scoped>
.block {
  margin-top: 16px;
}
.section {
  margin-top: 16px;
}
.label {
  font-size: 12px;
  color: #6b7280;
  margin-bottom: 6px;
}
.message {
  padding: 10px 12px;
  background: #fef2f2;
  border-left: 3px solid #ef4444;
  border-radius: 4px;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  white-space: pre-wrap;
}
.formula {
  padding: 10px 12px;
  background: #f0f9ff;
  border-radius: 4px;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
}
.muted {
  color: #9ca3af;
  font-size: 13px;
}
.reply {
  padding: 10px 12px;
  background: #f9fafb;
  border-radius: 4px;
  line-height: 1.6;
  white-space: pre-wrap;
}
</style>
