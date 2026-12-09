"""灌知识库：充电桩故障手册 / 安装指南 / 保养 FAQ。

用法：python -m app.rag.seed_knowledge
幂等：已存在的文档会跳过（按 name 判重）。
"""
from __future__ import annotations

import asyncio

from sqlalchemy import select, text

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.models.db.knowledge import KnowledgeDoc
from app.rag.ingest import ingest_document

logger = get_logger(__name__)


# ── 知识库内容 ──

FAULT_MANUAL = """
# 奥能电源充电桩故障排查手册 v3.2

## 一、交流桩（7kW 壁挂 / 14kW 立式）常见故障

### 1. 启动即报过温保护（E-01）
**现象**：插枪后充电桩液晶显示 E-01，风扇不转或转两下停。
**可能原因**：
  - 模块散热器积灰严重，通风不畅（占 60%）
  - 环境温度 > 45℃ 且直射阳光（占 25%）
  - 模块内部温度传感器漂移（占 10%）
  - 风扇电机损坏（占 5%）
**排查步骤**：
  1. 关断电能 5 分钟后重启，若能恢复 → 确认环境超温
  2. 拆机清理散热器灰尘（压缩空气 0.4MPa 吹）
  3. 测风扇供电 DC12V 是否正常 → 不正常换风扇
  4. 模块自检：长按 SET 键 5 秒进入诊断模式，看 T1-T4 温度
**处理方案**：清理积灰 / 加装遮阳棚 / 更换模块 / 更换风扇

### 2. 充电跳枪（充电中频繁中断）
**现象**：充电进行 1-5 分钟后自动停机，APP 推送"充电中断"。
**可能原因**：
  - 枪头接触不良（金属片氧化 / 锁止机构松）
  - 车辆 BMS 协议不兼容（国网 2015 vs 2023 版）
  - 充电桩通信模块信号弱
  - 供电电压波动 > ±15%
**排查步骤**：
  1. 换一把枪试 → 仍跳枪 → 桩端问题
  2. 示波器测 CAN 总线波形（波特率 250kbps）
  3. 测输入电压（正常 220V±5%）
  4. 升级桩固件到 v2.3.1 以上
**处理方案**：更换枪头 / 升级 BMS 协议 / 加装 UPS 稳压

### 3. 刷卡无反应 / 扫码失败
**现象**：RFID 卡刷后无提示音，或微信/支付宝扫码超时。
**可能原因**：
  - RFID 模块天线移位
  - 4G/WiFi 模块离线
  - 云平台接口超时
**排查步骤**：
  1. 看桩指示灯：绿色常亮=在线，红色=离线
  2. 本地刷卡绕过云验证（长按 SET → 本地模式）
  3. 重启通信模块（断电 30 秒）
**处理方案**：重焊天线 / 更换通信模块 / 检查基站信号覆盖

### 4. 显示屏黑屏 / 花屏
**现象**：上电后显示屏不亮或显示彩色条纹。
**可能原因**：
  - 显示屏排线松动
  - 控制板 DC5V 供电异常
  - 显示屏本身损坏
**排查步骤**：
  1. 断电重插排线
  2. 万用表测控制板 DC5V（正常 4.8-5.2V）
  3. 换一台正常屏交叉测试
**处理方案**：重插排线 / 更换控制板 / 更换显示屏

### 5. 直流桩（60kW/120kW/240kW）专属故障

#### 5.1 模块通讯中断（E-DC-03）
**现象**：直流桩液晶屏显示 E-DC-03，某功率模块停止工作。
**排查**：
  1. 检查模块间 CAN 总线连接（端子排 X20-X25）
  2. 测模块 ID 拨码开关（S1：bit0-3 = 模块号）
  3. 单独给故障模块上电自检（脱离系统）
**处理**：重插 CAN 线 / 重拨 ID 码 / 更换模块

#### 5.2 绝缘告警（E-ISOL）
**现象**：未充电时绝缘监测报红，阻止充电启动。
**排查**：
  1. 断开输出侧接触器 → 重新测绝缘 → 仍告警 = 桩内部；恢复 = 电缆/车辆问题
  2. 用兆欧表测正极对地（≥1000MΩ @500V）
  3. 检查输出电缆接头是否进水
**处理**：干燥接头 / 更换电缆 / 校准绝缘监测模块

## 二、常见故障速查表

| 故障码 | 含义 | 平均维修时间 | 备件 |
|--------|------|:----------:|------|
| E-01 | 过温保护 | 15 min | 散热风机 |
| E-02 | 过压保护 | 10 min | 压敏电阻 |
| E-03 | 欠压保护 | 10 min | 无（等电压恢复） |
| E-04 | 过流保护 | 20 min | 保险丝 |
| E-DC-03 | 模块通讯 | 30 min | CAN 线 |
| E-ISOL | 绝缘告警 | 2 hours | 绝缘模块 |

## 三、安全注意事项
1. 拆机前必须断开 **断路器 + 拔枪 + 等电容放电 5 分钟**
2. 直流桩内部母线电压最高 750V DC，禁止带电操作
3. 高空作业（≥2m）必须系安全带
4. 更换模块后必须做 3 分钟空载测试，确认输出稳定
"""


