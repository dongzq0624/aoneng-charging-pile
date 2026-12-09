import request from './request'

export interface Product {
  id: number
  sku: string
  name: string
  category: string
  subType: string
  image: string                 // 产品图：相对路径或 URL，空则用占位图
  powerKw: number
  voltage: string
  currentA: number
  coolant: string
  gunCount: number
  standard: string
  dimCm: string
  weightKg: number
  protection: string
  installComplexity: number
  warrantyMonth: number
  price: number                 // 元
  status: number
  description: string
  kbDocId: number | null
  specJson: Array<{ label: string; value: string }>
}

export interface InstallItem {
  id: number
  code: string
  name: string
  category: string
  unit: string
  price: number                 // 元
  applicableProducts: string[]
  description: string
}

export const productApi = {
  list: (params?: {
    category?: string
    power_min?: number
    power_max?: number
    coolant?: string
    standard?: string
    keyword?: string
    status?: number          // 1在售(默认) / 2预售 / 0停产 / -1全部
    pageNum?: number
    pageSize?: number        // 0 表示不分页，返回全量
  }): Promise<{ items: Product[]; total: number; pageNum: number; pageSize: number }> =>
    request.get('/product/list', { params }),
  get: (sku: string): Promise<Product | null> => request.get(`/product/${sku}`),
  installList: (category?: string): Promise<InstallItem[]> =>
    request.get('/product/install/list', { params: category ? { category } : undefined }),
}
