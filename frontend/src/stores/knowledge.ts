import { defineStore } from 'pinia'
import { ref } from 'vue'

/** 知识库 Store（预留业务扩展） */
export const useKnowledgeStore = defineStore('knowledge', () => {
  const docs = ref<unknown[]>([])
  const loading = ref(false)

  function setDocs(list: unknown[]) {
    docs.value = list
  }

  return { docs, loading, setDocs }
})
