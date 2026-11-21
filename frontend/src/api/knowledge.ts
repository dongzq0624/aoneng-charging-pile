import axios from 'axios'
import request from './request'
import { getToken } from '@/utils/auth'

export interface KnowledgeDoc {
  id: number
  name: string
  category: string
  file_type: string
  file_url: string
  chunks: number
  status: string
  status_code: string
  updatedAt: string
  color: string
}

export interface KnowledgeCategory {
  id: number
  name: string
  color: string
  count: number
}

export interface KnowledgeChunk {
  id: number
  doc_id: number
  content: string
  section: string
  page: number
  tokens: number
}

export interface PreviewData {
  kind: 'text' | 'pdf' | 'image' | 'other' | 'none'
  name?: string
  content?: string
  msg?: string
}

/** 知识库相关接口 */
export const knowledgeApi = {
  categories: (): Promise<KnowledgeCategory[]> => request.get('/knowledge/categories'),

  createCategory: (payload: { name: string; color?: string }): Promise<KnowledgeCategory> =>
    request.post('/knowledge/categories', payload),

  deleteCategory: (catId: number): Promise<void> =>
    request.delete(`/knowledge/categories/${catId}`),

  list: (params?: Record<string, unknown>): Promise<KnowledgeDoc[]> =>
    request.get('/knowledge/docs', { params }),

  get: (docId: number): Promise<KnowledgeDoc> => request.get(`/knowledge/docs/${docId}`),

  /** 带实时进度的上传：onProgress(percent, loaded, total) */
  uploadWithProgress: (
    formData: FormData,
    onProgress?: (percent: number, loaded: number, total: number) => void
  ): Promise<KnowledgeDoc> =>
    request.post('/knowledge/docs/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (e) => {
        if (e.total && onProgress) {
          onProgress(Math.round((e.loaded / e.total) * 100), e.loaded, e.total)
        }
      }
    }),

  chunks: (docId: number): Promise<KnowledgeChunk[]> =>
    request.get(`/knowledge/docs/${docId}/chunks`),

  preview: (docId: number): Promise<PreviewData> =>
    request.get(`/knowledge/docs/${docId}/preview`),

  triggerChunk: (docId: number, params: { chunk_size: number; chunk_overlap: number }): Promise<void> =>
    request.post(`/knowledge/docs/${docId}/chunk`, params),

  remove: (docId: number): Promise<void> => request.delete(`/knowledge/docs/${docId}`),

  batchRemove: (ids: number[]): Promise<void> =>
    request.post('/knowledge/docs/batch-delete', { ids }),

  /** 下载原始文件为 Blob（绕过统一响应解包，需自带鉴权头） */
  downloadBlob: async (docId: number): Promise<Blob> => {
    const res = await axios.get(`/api/knowledge/docs/${docId}/file`, {
      responseType: 'blob',
      headers: { Authorization: `Bearer ${getToken()}` }
    })
    return res.data as Blob
  }
}
