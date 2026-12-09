/**
 * 产品类型 → 规格字段的本地固定映射模板。
 *
 * 前端新增/编辑产品时，选择产品类型后直接从本文件取规格字段，
 * **全程零后端请求**，数据 100% 来自前端预定义配置。
 *
 * 过滤规则：每个 label 在该类型在售产品中的覆盖率 ≥ 25%（至少 1/4 产品有这个规格），
 * 并按 SPEC_GROUPS 关键词归类到 5 个标准分组。
 *
 * 数据来源：后端 biz_product_spec 聚合 COUNT(DISTINCT product_id) 真实统计。
 */

/** 单个规格项配置 */
export interface SpecField {
  /** 规格项 label（精确匹配数据库 biz_product_spec.label） */
  label: string
  /** 占位提示（可选） */
  placeholder?: string
  /** 输入类型（默认 text） */
  inputType?: 'text' | 'number'
  /** 是否必填（默认 false） */
  required?: boolean
}

/** 单个规格分组 */
export interface SpecGroupTemplate {
  /** 分组 key（同时用于提交后端的 group_name 和前端 SPEC_GROUPS.key 匹配） */
  key: 'electric' | 'charge' | 'safety' | 'mechanical' | 'cable' | 'other'
  /** 分组标题（中文，前端 UI 显示） */
  title: string
  /** 图标（对应 ICON_MAP 里的 key） */
  icon: 'Cpu' | 'Lightning' | 'Lock' | 'Monitor' | 'Connection' | 'More'
  /** 分组内规格项 */
  fields: SpecField[]
}

/** 单个产品类型的完整规格模板 */
export interface ProductSpecTemplate {
  /** 产品类型名（对应 Product.category） */
  category: string
  /** 5 个标准分组（仅当分组有字段时才出现） */
  groups: SpecGroupTemplate[]
}

/**
 * 全量产品类型 → 规格模板映射表（固定，运行时不可变）
 * 共 5 个产品类型：交流桩、直流桩、大功率柔性群充、移动充储机器人、智慧储充车
 *   （前 DB 已迁移：超充桩 → 大功率柔性群充，储充系统 → 智慧储充车）
 *
 * 各类型过滤后数量（覆盖率 ≥ 25%）：
 *   交流桩 16台在售 → 20 项
 *   直流桩 23台在售 → 27 项
 *   大功率柔性群充 16台在售 → 21 项（含新增 ANDCQ-800TL2）
 *   移动充储机器人 0台在售 → 暂用智慧储充车模板占位
 *   智慧储充车 1台在售 → 32 项（原储充系统）
 */
