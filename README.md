# 深度研究助手 Agent 后端服务

基于 [langgraph-agent-toolkit](https://github.com/AI-Engineering-Stack/langgraph-agent-toolkit) 架构模板二次开发的深度研究助手后端服务。提供 REST + SSE 接口，供个人作品集前端网站调用，实现 AI 自动深度研究、报告生成与执行轨迹可视化。

> 本项目为个人作品集项目 2（项目 1 为 RAG 知识库问答 Demo）。

---

## 一、Fork 来源与原仓库能力

### 原仓库
- **来源**: [langgraph-agent-toolkit](https://github.com/AI-Engineering-Stack/langgraph-agent-toolkit)
- **原仓库核心能力**:
  - 基于 LangGraph 的 Agent 工作流模板
  - FastAPI 后端服务骨架
  - Streamlit 本地调试 UI
  - OpenAI 模型接入
  - LlamaGuard 安全审核模块
  - 基础的 thread_id 会话机制

### 我方二次开发能力
在原模板基础上进行了以下改造（代码中以 `【我方新增】` / `【我方改造】` 注释标记）：

| 改造点 | 说明 |
|--------|------|
| **LLM 替换** | 移除 OpenAI 强依赖，改用 DeepSeek（OpenAI 兼容接口），通过 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 环境变量配置 |
| **安全模块移除** | 删除/注释 LlamaGuard 安全审核模块，避免额外密钥依赖 |
| **搜索工具替换** | 原模板使用 Tavily，此处替换为 AnySearch REST API，通过 `ANYSEARCH_API_KEY` 环境变量配置（支持匿名免费额度） |
| **深度研究工作流** | 实现完整研究流程：规划→搜索→判断(循环)→撰写→自检，含最大循环轮次防死循环 |
| **Trace 执行轨迹** | 扩展 Graph State 增加 `trace` 字段，记录每步节点名、思考内容、工具调用与返回结果，供前端可视化 |
| **Reviewer 自检节点** | 新增可选 Reviewer 节点，对生成报告做校验补全，通过 `ENABLE_REVIEWER` 开关控制 |
| **SSE 流式接口** | 优先使用 SSE 流式输出，支持前端打字机效果 + 实时 trace 推送 |
| **Trace 查询接口** | 新增 `GET /api/trace/{thread_id}` 获取完整执行轨迹 |
| **报告导出接口** | 新增 `GET /api/report/{thread_id}` 导出 Markdown 报告 |
| **统一异常处理** | 结构化 JSON 错误响应，LLM 失败/搜索限流/参数错误分类处理，不暴露内部堆栈 |
| **分层架构** | 配置层 / Agent 业务层 / Graph 定义层 / HTTP 接口层 / 数据 Schema 层严格解耦 |
| **Docker 部署** | 提供 Dockerfile + docker-compose.yml，支持容器化部署 |
| **环境变量管理** | 所有密钥、模型参数、行为开关全部通过环境变量读取，提供 `.env.example` |

---

## 二、项目结构

```
langgraph-diy/
├── app/
│   ├── __init__.py
│   ├── config.py              # 【配置层】环境变量读取，全局 Settings 单例
│   ├── schemas.py             # 【数据层】请求/响应/Trace Pydantic 模型
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── state.py           # 【Agent层】Graph State 定义（含 trace 扩展）
│   │   ├── tools.py           # 【Agent层】AnySearch 搜索工具封装
│   │   ├── nodes.py           # 【Agent层】业务节点：planner/search/judge/writer/reviewer
│   │   └── graph.py           # 【Graph层】工作流组装、条件边、checkpoint 编译
│   └── api/
│       ├── __init__.py
│       ├── main.py            # 【HTTP层】FastAPI 入口，中间件与异常处理器注册
│       ├── routes.py          # 【HTTP层】路由定义：SSE流式/trace查询/报告导出
│       └── exceptions.py      # 【HTTP层】统一异常处理，结构化错误响应
├── checkpoints/               # LangGraph checkpoint 存储目录（运行时生成）
├── streamlit_app.py           # 本地调试 UI（仅开发用，不对外上线）
├── .env.example               # 环境变量配置示例
├── .gitignore
├── requirements.txt           # Python 依赖
├── Dockerfile                 # Docker 镜像构建
├── docker-compose.yml         # Docker Compose 编排
└── README.md                  # 本文件
```

---

## 三、环境变量配置

复制 `.env.example` 为 `.env` 并填入真实值：

```bash
cp .env.example .env
```

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `LLM_BASE_URL` | LLM 接口地址（DeepSeek OpenAI 兼容） | `https://api.deepseek.com/v1` |
| `LLM_API_KEY` | LLM API 密钥（必填） | - |
| `LLM_MODEL` | 模型名称 | `deepseek-chat` |
| `ANYSEARCH_API_KEY` | AnySearch 搜索 API 密钥（可选，不填则匿名免费额度） | - |
| `ANYSEARCH_MAX_RESULTS` | 每次搜索返回结果数 | `5` |
| `MAX_SEARCH_ROUNDS` | 最大搜索循环轮次（防死循环） | `5` |
| `ENABLE_REVIEWER` | 是否启用 Reviewer 自检节点 | `true` |
| `APP_HOST` | 服务监听地址 | `0.0.0.0` |
| `APP_PORT` | 服务监听端口 | `8001` |
| `DEBUG` | 调试模式开关 | `false` |

---

## 四、本地运行

### 前置要求
- Python 3.11+
- 有效的 DeepSeek API Key
- 有效的 AnySearch API Key（可选，不填则使用匿名免费额度）

### 步骤

```bash
# 1. 克隆项目并进入目录
cd langgraph-diy

# 2. 创建虚拟环境
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env 填入 LLM_API_KEY 和 TAVILY_API_KEY

# 5. 启动 FastAPI 后端
uvicorn app.api.main:app --reload --host 0.0.0.0 --port 8001

# 6.（可选）启动 Streamlit 本地调试工具（另开终端）
streamlit run streamlit_app.py
```

启动后访问：
- API 文档: http://localhost:8001/docs
- 健康检查: http://localhost:8001/api/health
- Streamlit 调试面板: http://localhost:8501

---

## 五、Docker 部署

### 使用 Docker Compose（推荐）

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env 填入密钥

# 2. 构建并启动
docker-compose up -d --build

# 3. 查看日志
docker-compose logs -f

# 4. 停止服务
docker-compose down
```

### 使用 Docker 直接运行

```bash
# 构建镜像
docker build -t research-agent .

# 运行容器
docker run -d \
  --name research-agent \
  -p 8001:8001 \
  --env-file .env \
  -v $(pwd)/checkpoints:/app/checkpoints \
  research-agent
```

---

## 六、API 接口说明

### 1. SSE 流式研究接口

**POST** `/api/research/stream`

发起深度研究，通过 SSE 实时推送执行轨迹和报告。

**请求体:**
```json
{
  "topic": "LangGraph 在企业级 Agent 中的应用实践",
  "thread_id": "可选，多轮对话保持一致"
}
```

**SSE 事件类型:**

| event | 说明 | data 字段 |
|-------|------|-----------|
| `trace` | 某个节点执行完成 | `node_name`, `thought`, `tool_name`, `tool_input`, `tool_output`, `timestamp` |
| `report` | 报告生成完成 | `node`, `report`（Markdown 文本） |
| `done` | 整个研究流程结束 | `thread_id` |
| `error` | 执行过程中发生错误 | `code`, `message`, `detail` |

**前端调用示例（JavaScript）:**
```javascript
const response = await fetch('/api/research/stream', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ topic: '你的研究主题' }),
});

