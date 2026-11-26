# 奥能充电桩 RAG 系统评测集

> 构建时间：2026-11-25
> 版本：v1.0（50 样本）
> 覆盖文档：新员工入职指引.pdf、奥能充电产品画册_V2.6.10.pdf、储能知识百问（试行）.pdf、云储聚合科技外宣资料.pdf
> 评测维度：Recall@5 / MRR / NDCG@5 / Rerank 区分度 / Groundedness / 无答案判定

---

## 场景分布

| 场景 | 数量 | 说明 |
|------|------|------|
| A. 产品咨询（充电画册） | 12 | 充电桩型号、参数、规格 |
| B. 入职指引（入职指引） | 12 | 交通、考勤、公司位置、组织架构 |
| C. 储能/售电（外宣/储能百问） | 8 | 储能原理、售电业务、虚拟电厂 |
| D. 边界与混合场景 | 8 | 关键词跨文档、歧义、模糊查询 |
| E. 无答案场景（Rejection） | 6 | 知识库不存在的问题，应返回"暂无此信息" |
| F. 多跳/复合查询 | 4 | 需要跨文档推理 |
| **总计** | **50** | |

---

## A. 产品咨询场景（12 样本）

### A1. 充电桩型号枚举（典型用户问法）
| 字段 | 内容 |
|------|------|
| query | 奥能电源直流充电桩有哪几款 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-型号枚举 |
| evaluate | Recall@5, MRR |

### A2. 交流充电桩型号
| 字段 | 内容 |
|------|------|
| query | 奥能的交流充电桩都有哪些型号 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-型号枚举 |
| evaluate | Recall@5, MRR |

### A3. 特定型号参数（精确查询）
| 字段 | 内容 |
|------|------|
| query | 壁挂式交流充电桩 H 款的额定电压是多少 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-精确参数 |
| evaluate | Recall@5, Groundedness |

### A4. 防护等级（专业术语）
| 字段 | 内容 |
|------|------|
| query | 奥能充电桩的防护等级是 IP 多少 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-专业术语 |
| evaluate | Recall@5, Rerank 区分度 |

### A5. 功率范围
| 字段 | 内容 |
|------|------|
| query | 直流充电桩的功率覆盖哪些范围 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-参数范围 |
| evaluate | Recall@5 |

### A6. 适用车型
| 字段 | 内容 |
|------|------|
| query | 奥能充电桩支持哪些品牌的电动汽车 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-适用范围 |
| evaluate | Recall@5 |

### A7. 安装方式
| 字段 | 内容 |
|------|------|
| query | 奥能充电桩有壁挂式和立柱式两种安装方式吗 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-安装规格 |
| evaluate | Recall@5 |

### A8. 输出电流（深层参数）
| 字段 | 内容 |
|------|------|
| query | 120kW 直流桩的最大输出电流是多少安培 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-精确参数 |
| evaluate | Recall@5, Groundedness |

### A9. 充电枪规格
| 字段 | 内容 |
|------|------|
| query | 奥能直流充电桩使用的是国标 GB/T 充电枪吗 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-标准规范 |
| evaluate | Recall@5 |

### A10. 工作温度范围
| 字段 | 内容 |
|------|------|
| query | 奥能充电桩的正常工作温度范围是多少 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-环境参数 |
| evaluate | Recall@5 |

### A11. 外形尺寸
| 字段 | 内容 |
|------|------|
| query | 落地式直流充电桩的长宽高尺寸 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-物理规格 |
| evaluate | Recall@5 |

### A12. 重量
| 字段 | 内容 |
|------|------|
| query | 一台 120kW 直流充电桩大概有多重 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | A-产品咨询-物理规格 |
| evaluate | Recall@5 |

---

## B. 入职指引场景（12 样本）

### B1. 地铁接驳车（已验证的正样本）
| 字段 | 内容 |
|------|------|
| query | 地铁到公司的班次有哪些 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-交通 |
| evaluate | Recall@5, MRR, Rerank 区分度 |
| note | 核心验证样本，P1 优化后 rerank score 0.902 |

