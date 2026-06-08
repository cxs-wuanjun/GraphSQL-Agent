# 📊 Nanjing Traffic Text2SQL - 南京交通智能数据分析平台 (深度技术解析)

[![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-orange?style=for-the-badge)](https://github.com/langchain-ai/langgraph)
[![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?style=for-the-badge&logo=Streamlit&logoColor=white)](https://streamlit.io/)
[![LLM](https://img.shields.io/badge/Model-Qwen--Plus-6347D9?style=for-the-badge)](https://help.aliyun.com/zh/dashscope/developer-reference/what-is-dashscope)

## 🌟 项目简介

**Nanjing Traffic Text2SQL** 是一个专注于垂直领域（南京交通）的高级智能 Data Agent。它不仅实现了从自然语言到 SQL 的转化，更通过 **LangGraph** 构建了具备逻辑推理与自我纠错能力的工作流。系统能够自主完成从数据查询、统计分析到专业图表渲染的全链路任务，直接解决大模型在处理结构化数据时容易产生的“幻觉”与代码运行错误问题。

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
-   **检测机制**：在 `execute_sql_node` 中，系统会捕获 SQLite 抛出的任何异常（如：语法错误、列名不存在、数据类型不兼容）。
-   **反思逻辑**：当检测到错误时，系统不直接报错，而是将 **[原始问题] + [当前库 Schema] + [报错 SQL] + [错误堆栈信息]** 重新组装并喂回给 LLM。
-   **修正策略**：LLM 扮演“高级 DBA”，通过分析 Schema 发现列名拼写错误或 JOIN 逻辑漏洞，输出修正后的 SQL 并重新进入执行节点。系统默认支持 **3 次** 迭代修正。

#### B. 可视化代码反思闭环 (`VizCodeReflector`)
-   **隔离执行**：生成的 Matplotlib 代码在独立的 `exec()` 环境中运行。
-   **运行监控**：系统实时监控代码是否成功生成了图表文件（如 `chart.png`）。如果发生运行时错误（RuntimeError）或未产生图像，触发反思。
-   **反馈链条**：系统会将 Python 的 `Traceback` 信息提供给模型，指导其修正诸如“索引越界”、“Matplotlib 中文字体缺失”或“数据列类型冲突”等工程问题。

### 3. 智能可视化决策路径
系统在生成代码前，会先经过 `analyze_data_and_plan_visualization_node`：
1.  **数据采样**：提取结果集的前 5 行及 `df.info()` 信息。
2.  **多维度分析**：LLM 分析数据的分布特征。例如：
    -   *包含时间戳？* -> 推荐 **折线图 (Line Chart)**。
    -   *数值对比明显？* -> 推荐 **柱状图 (Bar Chart)**。
    -   *部分与整体关系？* -> 推荐 **饼图 (Pie Chart)**。
3.  **方案锁定**：模型输出一个 JSON 格式的可视化方案（含标题、轴标签、颜色建议），随后再交给代码生成节点进行精准实现。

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
| **逻辑编排** | **LangGraph** | 将 LLM 的不确定性封装在确定的状态机转换逻辑中。 |
| **内存管理** | **Streamlit Session + HistoryManager** | 实现基于 FIFO 窗口的上下文感知，防止 Token 爆炸。 |
| **推理模型** | **Qwen-Plus** | 利用其强大的结构化指令遵循能力，确保 SQL 与代码生成的合规性。 |
| **持久化层** | **SQLite + Pandas** | 提供高性能的本地数据查询与内存级数据操作。 |
| **反馈循环** | **Custom Reflection Logic** | 通过“执行-报错-反思-修正”闭环，将任务成功率提升约 40%-60%。 |

---

## 📋 开发者指南 (Deployment)

### 环境准备
1. **数据导入**：系统会自动扫描 `data/Nanjing/` 目录下的交通数据文件。
2. **密钥注入**：在 `.env` 中配置 `DASHSCOPE_API_KEY`。

### 运行机制
1. 启动命令：`python -m streamlit run backend/app_vis.py`
2. **动态 Schema 刷新**：系统每次启动都会实时读取 SQLite 的元数据，确保即便数据库结构发生变更，Agent 也能无缝适配。

---

## 🎯 总结

**Nanjing Traffic Text2SQL** 不仅仅是一个对话机器人，它是一个具备**自我进化能力**的数据分析工具。它展示了如何通过先进的 Agent 架构，将大模型的推理能力与传统数据库工程、Python 数据分析能力完美融合，为行业级 AI 应用提供了标准范式。
