import request from './request'

export interface StatCard {
  key: string
  label: string
  value: number
  unit: string
  icon: string
  trend: string
  up: boolean
}

export interface DashboardStats {
  statCards: StatCard[]
  trend: { days: string[]; sessions: number[]; transfers: number[] }
  intent: { name: string; value: number }[]
  hit: { months: string[]; values: number[] }
  ticket: { name: string; value: number }[]
}

export const dashboardApi = {
  /** 首页大屏统计：statCards / trend / intent / hit / ticket */
  stats: (): Promise<DashboardStats> => request.get('/dashboard/stats')
}
