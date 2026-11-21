# 充电桩 RAG+Agent 智能客服平台｜最终版完整技术选型方案
> 项目定位：**B端内部运营坐席平台**，面向客服、运营、管理员；业务能力：产品选型咨询、安装条件评估、故障问答、订单状态查询、AI自动报价、工单流转、知识库管理、人工协同。
> 核心约束：前端 Element Plus、RAG 采用**父子分块策略**、LLM 固定 DeepSeek；技术底座：Vue3+TS + FastAPI + LangGraph + Milvus
> 适用：方案汇报、立项文档、开发基线

## 一、整体架构总览
```
前端（Vue3 + TS + Element Plus）
        ↓ HTTP / SSE / WebSocket
后端服务（Python FastAPI）
├─ 权限与会话网关
├─ LangGraph Agent调度层（意图识别、分支路由、工具调用）
├─ RAG检索层（LangChain + 父子分块检索）
├─ 业务模块：会话中心 / 知识库 / 报价中心 / 工单中心
├─ 异步任务调度（文档向量化、PDF报价生成）
        ↓
存储层：MySQL 8.0 + Redis 7.2 + Milvus + MinIO + RabbitMQ
        ↓
大模型层：DeepSeek（deepseek-chat / deepseek-reasoner）
Embedding：bge-large-zh-v1.5
```

---

## 二、前端技术选型（Vue3 + TypeScript + Element Plus）
| 分类 | 组件 | 选型说明 |
| ---- | ---- | ---- |
| 基础框架 | Vue3 + TypeScript | 组合式API，强类型约束，适配复杂后台表单、流式对话渲染 |
| 构建工具 | Vite | 开发热更新、生产打包，B端后台工程标准方案 |
| UI组件库 | Element Plus | 统一UI，启用原生暗色主题；自定义主题色：主色青绿`#00c48c`，辅助蓝`#1677ff`；菜单、表格、表单、上传、抽屉、标签、步骤组件全覆盖 |
| 状态管理 | Pinia | 模块化拆分：会话Store、知识库Store、工单Store、全局配置Store |
| 路由 | Vue Router 4 | 权限路由，RBAC控制菜单（管理员/运营/坐席） |
| 网络请求 | Axios + EventSource | Axios处理普通接口；EventSource封装SSE，实现AI流式输出 |
| 图表可视化 | ECharts | 首页大屏、会话趋势、意图分布、RAG命中率、工单状态统计图表 |
| 文档预览 | Viewer.js + MarkdownIt | PDF、Markdown预览，RAG溯源文档展示 |
| 样式方案 | SCSS + CSS变量 | 统一深色主题，支持玻璃拟态页面风格，和炫酷首页视觉统一 |
| 图标 | Element Plus Icon + Iconify | 科技风图标，适配菜单、卡片、状态标识 |
| 导出工具 | jsPDF + XLSX | 报价单PDF导出、工单/会话记录Excel导出 |
| 部署 | Nginx | 静态资源托管、gzip压缩、history路由、HTTPS代理 |

> 页面清单：平台首页大屏、会话中心、知识库管理、报价中心、工单中心、系统设置、坐席工作台

---

## 三、后端技术选型（Python FastAPI）
| 分类 | 组件 | 选型说明 |
| ---- | ---- | ---- |
| Web服务框架 | FastAPI + Uvicorn | 原生async异步，完美支持SSE长连接；自动OpenAPI接口文档、Pydantic类型校验 |
| Agent编排引擎 | LangGraph | 状态机编排Agent链路，分支流转：意图识别 → RAG检索 → 工具调用 → 回答合成 → 转人工；记录每一步节点链路，前端可视化Agent执行流程 |
| RAG应用框架 | LangChain | 文档加载、分块、Embedding调用、检索组装、提示词封装，和LangGraph深度打通 |
| 文档解析 | LlamaParse + PyPDF2 + python-docx + PaddleOCR | 解析PDF、Word、图片图纸；OCR识别故障照片、安装施工图 |
| 参数校验 | Pydantic v2 | Agent工具入参、出参强结构化校验；报价、工单、订单查询参数校验 |
| 鉴权认证 | python-jose + passlib | JWT鉴权，RBAC权限模型，三级角色隔离 |
| 异步任务队列 | Celery + RabbitMQ | 处理耗时任务：批量文档父子分块&向量化、AI报价PDF生成、工单消息推送，不阻塞SSE会话 |
| 日志框架 | Loguru | 结构化日志，记录query、检索片段、工具调用、LLM入参输出，用于Bad Case复盘 |
| 接口限流 | slowapi + Redis | 防止大模型API超限、高频请求冲击 |
| 单元测试 | Pytest | 接口测试、Agent节点测试、检索召回效果测试 |
| 部署方式 | Docker | 容器化打包，多实例水平扩展；SSE会话由Redis共享会话状态 |

### Agent内置工具集
1. `tool_query_product`：充电桩产品参数、价格、规格查询
2. `tool_install_evaluate`：安装条件评估，校验车位、电表、物业、线路条件
3. `tool_query_order`：订单、安装施工进度查询
4. `tool_generate_quote`：根据配置自动生成结构化报价方案
5. `tool_create_ticket`：创建安装/售后报修工单
6. `tool_transfer_human`：会话转接人工坐席，同步全部对话上下文