export const PRODUCT_SPEC_TEMPLATES: Record<string, ProductSpecTemplate> = {
  // =====================================================================
  // 交流桩 —— 13台在售，20 项主流规格（覆盖率 ≥ 4/13=31%）
  // =====================================================================
  '交流桩': {
    category: '交流桩',
    groups: [
      {
        key: 'electric', title: '电气系统', icon: 'Cpu',
        fields: [
          { label: '输入电源', placeholder: '如 AC220V / AC400V' },
          { label: '额定功率', placeholder: '如 7 kW / 2×22 kW' },
          { label: '额定电压', placeholder: '如 230Vac / 400Vac' },
          { label: '额定电流', placeholder: '如 32 A' },
        ],
      },
      {
        key: 'charge', title: '充电功能', icon: 'Lightning',
        fields: [
          { label: '充电接口', placeholder: '如 Type 2 / J1772 / GB' },
          { label: '充电方式', placeholder: '如 单相 / 三相' },
          { label: '状态指示', placeholder: '如 LED 灯 / RGB 灯' },
          { label: '联网方式', placeholder: '如 WiFi / 4G / 以太网' },
          { label: '显示功能', placeholder: '如 数码管 / LCD / 触摸屏' },
          { label: '运营平台', placeholder: '如 奥能云 / 第三方对接' },
        ],
      },
      {
        key: 'safety', title: '安全认证', icon: 'Lock',
        fields: [
          { label: '安规认证', placeholder: '如 3C / CE / UL' },
          { label: '计量方式', placeholder: '如 内置计量 / 外置计量' },
          { label: 'RCD', placeholder: '如 30mA Type A / Type B' },
        ],
      },
      {
        key: 'mechanical', title: '机械环境', icon: 'Monitor',
        fields: [
          { label: '外壳材质', placeholder: '如 ABS / 钣金' },
          { label: '外观尺寸', placeholder: '如 21.4×12×30 cm' },
          { label: '防护等级', placeholder: '如 IP54 / IP65' },
          { label: '工作温度', placeholder: '如 -30~50℃' },
          { label: '安装方式', placeholder: '如 壁挂 / 落地' },
        ],
      },
      {
        key: 'cable', title: '线缆规格', icon: 'Connection',
        fields: [
          { label: '供电电缆', placeholder: '如 ≥6mm² 铜芯' },
          { label: '充电线长', placeholder: '如 3m / 5m' },
        ],
      },
    ],
  },

  // =====================================================================
  // 直流桩 —— 19台在售，27 项主流规格（覆盖率 ≥ 5/19=26%）
  //   过滤掉的 16 项长尾：急停开关、可选项、恒功率范围、状态指示、
  //   额定输出电流 Imax、人机界面、信号指示灯、单枪输出电流、声控功能、
  //   存储环境温度、安装认证、工作环境温度、建议输出线规格、海拔高度、
  //   相对湿度
  // =====================================================================
  '直流桩': {
    category: '直流桩',
    groups: [
      {
        key: 'electric', title: '电气系统', icon: 'Cpu',
        fields: [
          { label: '输入电源', placeholder: '如 三相 AC380V' },
          { label: '输入电压', placeholder: '如 400V / 380V' },
          { label: '额定功率', placeholder: '如 120 kW' },
          { label: '额定电压', placeholder: '如 GB/T / CCS2' },
          { label: '功率因数', placeholder: '如 ≥0.98' },
          { label: '冷却方式', placeholder: '如 风冷 / 液冷' },
          { label: '峰值效率', placeholder: '如 ≥97%' },
          { label: '输出电压范围', placeholder: '如 200-1000 V' },
          { label: '额定输入电流', placeholder: '如 192 A' },
          { label: '输出电流 Imax', placeholder: '如 250 A' },
          { label: '输出电流', placeholder: '如 96 A' },
          { label: '输入回路(塑壳)', placeholder: '如 250A 塑壳断路器' },
        ],
      },
      {
        key: 'charge', title: '充电功能', icon: 'Lightning',
        fields: [
          { label: '充电接口', placeholder: '如 GB/T / CCS2 / 双枪' },
          { label: '充电方式', placeholder: '如 直流快充' },
          { label: '充电模式', placeholder: '如 自动 / 手动' },
          { label: '充电协议', placeholder: '如 GB/T 27930 / ISO 15118' },
          { label: '联网方式', placeholder: '如 4G / 以太网' },
          { label: '运营平台', placeholder: '如 奥能云 / 第三方对接' },
          { label: '显示功能', placeholder: '如 LCD 触摸屏' },
        ],
      },
      {
        key: 'safety', title: '安全认证', icon: 'Lock',
        fields: [
          { label: '安规认证', placeholder: '如 CCC / CE' },
          { label: '保护功能', placeholder: '如 过流/过压/漏保' },
          { label: '计量认证', placeholder: '如 国网计量认证' },
        ],
      },
      {
        key: 'mechanical', title: '机械环境', icon: 'Monitor',
        fields: [
          { label: '外壳材质', placeholder: '如 冷轧钢板 / 不锈钢' },
          { label: '防护等级', placeholder: '如 IP54 / IP55' },
          { label: '外观尺寸', placeholder: '如 70×43×150 cm' },
          { label: '工作温度', placeholder: '如 -30~55℃' },
          { label: '安装方式', placeholder: '如 落地 / 壁挂' },
        ],
      },
      {
        key: 'cable', title: '线缆规格', icon: 'Connection',
        fields: [
          { label: '充电线长', placeholder: '如 4 m / 5 m' },
        ],
      },
    ],
  },

  // =====================================================================
  // 大功率柔性群充 —— 16台在售（原超充桩，ANDCQ/ANDCL 系列 + 终端），21 项
  // =====================================================================
  '大功率柔性群充': {
    category: '大功率柔性群充',
    groups: [
      {
        key: 'electric', title: '电气系统', icon: 'Cpu',
        fields: [
          { label: '输入电源', placeholder: '如 三相 AC380V' },
          { label: '输入电压', placeholder: '如 400V / 380V' },
          { label: '额定功率', placeholder: '如 480 / 720 / 960 kW' },
          { label: '功率因数', placeholder: '如 ≥0.99' },
          { label: '冷却方式', placeholder: '如 风冷 / 液冷' },
          { label: '峰值效率', placeholder: '如 ≥98%' },
          { label: '输出电压范围', placeholder: '如 200-1000 V' },
          { label: '额定输入电流', placeholder: '如 768 A' },
          { label: '输出电流 Imax', placeholder: '如 600 A' },
          { label: '输入回路(塑壳)', placeholder: '如 800A 塑壳断路器' },
        ],
      },
      {
        key: 'charge', title: '充电功能', icon: 'Lightning',
        fields: [
          { label: '充电接口', placeholder: '如 GB/T / CCS2（终端侧）' },
          { label: '显示功能', placeholder: '如 主控柜状态 / 终端交互' },
        ],
      },
      {
        key: 'safety', title: '安全认证', icon: 'Lock',
        fields: [
          { label: '保护功能', placeholder: '如 过流/过压/漏保/急停' },
          { label: '安规认证', placeholder: '如 CCC / CE' },
        ],
      },
      {
        key: 'mechanical', title: '机械环境', icon: 'Monitor',
        fields: [
          { label: '外壳材质', placeholder: '如 冷轧钢板 / 镀锌钢板' },
          { label: '防护等级', placeholder: '如 IP55' },
          { label: '外观尺寸', placeholder: '如 120×80×220 cm' },
          { label: '工作温度', placeholder: '如 -25~55℃' },
          { label: '相对湿度', placeholder: '如 5%~95%（无凝露）' },
          { label: '安装方式', placeholder: '如 落地' },
          { label: '搬运方式', placeholder: '如 叉车 / 吊运' },
        ],
      },
    ],
  },

  // =====================================================================
  // 智慧储充车 —— 1台在售（原储充系统），32 项全部保留
  // =====================================================================
  '智慧储充车': {
    category: '智慧储充车',
    groups: [
      {
        key: 'electric', title: '电气系统', icon: 'Cpu',
        fields: [
          { label: '额定功率', placeholder: '如 240 kW' },
          { label: '充电功率', placeholder: '如 240 kW' },
          { label: '输出电压', placeholder: '如 200-1000 V' },
          { label: '输出电流(Imax)', placeholder: '如 500 A' },
          { label: '峰值效率', placeholder: '如 ≥97%' },
          { label: '电池电量', placeholder: '如 261 kWh' },
          { label: '电池类型', placeholder: '如 LFP 磷酸铁锂' },
          { label: '充电放电率', placeholder: '如 1C / 0.5C' },
          { label: '电芯循环寿命', placeholder: '如 ≥6000 次 @80%DOD' },
          { label: '直流侧电压范围', placeholder: '如 500-1000 V' },
          { label: '交流额定电压', placeholder: '如 AC400V 三相' },
          { label: '交流额定频率', placeholder: '如 50 Hz' },
          { label: '总谐波畸变率', placeholder: '如 THDi ≤3%' },
        ],
      },
      {
        key: 'charge', title: '充电功能', icon: 'Lightning',
        fields: [
          { label: '充电接口', placeholder: '如 CCS2 / 双枪' },
          { label: '充电方式', placeholder: '如 直流快充 + V2G' },
          { label: '状态指示', placeholder: '如 LED + LCD' },
          { label: '显示功能', placeholder: '如 7寸触摸屏' },
          { label: '接口数量', placeholder: '如 2 / 4 / 6' },
          { label: '联网方式', placeholder: '如 4G / 以太网' },
          { label: '通讯协议', placeholder: '如 OCPP 1.6J / ISO 15118' },
          { label: '通讯接口', placeholder: '如 CAN / RS485 / Ethernet' },
          { label: '运营平台', placeholder: '如 奥能云 EMS' },
        ],
      },
      {
        key: 'safety', title: '安全认证', icon: 'Lock',
        fields: [
          { label: '消防配置', placeholder: '如 自动灭火 / 烟雾探测 / 温控' },
        ],
      },
      {
        key: 'mechanical', title: '机械环境', icon: 'Monitor',
        fields: [
          { label: '外观尺寸', placeholder: '如 220×120×220 cm' },
          { label: '重量', placeholder: '如 约 3500 kg' },
          { label: '防护等级', placeholder: '如 IP54 / IP55' },
          { label: '冷却方式', placeholder: '如 液冷' },
          { label: '工作温度', placeholder: '如 -20~50℃' },
          { label: '相对湿度', placeholder: '如 5%~95%（无凝露）' },
          { label: '海拔高度', placeholder: '如 ≤1000 m' },
          { label: '安装方式', placeholder: '如 落地 / 集装箱集成' },
        ],
      },
      {
        key: 'cable', title: '线缆规格', icon: 'Connection',
        fields: [
          { label: '充电线长', placeholder: '如 4 m' },
        ],
      },
    ],
  },

  // =====================================================================
  // 移动充储机器人 —— 0台在售（DB 暂无此类产品，先复用智慧储充车模板占位）
  //   后续可根据真实在售产品的规格数据单独定制
  // =====================================================================
  '移动充储机器人': {
    category: '移动充储机器人',
    groups: [
      {
        key: 'electric', title: '电气系统', icon: 'Cpu',
        fields: [
          { label: '额定功率', placeholder: '如 60 kW' },
          { label: '输出电压', placeholder: '如 200-1000 V' },
          { label: '峰值效率', placeholder: '如 ≥95%' },
          { label: '电池电量', placeholder: '如 30 kWh' },
          { label: '电池类型', placeholder: '如 LFP 磷酸铁锂' },
        ],
      },
      {
        key: 'charge', title: '充电功能', icon: 'Lightning',
        fields: [
          { label: '充电接口', placeholder: '如 GB/T / CCS2' },
          { label: '联网方式', placeholder: '如 4G / WiFi' },
          { label: '运营平台', placeholder: '如 奥能云' },
        ],
      },
      {
        key: 'safety', title: '安全认证', icon: 'Lock',
        fields: [
          { label: '安规认证', placeholder: '如 CCC / CE' },
          { label: '保护功能', placeholder: '如 过流/过压/漏保' },
        ],
      },
      {
        key: 'mechanical', title: '机械环境', icon: 'Monitor',
        fields: [
          { label: '外观尺寸', placeholder: '如 80×60×120 cm' },
          { label: '重量', placeholder: '如 约 80 kg' },
          { label: '防护等级', placeholder: '如 IP54' },
          { label: '工作温度', placeholder: '如 -10~40℃' },
        ],
      },
    ],
  },
}