INSTALL_GUIDE = """
# 奥能电源充电桩安装指南 v2.8

## 一、安装前置条件

### 1.1 电表容量要求
| 桩类型 | 功率 | 最小电表 | 专线截面 | 空开 |
|--------|------|---------|---------|------|
| 壁挂交流 | 7kW | 10(40)A | BV 3×6mm² | 40A |
| 立式交流 | 14kW | 20(80)A | BV 3×10mm² | 63A |
| 直流 60kW | 60kW | 三相 3×20(80)A | YJV 4×16+PE | 100A 三相 |
| 直流 120kW | 120kW | 三相 3×40(120)A | YJV 4×35+PE | 160A 三相 |
| 直流 240kW | 240kW | 需双路供电 | YJV 2×(4×35)+PE | 2×160A |

### 1.2 车位要求
- 车位宽度 ≥ 2.5m，深度 ≥ 5m
- 桩体到车位边缘距离 ≤ 1.5m（枪长 3.5m）
- 安装高度：桩底距地 1.2m（壁挂）/ 0.3m（立式）
- 避开雨水直淋、落叶堆积处

### 1.3 物业/电力许可
- 小区物业盖章（业主委员会同意）
- 电网公司《用电增容审批表》（功率超 7kW 需要）
- 施工图审核（直流桩必须）

## 二、安装步骤

### 2.1 壁挂交流桩（AN-ACE1-H7K-W）
1. 墙面定位（膨胀螺栓 4×M8）
2. 穿墙 / 走线管（PVC 管 Φ32）
3. 布线：火线 + 零线 + PE 线（颜色：红/蓝/黄绿）
4. 接线：桩端 L/N/PE → 空开下端
5. 挂桩：对齐膨胀孔 → 拧紧 M8×30 螺栓
6. 通电测试：空载 10 秒 → 显示正常 → 插枪试充

### 2.2 立式直流桩（ANDC1-120HP2）
1. 基础施工：C20 混凝土墩 600×400×300mm（带 4×M16 预埋螺栓）
2. 电缆井 / 电缆沟（深度 ≥ 700mm，防碾压）
3. 三相五线制布线（L1/L2/L3/N/PE）
4. 桩体吊装（2 人抬 / 小型叉车）
5. 接 120kW 主电缆 + 控制线（CAN / 以太网）
6. 接地电阻测试（≤ 4Ω）
7. 三相平衡测试（L1/L2/L3 电流差 ≤ 10%）
8. 空载 30 分钟 → 充电枪模拟测试

### 2.3 扫码联网配置
1. 长按 SET 键 5 秒进入配置模式
2. 连接 WiFi 或插 4G 卡
3. 扫描云平台管理员二维码
4. 等待 5 分钟固件自动更新
5. 配置完成后桩体显示"在线"（绿色常亮）

## 三、验收标准

| 项目 | 标准 |
|------|------|
| 电压偏差 | ± 5% |
| 接地电阻 | ≤ 4Ω |
| 绝缘电阻 | ≥ 1000MΩ |
| 噪声 | ≤ 55dB @1m |
| 启动时间 | ≤ 30s |
| 充电效率 | ≥ 94% |
| 联网稳定性 | 24h 掉线 ≤ 1 次 |
"""


