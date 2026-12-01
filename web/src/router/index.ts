import { createRouter, createWebHistory } from 'vue-router'

import TicketDetail from '@/views/TicketDetail.vue'
import TicketList from '@/views/TicketList.vue'
import ReviewList from '@/views/ReviewList.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/tickets' },
    { path: '/tickets', name: 'tickets', component: TicketList },
    { path: '/tickets/:id', name: 'ticket-detail', component: TicketDetail, props: true },
    { path: '/reviews', name: 'reviews', component: ReviewList },
  ],
})

export default router
