import { defineStore } from 'pinia'
import { ref } from 'vue'

/** 工单 Store（预留业务扩展） */
export const useTicketStore = defineStore('ticket', () => {
  const tickets = ref<unknown[]>([])
  const loading = ref(false)

  function setTickets(list: unknown[]) {
    tickets.value = list
  }

  return { tickets, loading, setTickets }
})