---

## 四、RAG 父子分块方案（重点）
> 策略：**子块用于向量检索，父块用于上下文组装**，解决大块检索召回不准、小块语义断裂的痛点
1. **父块（上下文块）**
    - 大小：600 ~ 1000 token
    - 作用：保留完整章节语义、表格、条款，最终送入DeepSeek LLM做回答生成
    - 存储：父块原文存入MySQL + MinIO，每条父块分配唯一`parent_id`
2. **子块（检索块）**
    - 大小：120 ~ 256 token，设置重叠窗口（20%）
    - 作用：向量化后存入Milvus，用于向量相似度召回
    - 元数据：子块绑定`parent_id`、文档ID、标签、章节名称
3. **检索链路**
    用户提问 → 向量化 → Milvus召回Top-K子块 → 根据`parent_id`聚合去重，拿到对应的父块 → 父块内容拼接进Prompt交给DeepSeek → 子块用于溯源展示
4. **特殊文档处理**
    - 故障码、参数表格：单独抽取为结构化子块，附加关键词索引
    - FAQ：单条FAQ作为独立父块，子块为问题文本
5. 检索评估指标：Hit@5、RAGAS，后台可视化展示检索质量

---

## 五、大模型 & Embedding 选型
### 5.1 LLM：DeepSeek（固定）
- 主模型：`deepseek-chat`
  用途：日常问答、故障解答、产品咨询、对话回复
- 推理模型：`deepseek-reasoner`
  用途：复杂安装评估、多条件报价方案推理、复杂投诉梳理
- 接入方式：OpenAI兼容接口，后端统一封装LLM Client
- 部署模式：
  - 云上：直接调用DeepSeek官方API（快速上线）
  - 私有化：vLLM部署DeepSeek权重，内网调用，数据不出域
> 提示词统一托管在MySQL，系统设置页面在线编辑，无需重启服务

### 5.2 Embedding向量模型
- 模型：`bge-large-zh-v1.5`（中文行业文档召回效果最优）
- 向量维度：1024
- 部署：可调用Embedding接口，或独立部署TGI服务私有化

---

## 六、数据存储选型
| 存储组件 | 版本 | 核心用途 |
| ---- | ---- | ---- |
| MySQL 8.0 | 8.0+ | 业务主库：坐席账号、会话记录、父块文本、报价单、工单、产品SKU、报价规则、权限配置、提示词 |
| Redis 7.2 | 7.2+ | SSE会话缓存、对话上下文、接口限流、热点产品缓存、在线坐席状态、分布式锁 |
| Milvus | 2.4+ | 向量数据库：存储子块Embedding向量；支持过滤检索、向量距离排序、集群扩容；开发阶段可替换FAISS |
| MinIO | 最新稳定版 | 对象存储：原始知识库PDF/Word、报价PDF、图纸、故障截图、工单附件 |
| RabbitMQ | 3.12+ | 消息队列：异步任务分发、工单通知、坐席消息推送，解耦耗时任务 |

> 可选增强：Elasticsearch，用于故障码、产品型号关键词检索，实现【向量检索+关键词检索】混合召回

---

## 七、中间件 & 可观测 & 运维
| 组件 | 用途 |
| ---- | ---- |
| Docker Compose | 开发、测试环境一键拉起整套服务 |
| Kubernetes | 生产集群、高可用部署（可选） |
| Prometheus + Grafana | 监控大盘：接口QPS、SSE连接数、LLM调用耗时、Milvus检索耗时、错误率 |
| OpenTelemetry | 全链路追踪：用户请求 → Agent节点 → RAG检索 → LLM调用 → 工具调用，定位慢链路 |
| Loki | 日志聚合，按会话ID检索全链路日志 |

---

## 八、安全规范
1. 数据脱敏：手机号、地址等隐私信息自动脱敏，日志不存储明文敏感信息
2. Prompt安全：输入过滤、防提示注入校验
3. 权限隔离：RBAC三级权限，知识库目录权限隔离
4. 传输安全：Nginx HTTPS，私有化场景增加IP白名单
5. 备份策略：MySQL定时备份、Milvus向量快照、MinIO对象版本备份

---

## 九、迭代版本规划
### V1.0（基线版本，本方案落地）
B端坐席工作台，父子分块RAG、DeepSeek LLM、SSE流式对话、知识库管理、AI报价、工单流转、基础数据统计
### V1.1（迭代增强）
VLM多模态能力，支持上传故障图片识别；对接充电桩IoT平台，读取桩实时状态、故障码
### V1.2（智能优化）
问答评价闭环、Bad Case自动归集、知识库优化推荐、自动评估RAG效果

---

## 十、Docker Compose 服务清单
```
- vue-frontend（Element Plus 前端，Nginx托管）
- fastapi-backend
- mysql:8.0
- redis:7.2
- milvus:2.4
- minio
- rabbitmq:3.12
```

如果你需要，我可以继续输出配套交付物：
1. Mermaid架构拓扑图
2. MySQL数据库DDL表结构
3. FastAPI+LangGraph工程目录骨架
4. 父子分块RAG核心代码片段