const reader = response.body.getReader();
const decoder = new TextDecoder();
let eventType = '';

while (true) {
  const { done, value } = await reader.read();
  if (done) break;

  const lines = decoder.decode(value).split('\n');
  for (const line of lines) {
    if (line.startsWith('event:')) {
      eventType = line.slice(6).trim();
    } else if (line.startsWith('data:')) {
      const data = JSON.parse(line.slice(5));
      if (eventType === 'trace') {
        // 渲染执行轨迹节点
        console.log('节点:', data.node_name, data.thought);
      } else if (eventType === 'report') {
        // 渲染报告（打字机效果）
        renderReport(data.report);
      } else if (eventType === 'done') {
        console.log('完成, thread_id:', data.thread_id);
      } else if (eventType === 'error') {
        console.error('错误:', data.message);
      }
    }
  }
}
```

### 2. 获取完整 Trace

**GET** `/api/trace/{thread_id}`

获取指定会话的完整执行轨迹数据，用于页面刷新后恢复历史轨迹。

**响应:**
```json
{
  "thread_id": "abc123",
  "trace": [
    {
      "node_name": "planner",
      "thought": "围绕主题生成了 4 个搜索关键词...",
      "tool_name": null,
      "tool_input": null,
      "tool_output": null,
      "timestamp": "2026-08-24T10:00:00.000000"
    }
  ]
}
```

### 3. 导出研究报告

**GET** `/api/report/{thread_id}`

导出指定会话的最终研究报告为 Markdown 文本。

**响应:**
```json
{
  "thread_id": "abc123",
  "report": "# 研究报告标题\n\n## 概述\n..."
}
```

### 4. 健康检查

**GET** `/api/health`

```json
{ "status": "ok", "service": "research-agent-backend" }
```

---

## 七、Agent 工作流说明

```
                    ┌──────────────────────────────────┐
                    │                                  │
                    ▼                                  │
