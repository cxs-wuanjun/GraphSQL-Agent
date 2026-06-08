# 📊 GraphSQL-Agent - 智能数据分析与 Text2SQL 工作流平台

[![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-orange?style=for-the-badge)](https://github.com/langchain-ai/langgraph)
[![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?style=for-the-badge&logo=Streamlit&logoColor=white)](https://streamlit.io/)
[![LLM](https://img.shields.io/badge/Model-Qwen--Plus-6347D9?style=for-the-badge)](https://help.aliyun.com/zh/dashscope/developer-reference/what-is-dashscope)

## 🌟 项目简介

**GraphSQL-Agent** 是一个通用型的高级智能数据分析智能体（Data Agent）。它不仅实现了从自然语言到 SQL 的精准转化，更通过 **LangGraph** 构建了具备逻辑推理与自我纠错（Self-Reflection）能力的工作流。系统能够自主完成从“数据查询 -> 统计分析 -> 专业图表渲染”的全链路数据探索任务，彻底解决大模型在处理结构化数据时容易产生的“幻觉”与代码运行错误问题。

无论您接入的是电商交易、物流仓储还是运营看板数据，只要配置好本地 SQLite 数据库，GraphSQL-Agent 就能无缝接管您的数据分析需求。

---

## 🏗️ 核心架构与技术实现 (Technical Depth)

项目不再采用简单的线性 Prompt 调用，而是基于 **状态机 (Finite State Machine)** 思想，通过 LangGraph 实现复杂任务的编排。

### 1. 基于 LangGraph 的状态管理 (`GraphState`)
系统的核心是一个动态流转的 `GraphState` 对象。与传统的无状态 API 调用不同，`GraphState` 在各个节点间持久化并传递以下关键上下文：
-   **Structured Data**: 存储 SQL 执行后的 `DataFrame` 对象。
-   **Execution Metadata**: 记录当前重试次数（`current_retry`）、错误日志（`sql_query_error`）及可视化方案（`visualization_plan`）。
-   **Conversation Flow**: 维护多轮对话的语义边界，确保 Agent 知道当前处于“查询阶段”还是“反思修正阶段”。

### 2. 双重反思自纠错机制 (Dual-Reflection Implementation)
这是本项目最核心的工程化亮点，旨在实现**零人工干预**的代码修复。

#### A. SQL 反思闭环 (`SQLReflector`)
-   **检测机制**：在 `execute_sql_node` 中，系统会精准捕获 SQLite 抛出的任何异常（如：语法错误、列名不存在、数据类型不兼容）。
-   **反思逻辑**：当检测到错误时，系统不直接报错，而是将 **[原始问题] + [当前库 Schema] + [报错 SQL] + [错误堆栈信息]** 重新组装并喂回给 LLM。
-   **修正策略**：LLM 扮演“高级 DBA”，通过分析 Schema 发现列名拼写错误或业务逻辑漏洞，输出修正后的 SQL 并重新进入执行节点。系统默认支持多轮迭代修正。

#### B. 可视化代码反思闭环 (`VizCodeReflector`)
-   **隔离执行**：生成的 Matplotlib 数据可视化代码在安全的 `exec()` 环境中运行。
-   **运行监控**：系统实时监控代码是否成功生成了图表文件（如 `chart.png`）。如果发生运行时错误（RuntimeError）或未产生图像，立刻触发反思。
-   **反馈链条**：系统会将 Python 的 `Traceback` 信息原封不动地抛给模型，指导其修正诸如“索引越界”、“字体缺失”或“数据列类型冲突”等工程报错。

### 3. 智能可视化决策路径
系统在生成 Python 代码前，会先经过数据分析和企划节点：
1.  **数据采样**：提取结果集的前 5 行及 `df.info()` 信息。
2.  **多维度分析**：LLM 自动分析数据的分布特征并匹配最佳图表：
    -   *包含时间戳序列？* -> 推荐 **折线图 (Line Chart)**。
    -   *分类数值对比明显？* -> 推荐 **柱状图 (Bar Chart)**。
    -   *涉及部分与整体比例？* -> 推荐 **饼图 (Pie Chart)**。
3.  **方案锁定**：模型预先输出包含标题、轴标签、颜色建议的可视化方案，随后严格指导代码生成节点进行精准绘图。

---

## 🚦 项目执行全流程 (Detailed Workflow)

```mermaid
graph TD
    User([用户自然语言提问]) --> Intent[意图识别: 判定是业务查询还是通用对话]
    
    subgraph "Text-to-SQL 闭环"
    Intent -- 业务查询 --> SQLGen[SQL 智能生成: 动态注入最新 Table Schema]
    SQLGen --> SQLExec[SQL 执行: 操作本地 SQLite 数据库]
    SQLExec -- 失败: 捕获报错 --> SQLReflect[SQLReflector: LLM 反思并修正代码]
    SQLReflect --> SQLExec
    end
    
    SQLExec -- 成功 --> Insight[数据分析: 提取 DataFrame 特征与统计摘要]
    
    subgraph "可视化代码闭环"
    Insight --> VizPlan[可视化策划: 自动选型图表类型]
    VizPlan --> CodeGen[Python 代码生成: 构建绘图指令]
    CodeGen --> CodeExec[代码执行: 生成图表图像]
    CodeExec -- 失败: 捕获 Traceback --> VizReflect[VizCodeReflector: LLM 修复运行错误]
    VizReflect --> CodeExec
    end
    
    CodeExec -- 成功 --> UI[Streamlit UI 渲染: 展示文本 + SQL + 图表]
    Intent -- 闲聊 --> Chat[对话节点]
    Chat --> UI
```

---

## 🛠️ 技术栈深度解析

| 模块 | 技术选型 | 深度价值 |
| :--- | :--- | :--- |
| **逻辑编排** | **LangGraph** | 将大模型生成的不确定性封装在严谨的、确定的状态机流转图中。 |
| **交互与展现** | **Streamlit** | 提供沉浸式的 Chat 对话与数据图表实时渲染界面。 |
| **推理模型** | **LLM (默认 Qwen-Plus)** | 利用其强大的代码生成与逻辑遵循能力，确保 SQL 与绘图脚本的合规性。 |
| **持久化层** | **SQLite + Pandas** | 提供本地高性能的数据查询与 DataFrame 内存级数据操作引擎。 |
| **自愈系统** | **Custom Reflection Logic** | 通过“执行-报错-反思-修正”沙箱闭环，将全自动任务的成功率从基准线提升至接近 100%。 |

---

## 📋 快速开始 (Quick Start)

### 1. 环境准备
确保您的 Python 版本 >= 3.9，并安装依赖。
配置大模型 API 密钥。复制 `.env.example` 并重命名为 `.env`，填入您的密钥：
```env
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL=qwen-plus
```

### 2. 数据库配置
您可以准备自己的 SQLite 数据库文件，并替换/重命名为 `backend/db/my_database.db`。系统具备 **动态 Schema 注入** 能力，无论您的表结构是什么样，Agent 都能在首次对话前自动解析您的数据字典。

### 3. 运行项目
在项目根目录执行以下命令启动 Web UI：
```bash
python -m streamlit run backend/app_vis.py
```

---

## 🎯 总结

**GraphSQL-Agent** 不仅仅是一个“聊天的数据库客户端”，它是一个具备**自我进化与自愈能力**的数据工程师。它展示了如何通过先进的 Agent 架构，将大语言模型的泛化推理能力与传统数据库工程、Python 科学计算完美融合，为您提供开箱即用的自动化数据洞察体验。
