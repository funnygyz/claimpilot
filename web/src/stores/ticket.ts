import { defineStore } from 'pinia'
import { ref } from 'vue'

import http from '@/api/http'

export interface TicketRow {
  id: number
  ticket_no: string
  tenant_id: string
  platform: string
  country: string
  order_no: string
  buyer_lang: string
  status: string
  opened_at: string
  durability?: string
}

export interface TicketQuery {
  page?: number
  pageSize?: number
  status?: string
  search?: string
  durability?: string
}

/** 后端不可用时的兜底数据：只用于展示界面，不参与任何判定 */
const DEMO: TicketRow[] = [
  {
    id: 1,
    ticket_no: 'OL-demo0001',
    tenant_id: 'olist-demo',
    platform: 'olist',
    country: 'BR',
    order_no: 'demo-order-0001',
    buyer_lang: 'pt',
    status: 'pending',
    opened_at: '2018-03-21T00:00:00Z',
  },
]

export const useTicketStore = defineStore('ticket', () => {
  const loading = ref(false)
  const offline = ref(false)
  const tickets = ref<TicketRow[]>([])
  const total = ref(0)

  async function fetchTickets(query: TicketQuery = {}) {
    loading.value = true
    try {
      const { data } = await http.get('/api/tickets/', {
        params: {
          page: query.page ?? 1,
          page_size: query.pageSize ?? 20,
          status: query.status || undefined,
          search: query.search || undefined,
          durability: query.durability || undefined,
        },
      })
      tickets.value = Array.isArray(data) ? data : (data?.results ?? [])
      total.value = Array.isArray(data) ? data.length : (data?.count ?? 0)
      offline.value = false
    } catch {
      tickets.value = DEMO
      total.value = DEMO.length
      offline.value = true
    } finally {
      loading.value = false
    }
  }

  return { loading, offline, tickets, total, fetchTickets }
})