START → planner → search → judge ──(信息不足)──→ search
                              │
                              └──(信息充足/达最大轮次)→ writer → reviewer(可选) → END
```

**节点说明:**

1. **planner（规划）**: 拆解研究主题，生成 3-5 个搜索关键词
2. **search（搜索）**: 对关键词逐一调用 AnySearch 网页搜索，累积结果
3. **judge（判断）**: 评估信息是否足够；不足则生成新关键词继续搜索，达到 `MAX_SEARCH_ROUNDS` 强制停止
4. **writer（撰写）**: 基于搜索结果生成 Markdown 研究报告，附带来源引用
5. **reviewer（自检，可选）**: 校验报告结构完整性和引用覆盖度，必要时补全

---

## 八、错误码说明

| 错误码 | HTTP 状态 | 说明 |
|--------|-----------|------|
| `PARAM_ERROR` | 400 | 请求参数错误（如主题为空） |
| `NOT_FOUND` | 404 | 会话不存在或报告尚未生成 |
| `LLM_ERROR` | 502 | LLM 服务调用失败 |
| `SEARCH_RATE_LIMITED` | 502 | 搜索服务限流或不可用 |
| `INTERNAL_ERROR` | 500 | 服务内部未知错误 |

所有错误响应格式统一为:
```json
{
  "code": "ERROR_CODE",
  "message": "面向用户的友好错误信息",
  "detail": "可选补充说明（不含堆栈）"
}
```

---

## 九、开发说明

### 编码规范
- **KISS 原则**: 保持简单，拒绝过度封装和抽象
- **分层解耦**: 配置层 / Agent 业务层 / Graph 层 / HTTP 层 / Schema 层严格分离
- **HTTP 层不写 Agent 业务**: `routes.py` 只处理请求响应，Agent 逻辑全在 `app/agent/`
- **Agent 内部不处理 HTTP**: `nodes.py` / `graph.py` 不感知 HTTP 存在
- **密钥零硬编码**: 所有配置通过环境变量读取
- **中文注释**: 复杂逻辑增加中文功能注释，描述意图而非翻译代码

### 新增/修改代码标记
- `【我方新增】`: 原模板没有，二次开发新增的功能
- `【我方改造】`: 基于原模板代码修改的部分
- 原模板代码保留原有风格，不做无谓重构

---

## 十、许可证

本项目基于原仓库许可证进行二次开发，仅供个人作品集展示使用。