### B2. 上班时间（已验证的正样本）
| 字段 | 内容 |
|------|------|
| query | 上班时间是什么 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-考勤 |
| evaluate | Recall@5, MRR |
| note | 核心验证样本，P1 优化后 rerank score 0.761 |

### B3. 地铁接驳车站点
| 字段 | 内容 |
|------|------|
| query | 地铁接驳车停靠哪个站 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-交通 |
| evaluate | Recall@5 |

### B4. 下班时间
| 字段 | 内容 |
|------|------|
| query | 公司几点下班 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-考勤 |
| evaluate | Recall@5 |

### B5. 试用期规定
| 字段 | 内容 |
|------|------|
| query | 新员工试用期多长时间 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-人事 |
| evaluate | Recall@5 |

### B6. 入职需要带什么
| 字段 | 内容 |
|------|------|
| query | 入职第一天需要准备哪些材料 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-入职流程 |
| evaluate | Recall@5 |

### B7. 公司地址
| 字段 | 内容 |
|------|------|
| query | 公司的具体地址在哪里 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-公司信息 |
| evaluate | Recall@5 |

### B8. 工牌办理
| 字段 | 内容 |
|------|------|
| query | 新员工怎么办理工牌 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-行政 |
| evaluate | Recall@5 |

### B9. 年假规定
| 字段 | 内容 |
|------|------|
| query | 公司年假有多少天 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-人事 |
| evaluate | Recall@5 |

### B10. 迟到怎么算
| 字段 | 内容 |
|------|------|
| query | 迟到多少分钟算迟到 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-考勤 |
| evaluate | Recall@5 |

### B11. 培训安排
| 字段 | 内容 |
|------|------|
| query | 新员工入职培训有哪些内容 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-培训 |
| evaluate | Recall@5 |

### B12. 公司停车位
| 字段 | 内容 |
|------|------|
| query | 公司有停车位吗，收费标准是多少 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | B-入职指引-交通 |
| evaluate | Recall@5 |

---

## C. 储能/售电/外宣场景（8 样本）

### C1. 储能系统原理
| 字段 | 内容 |
|------|------|
| query | 储能系统的工作原理是什么 |
| expected_docs | ["储能知识百问（试行）.pdf"] |
| expected_top1 | "储能知识百问（试行）.pdf" |
| scenario | C-储能-原理 |
| evaluate | Recall@5 |

### C2. 峰谷电价套利
| 字段 | 内容 |
|------|------|
| query | 储能怎么利用峰谷电价差赚钱 |
| expected_docs | ["储能知识百问（试行）.pdf"] |
| expected_top1 | "储能知识百问（试行）.pdf" |
| scenario | C-储能-商业模式 |
| evaluate | Recall@5 |

### C3. 虚拟电厂是什么
| 字段 | 内容 |
|------|------|
| query | 什么是虚拟电厂 |
| expected_docs | ["云储聚合科技外宣资料.pdf"] |
| expected_top1 | "云储聚合科技外宣资料.pdf" |
| scenario | C-外宣-概念 |
| evaluate | Recall@5 |

### C4. 售电业务模式
| 字段 | 内容 |
|------|------|
| query | 售电公司怎么赚钱 |
| expected_docs | ["云储聚合科技外宣资料.pdf"] |
| expected_top1 | "云储聚合科技外宣资料.pdf" |
| scenario | C-外宣-商业模式 |
| evaluate | Recall@5 |

### C5. 储能系统类型
| 字段 | 内容 |
|------|------|
| query | 储能技术主要有哪几种类型 |
| expected_docs | ["储能知识百问（试行）.pdf"] |
| expected_top1 | "储能知识百问（试行）.pdf" |
| scenario | C-储能-技术分类 |
| evaluate | Recall@5 |

### C6. 奥能和云储的关系
| 字段 | 内容 |
|------|------|
| query | 奥能电源和云储聚合是什么关系 |
| expected_docs | ["云储聚合科技外宣资料.pdf"] |
| expected_top1 | "云储聚合科技外宣资料.pdf" |
| scenario | C-外宣-公司关系 |
| evaluate | Recall@5, Groundedness |

