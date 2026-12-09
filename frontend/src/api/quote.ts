/** 报价中心 API 客户端。与后端 /api/v1/quote.py 对齐。 */
import request from './request'

/** 明细行（产品 / 安装服务） */
export interface QuoteSkuLine {
  sku: string
  name?: string
  category?: string   // 产品类型：交流桩/直流桩...（产品目录补全）
  image?: string       // 产品图路径（产品目录补全）
  price: number       // 单价（分）
  qty: number         // 数量
  unit?: string       // 单位（套/台/项...）
  remark?: string     // 备注
  subtotal?: number   // 小计（分）
}

export interface QuoteInstallLine {
  code?: string
  name: string
  price: number
  qty?: number
}

export interface QuoteCustomInstallLine {
  name: string
  price: number
  qty: number
}

/** 金额明细（由后端 quote_engine.calc_quote 计算） */
export interface QuoteAmountDetail {
  product_total: number
  install_total: number
  subtotal: number
  discount?: number
  discount_amount?: number
  skus: QuoteSkuLine[]
  install_items: QuoteInstallLine[]
}

/** 报价单详情（后端 GET /quote/{id} 返回的 _quote_view 结构） */
export interface QuoteDetail {
  id: number
  no: string
  status: string
  status_code: string
  customer: string
  config: QuoteSkuLine[]              // 列表页简略显示用
  config_raw: any                      // 原始 config JSON（兼容任意形态）
  // 详情页三层（后端 normalize 后的权威数据）
  skus: QuoteSkuLine[]                // 充电桩产品（来自产品目录）
  accessories: Array<{ name: string; price: number; sku?: string }>
  services: Array<{ name: string; price: number }>
  amount: number
  amount_detail: QuoteAmountDetail & {
    accessories?: any[]
    services?: any[]
    product_total?: number
    accessory_total?: number
    service_total?: number
    subtotal?: number
  }
  remark: string
  date: string
  created_at: string
}

/** 列表项（后端 GET /quote/list 返回） */
export interface QuoteListItem {
  id: number
  no: string
  status: string
  status_code: string
  customer: string
  config: QuoteSkuLine[]
  amount: number
  date: string
}

/** 生成报价单请求体（后端 QuoteCreateRequest） */
export interface QuoteGenerateRequest {
  customer_name?: string
  remark?: string
  config: {
    skus: QuoteSkuLine[]
    install_items?: QuoteInstallLine[]
    custom_installs?: QuoteCustomInstallLine[]
  }
}

export const quoteApi = {
  /** 列表（当前用户的报价单） */
  list: (params?: { status?: string }): Promise<QuoteListItem[]> =>
    request.get('/quote/list', { params }),

  /** 详情 */
  detail: (id: number | string): Promise<QuoteDetail> =>
    request.get(`/quote/${id}`),

  /** 生成报价单（保存到后端） */
  generate: (data: QuoteGenerateRequest): Promise<QuoteDetail> =>
    request.post('/quote/generate', data),

  /** 导出 PDF（骨架） */
  exportPdf: (id: number | string) =>
    request.get(`/quote/${id}/export`, { responseType: 'blob' }),

  /** 删除报价单 */
  delete: (id: number | string) =>
    request.delete(`/quote/${id}`),

  /** 编辑报价单（部分更新：客户名称 / 备注 / 产品 SKU 配置） */
  update: (id: number | string, data: {
    customer_name?: string
    remark?: string
    config?: QuoteGenerateRequest['config']
  }) => request.put(`/quote/${id}`, data),

  /** 状态流转（pending_confirm → confirmed → completed） */
  updateStatus: (id: number | string, status: 'pending_confirm' | 'confirmed' | 'completed') =>
    request.patch(`/quote/${id}/status`, { status }),

  /** Agent 报价单保存（用户主动点击「保存到报价订单」触发） */
  agentSave: (artifact: any): Promise<{ quote_no: string; id: number; idempotent?: boolean }> =>
    request.post('/quote/agent-save', artifact),
}
