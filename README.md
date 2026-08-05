# CodingAgent — AI 编程助手（自研 Agent 框架）

从零实现的 AI 编程助手，**核心 Agent 框架完全自研，不依赖 LangGraph 等 Agent 框架**。能在真实代码仓库里读文件、改代码、跑测试、交付产物。

## 自研框架说明

本项目不依赖任何 Agent 编排框架（如 LangGraph / AutoGen / CrewAI），Agent 核心逻辑全部自研：

| 模块 | 是否自研 | 说明 |
|------|---------|------|
| **ReAct 循环** | ✅ 自研 | Thought → Action → Observation 手动实现 |
| **工具调用** | Function Calling | LLM 通过原生 tools 参数调用工具（bind_tools），无需文本解析 |
| **记忆系统** | ✅ 自研 | MEMORY.md + context.jsonl + log.jsonl 三层 |
| **沙箱隔离** | ✅ 自研 | host / docker 双模式执行器 |
| **定时任务** | ✅ 自研 | events 文件监视器（immediate/one-shot/periodic） |
| **设置管理** | ✅ 自研 | SettingsManager（settings.json 跨会话偏好） |
| **LLM 调用** | 用库 | langchain-openai（统一接口，避免重复造轮子） |
| **工具装饰器** | 用库 | langchain_core 的 @tool（简化 schema 定义） |

**为什么自研**：深入理解 Agent 内核（循环、工具编排、状态管理），而不是只做框架的调用者。这也让我能完全掌控行为、自由扩展。

## 核心特性

- **自研双循环**：外层 follow-up（消息/事件/IM 驱动）+ 内层 ReAct
- **统一 LLM 接口**：4 种后端（openai/qwen/oneapi/ollama），换模型只改环境变量
- **8 个工具**：read / write / edit / bash / ls / grep / find / attach
- **记忆三层**：MEMORY.md（长期）+ context.jsonl（会话）+ log.jsonl（日志）
- **SettingsManager**：settings.json 用户偏好，约束 Agent 行为
- **沙箱隔离**：host / docker 双模式，Agent 无法破坏宿主机
- **HITL 审核**：危险操作确认 + 危险命令白名单
- **自动熔断**：相同调用重复 3 次或连续失败 3 次自动喊停，防止死循环
- **定时任务**：events 系统（immediate / one-shot / periodic）
- **文件交付**：attach 工具把产物复制到 deliverables 目录
- **多前端**：CLI + 飞书 Bot

## 工具列表

| 工具 | 参数 | 用途 |
|------|------|------|
| read | path, offset, limit | 读文件（分页） |
| write | path, content | 写文件（覆盖，需确认） |
| edit | path, old_text, new_text | 精确替换 |
| bash | command, timeout | 执行命令（沙箱） |
| ls | path | 列目录 |
| grep | pattern, glob | 搜索文本 |
| find | pattern | 按文件名查找 |
| attach | path | 交付文件到 deliverables |

## 记忆与设置

| 存储 | 文件 | 内容 | 生命周期 |
|------|------|------|---------|
| 长期记忆 | MEMORY.md | Agent 写的项目经验 | 跨任务 |
| 会话记忆 | sessions/{id}.jsonl | 对话历史 | 会话内 |
| 日志 | log.jsonl | 人类可读历史（可 grep） | 持久 |
| 设置 | settings.json | 用户偏好/行为规则 | 跨任务 |

## Langfuse 可观测性

每次 Agent 执行通过 Langfuse 记录 Trace：

| 记录点 | 内容 |
|--------|------|
| `run()` | agent 根 trace（任务输入/输出/耗时，含完整 Function Calling 链路） |
| `_execute_tool()` | 每次工具调用的参数/结果（作为 run() 的子 span） |

**手动埋点**：通过 `@observe()` 装饰器标注关键节点。`run()` 创建 agent 级根 span，`_execute_tool()` 创建工具子 span。LLM 调用本身在 ReAct 循环内发生，消耗的 token 和耗时体现在 agent 根 trace 中。

```bash
# .env 配置
LANGFUSE_PUBLIC_KEY=pk-lf-xxx
LANGFUSE_SECRET_KEY=sk-lf-xxx
LANGFUSE_HOST=https://cloud.langfuse.com
```

## 快速启动

```bash
# 1. 配置 API Key
cp .env.example .env

# 2. 启动 CLI（指定工作区）
cd CodingAgent
$env:WORKSPACE = "E:\path\to\your\project"
python -m clients.cli

# 3. 输入 auto 开启自动批准，然后发任务
```

### CLI 命令

| 命令 | 作用 |
|------|------|
| `exit` | 退出 |
| `auto` | 切换自动批准 |
| `new` | 清空会话 |
| `event` | 创建定时任务 |
| `set` | 设置偏好（settings.json） |
| `log` | 查看历史日志 |

## 飞书使用

```bash
# 配置飞书 Key 后
$env:WORKSPACE = "E:\path\to\your\project"
python -m clients.feishu
```

飞书里发消息给 Bot 即可让 Agent 干活（自动批准 + 长回复分段）。

## 架构

```
CodingAgent/
├── app/                    ← 核心（自研框架）
│   ├── agent.py           ← 自研 ReAct 双循环
│   ├── llms.py            ← 统一 LLM（4 后端）
│   ├── tools.py           ← 8 工具 + 沙箱 + HITL
│   ├── sandbox.py         ← host/docker 沙箱
│   ├── events.py          ← 定时任务
│   ├── memory.py          ← 三层记忆
│   ├── settings.py        ← SettingsManager
│   ├── prompts.py         ← System Prompt + 工具说明
│   └── config.py          ← 配置
├── clients/               ← 前端
│   ├── cli.py            ← CLI
│   └── feishu.py         ← 飞书 Bot
└── tests/                 ← 评估
    ├── test_eval.py
    └── demo_project/
```

## 评估

```bash
python -m tests.test_eval
```

覆盖 4 类编程任务，每轮自动重置项目到缺陷状态 → Agent 修复 → 脚本化校验：

| 任务 | 考察能力 | 当前结果 |
|------|---------|---------|
| 修复购物车总价 bug | 代码定位 | ✅ |
| 跑通现有测试 | 系统性诊断 | ✅ |
| 实现折扣功能 | 需求→实现 | ✅ |
| 重构 + 补测试 | 代码质量意识 | ✅ |

最新评估：**4/4 全部通过**（deepseek-v4-flash，2026-08-05）。