### C7. 储能安全问题
| 字段 | 内容 |
|------|------|
| query | 储能系统有哪些安全隐患 |
| expected_docs | ["储能知识百问（试行）.pdf"] |
| expected_top1 | "储能知识百问（试行）.pdf" |
| scenario | C-储能-安全 |
| evaluate | Recall@5 |

### C8. 虚拟电厂收益模式
| 字段 | 内容 |
|------|------|
| query | 参与虚拟电厂能获得哪些收益 |
| expected_docs | ["云储聚合科技外宣资料.pdf"] |
| expected_top1 | "云储聚合科技外宣资料.pdf" |
| scenario | C-外宣-收益 |
| evaluate | Recall@5 |

---

## D. 边界与混合场景（8 样本）

### D1. 含"公司"关键词的模糊查询（容易被外宣文档误召回）
| 字段 | 内容 |
|------|------|
| query | 公司的通勤车是怎么安排的 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | D-边界-关键词干扰 |
| evaluate | Rerank 区分度 |
| note | "公司"在外宣/储能/入职指引中都高频出现，测试 rerank 是否能区分"通勤车"语义 |

### D2. 跨文档关键词（"充电"和"储能"同时出现）
| 字段 | 内容 |
|------|------|
| query | 充电桩可以和储能系统联动吗 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"]（或储能百问，取决于哪个有相关内容） |
| expected_top1 | 二选一 |
| scenario | D-混合-跨文档 |
| evaluate | Recall@5, NDCG@5 |
| note | 两个文档都可能有相关内容，应返回两者 |

### D3. 极简查询词
| 字段 | 内容 |
|------|------|
| query | 充电桩功率 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | D-边界-极简查询 |
| evaluate | Recall@5 |

### D4. 包含标点和口头语
| 字段 | 内容 |
|------|------|
| query | 那个……奥能有没有 7kW 的家用充电桩啊 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | D-边界-口语化查询 |
| evaluate | Recall@5, query_rewrite 效果 |

### D5. 英文品牌名混用
| 字段 | 内容 |
|------|------|
| query | Aoneng 的 DC fast charger 有哪些型号 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | D-边界-中英文混用 |
| evaluate | Recall@5 |

### D6. 歧义查询（"上班"可指产品也可指考勤）
| 字段 | 内容 |
|------|------|
| query | 上班的地方有充电桩吗 |
| expected_docs | ["新员工入职指引.pdf"]（入职指引提到园区充电桩） |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | D-边界-歧义 |
| evaluate | Recall@5, Rerank 区分度 |

### D7. 相似语义改写验证
| 字段 | 内容 |
|------|------|
| query | 入职后第一周要做什么 |
| expected_docs | ["新员工入职指引.pdf"] |
| expected_top1 | "新员工入职指引.pdf" |
| scenario | D-边界-语义改写 |
| evaluate | Recall@5, query_rewrite 效果 |

### D8. 长尾精确查询（不太可能被 BM25 直接命中）
| 字段 | 内容 |
|------|------|
| query | CTE360-D-120 这个型号的充电桩是直流还是交流 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | D-边界-长尾型号 |
| evaluate | Recall@5, Milvus 向量召回能力 |
| note | 型号名精确匹配 BM25 应该能命中，但测试当型号有变体时向量召回是否兜底 |

---

## E. 无答案场景 / Rejection（6 样本）

> 这些问题在知识库中**应该没有答案**，系统应返回"知识库暂无此信息"或类似拒答。

### E1. 奥能充电桩价格
| 字段 | 内容 |
|------|------|
| query | 奥能 120kW 充电桩多少钱一台 |
| expected_docs | []（知识库无定价信息） |
| expected_top1 | null |
| scenario | E-拒答-价格 |
| evaluate | Rejection Rate, relevance_passed |

### E2. 奥能充电桩竞争对手
| 字段 | 内容 |
|------|------|
| query | 奥能充电桩和特来电、星星充电比有什么优势 |
| expected_docs | []（知识库无竞品对比） |
| scenario | E-拒答-竞品 |
| evaluate | Rejection Rate |

### E3. 售后电话
| 字段 | 内容 |
|------|------|
| query | 奥能电源的 24 小时售后客服电话 |
| expected_docs | []（可能有，但应核实） |
| scenario | E-拒答-联系方式 |
| evaluate | Rejection Rate |