/** 全部支持的产品类型列表（用于下拉选项兜底展示） */
export const SUPPORTED_CATEGORIES = Object.keys(PRODUCT_SPEC_TEMPLATES)

/**
 * 从本地模板构造 form.specJson 初始值（全部 value 为空字符串）。
 * 产品类型切换时调用此函数覆盖旧的规格数据，确保不同类型字段不混淆。
 */
export function buildEmptySpecsFromTemplate(category: string): Array<{ label: string; value: string }> {
  const tpl = PRODUCT_SPEC_TEMPLATES[category]
  if (!tpl) return []
  const result: Array<{ label: string; value: string }> = []
  for (const group of tpl.groups) {
    for (const field of group.fields) {
      result.push({ label: field.label, value: '' })
    }
  }
  return result
}

/**
 * 判断某 label 属于哪个标准分组（用本地模板做权威来源）。
 * 编辑产品时用——因为编辑时 specJson 是后端返回的，group_name 可能混乱，
 * 但 label 是确定的，用这个函数反查分组 key。
 */
export function resolveGroupKeyByLabel(category: string, label: string): string {
  const tpl = PRODUCT_SPEC_TEMPLATES[category]
  if (tpl) {
    for (const group of tpl.groups) {
      if (group.fields.some(f => f.label === label)) {
        return group.key
      }
    }
  }
  // 兜底：用 SPEC_GROUPS keywords 匹配（和 product.vue 里 SPEC_GROUPS 规则一致）
  const fallback: Array<{ key: string; keywords: string[] }> = [
    { key: 'electric', keywords: ['输入电源', '输入电压', '额定电压', '额定功率', '额定输入电流', '额定输出电流',
      '输出电压', '恒功率', '功率因数', '峰值效率', '冷却方式', '输出电流', '额定电流', 'Imax', '功率'] },
    { key: 'charge', keywords: ['充电接口', '充电方式', '联网方式', '充电模式', '运营平台', '充电协议',
      '显示功能', '急停开关', '声控功能', '状态指示', '信号指示灯', '人机界面', '接口'] },
    { key: 'safety', keywords: ['保护功能', '安规认证', '计量认证', '计量方式', 'RCD', '安装认证', '保护', '认证'] },
    { key: 'mechanical', keywords: ['外壳材质', '外观尺寸', '防护等级', '工作温度', '存储环境', '相对湿度',
      '海拔', '安装方式', '搬运', '散热方式', '冷却方式', '可选项', '重量'] },
    { key: 'cable', keywords: ['供电电缆', '建议输出线规格', '充电线长', '线缆'] },
  ]
  for (const g of fallback) {
    if (g.keywords.some(k => label?.includes(k))) return g.key
  }
  return 'other'
}