MAINTENANCE_FAQ = """
# 充电桩日常保养 FAQ

## 一、保养周期

| 周期 | 保养内容 | 耗时 |
|------|---------|:----:|
| **每日** | 外观检查（有无破损/积水）、APP 远程心跳 | 2 min |
| **每周** | 枪头清洁、散热风扇清灰 | 10 min |
| **每月** | 紧固接线端子、检查绝缘、记录运行数据 | 30 min |
| **每季度** | 模块校准、充电效率测试、软件更新 | 1 hour |
| **每年** | 全面拆机清洁、电容寿命检测、接触器磨损检查 | 4 hour |

## 二、常见保养问题

### Q: 枪头怎么清洁？
A: 拔枪后用**干燥**的尼龙刷清理金属接触片，再用 95% 酒精棉片擦拭。禁止用钢丝刷（会刮伤镀镍层），禁止带电操作。

### Q: 散热器多久清一次灰？
A: **看环境**。工厂门口（多尘）每月一次，地下车库每季度一次，别墅车位每半年一次。方法：断电 → 压缩空气 0.3-0.4MPa 从内向外吹 → 擦干净。

### Q: 充电桩放在室外要做什么防护？
A: ① 加装不锈钢防雨罩（檐口 ≥ 30cm）；② 底部做 30cm 混凝土墩防积水；③ 附近不要种落叶乔木或藤蔓；④ 每年检查 2 次密封胶条是否老化。

### Q: 如何检查电容寿命？
A: 直流桩内部直流母线电容（铝电解）设计寿命 6 年/10000 小时。超期后：
  1. 万用表测 ESR（正常 ≤ 50mΩ，异常 ≥ 200mΩ）
  2. 充电效率下降 > 2%
  → 建议提前更换，避免炸机

### Q: 接触器烧蚀怎么判断？
A: 拆模块看主触点：银色完好 = 正常，发黑 / 凹坑 / 熔焊 = 更换。每季度用卡尺测触点磨损量（≥ 1mm 必须换）。

### Q: 软件更新怎么操作？
A: 三种方式：
  1. **远程 OTA**（推荐）：桩联网后自动检测 → APP 弹窗通知 → 一键更新（约 3 分钟）
  2. **U盘升级**：下载固件包到 U 盘根目录 → 插桩 USB → 长按 SET
  3. **电脑刷写**：用 USB-TTL 模块接串口（9600bps）→ 专用烧录工具
  ⚠️ 升级过程中**禁止断电**！

## 三、配件消耗表

| 配件 | 寿命 | 单价 | 库存建议 |
|------|:----:|:----:|:--------:|
| 枪头（7kW 国标） | 5000 次 | ¥180 | 每 10 桩 2 个 |
| 枪头（直流液冷） | 10000 次 | ¥2,800 | 每 5 桩 1 个 |
| 散热风机 | 3 年 | ¥65 | 每 10 桩 3 个 |
| 接触器（AC） | 8 年 | ¥220 | 每 20 桩 1 个 |
| 接触器（DC） | 5 年 | ¥680 | 每 10 桩 1 个 |
| 4G 模块 | 5 年 | ¥160 | 每 10 桩 2 个 |
| RFID 天线 | 长期 | ¥45 | 每 20 桩 2 个 |

## 四、冬季防冻保养
1. 桩体周边 1m 内不要堆雪
2. 充电线缆不要折死弯（低温变硬易裂）
3. 启动前先让桩通电 5 分钟预热
4. 极寒地区（-25℃ 以下）加装加热模块（选配件）
"""


async def ensure_doc(name: str, category: str, content: str) -> KnowledgeDoc:
    """幂等：按 name 查重，存在则返回，不存在则创建。"""
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(KnowledgeDoc).where(KnowledgeDoc.name == name))
        if row:
            logger.info("文档已存在 id={} name={} — 跳过创建", row.id, name)
            return row
        doc = KnowledgeDoc(
            name=name,
            category=category,
            file_type="txt",
            file_url="",
            status="pending",
            chunk_count=0,
            enabled=True,
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
        logger.info("新建文档 id={} name={}", doc.id, name)
        return doc


async def main():
    documents = [
        ("充电桩故障排查手册 v3.2", "故障手册", FAULT_MANUAL),
        ("充电桩安装指南 v2.8", "安装指南", INSTALL_GUIDE),
        ("充电桩日常保养 FAQ", "保养手册", MAINTENANCE_FAQ),
    ]

    async with AsyncSessionLocal() as db:
        total_before = (await db.execute(text("SELECT count(*) FROM kb_doc"))).first()[0]

    for name, category, content in documents:
        doc = await ensure_doc(name, category, content)
        logger.info("开始摄入 doc_id={} name={} ({} chars)", doc.id, name, len(content))
        try:
            result = await ingest_document(doc.id, content)
            async with AsyncSessionLocal() as db2:
                from app.models.db.knowledge import KnowledgeDoc as KD
                d = await db2.scalar(select(KD).where(KD.id == doc.id))
                if d:
                    d.status = "ready"
                    d.chunk_count = result.get("parent_chunks", 0)
                    await db2.commit()
            logger.info("✅ 摄入完成 doc_id={} 父块={} 子块={}",
                        doc.id, result.get("parent_chunks"), result.get("child_vectors_written"))
        except Exception as e:
            logger.error("❌ 摄入失败 doc_id={}: {}", doc.id, e)
            async with AsyncSessionLocal() as db2:
                from app.models.db.knowledge import KnowledgeDoc as KD
                d = await db2.scalar(select(KD).where(KD.id == doc.id))
                if d:
                    d.status = "failed"
                    await db2.commit()

    async with AsyncSessionLocal() as db:
        total_after = (await db.execute(text("SELECT count(*) FROM kb_doc"))).first()[0]
    logger.info("知识库摄入完成：{} → {} 篇文档", total_before, total_after)


if __name__ == "__main__":
    asyncio.run(main())