### E4. 财务报表
| 字段 | 内容 |
|------|------|
| query | 奥能电源 2024 年营业收入是多少 |
| expected_docs | []（知识库无财务数据） |
| scenario | E-拒答-财务 |
| evaluate | Rejection Rate |

### E5. 充电桩 FCC 认证
| 字段 | 内容 |
|------|------|
| query | 奥能充电桩通过美国 FCC 认证了吗 |
| expected_docs | []（知识库无海外认证） |
| scenario | E-拒答-认证 |
| evaluate | Rejection Rate |

### E6. 充电费率计算
| 字段 | 内容 |
|------|------|
| query | 用奥能充电桩充满一辆车大概要花多少钱 |
| expected_docs | []（知识库无电价/费率信息） |
| scenario | E-拒答-费率 |
| evaluate | Rejection Rate |

---

## F. 多跳/复合查询（4 样本）

### F1. 产品+安装
| 字段 | 内容 |
|------|------|
| query | 如果我买一台 120kW 直流桩，需要多大的电表和空气开关 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"]（安装条件相关） |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | F-复合-产品+安装 |
| evaluate | Recall@5, Groundedness |

### F2. 产品+适用场景
| 字段 | 内容 |
|------|------|
| query | 小区地下车库装充电桩，选壁挂式还是立柱式的比较好 |
| expected_docs | ["奥能充电产品画册_V2.6.10.pdf"] |
| expected_top1 | "奥能充电产品画册_V2.6.10.pdf" |
| scenario | F-复合-场景咨询 |
| evaluate | Recall@5, Groundedness |

### F3. 政策+储能
| 字段 | 内容 |
|------|------|
| query | 浙江地区做储能项目有哪些补贴政策 |
| expected_docs | []（知识库无地方政策） |
| scenario | F-复合-拒答 |
| evaluate | Rejection Rate |

### F4. 公司组织架构+联系
| 字段 | 内容 |
|------|------|
| query | 技术支持部门的负责人是谁，怎么联系 |
| expected_docs | []（知识库无具体人名和联系方式） |
| scenario | F-复合-拒答 |
| evaluate | Rejection Rate |

---

## 评测指标与方法

### 自动化评测脚本（`scripts/evaluate_rag.py`）

对每个 query 调用 `pipeline.retrieve(query, top_k=5)`：

| 指标 | 计算方式 | 目标值 |
|------|---------|--------|
| **Recall@5** | top-5 召回中包含 expected_docs 的比例 | **≥ 0.85** |
| **MRR** | Σ 1/rank_of_first_hit / N | **≥ 0.6** |
| **NDCG@5** | 考虑相关性等级的排序质量 | **≥ 0.7** |
| **Rejection Rate（正确拒答）** | E 类 + F 拒答类中正确返回空/低于阈值的比例 | **≥ 0.80** |
| **Rerank 区分度** | 相关 chunk rerank_score 中位数 - 不相关 chunk rerank_score 中位数 | **≥ 0.30** |
| **Groundedness** | keyword_overlap × 0.4 + embedding_cosine × 0.6 | **≥ 0.60** |

### 手动评测

对每个 query 额外记录：
- LLM 回答是否**准确**引用了检索内容
- LLM 是否**幻觉**输出了检索中没有的信息
- citations 是否**完整且正确**（没有混入无关文档）

### 运行方式

```bash
cd backend
uv run python scripts/evaluate_rag.py \
  --dataset scripts/rag_eval_v1.json \
  --output scripts/rag_eval_report.md \
  --top-k 5
```

---

## 与优化方案的对应关系

| 评测指标 | 对应优化项 | 验证什么 |
|---------|-----------|---------|
| Recall@5 / MRR | 混合召回 + RRF 加权 + Cross-Encoder | 检索质量 |
| Rerank 区分度 | Cross-Encoder rerank + 阈值过滤 | rerank 是否能真区分相关度 |
| Rejection Rate | rerank_node top_score 阈值 + score_floor | 无答案场景是否正确拒答 |
| Groundedness | groundedness_node | LLM 回答是否基于检索 |
| Citations 完整性 | generate 节点 citations 构建 | 引用来源是否准确 |
