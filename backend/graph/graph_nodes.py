# 这个代码实现了一个完整的数据分析工作流，主要功能包括：
# 意图识别：区分用户请求是数据分析还是闲聊
# SQL生成与执行：根据用户问题自动生成并执行SQL查询
# 数据分析与可视化规划：分析查询结果并制定可视化方案
# 可视化代码生成与执行：根据可视化方案生成Python代码并执行
# 安全控制：包含代码消毒功能防止危险代码执行
# 每个节点函数都接收并返回GraphState对象，维护了整个工作流的状态。代码中包含了丰富的错误处理和日志输出，便于调试和问题追踪。
# 导入必要的库
from typing import Optional, List  # 用于类型注解中的可选类型
import pandas as pd  # 数据处理库
import matplotlib.pyplot as plt  # 数据可视化库
import time  # 时间相关操作
import os  # 操作系统相关功能

# 加载 .env 环境变量
from dotenv import load_dotenv
load_dotenv(override=True)

# LangChain相关导入
from langchain_core.prompts import ChatPromptTemplate  # 聊天提示模板
from langchain_core.output_parsers import StrOutputParser  # 字符串输出解析器
from pydantic import BaseModel, Field  # 数据验证和设置管理

# 本地模块导入
from db.database_utils import execute_sql_query, get_relevant_schema  # 数据库查询工具函数
from graph_state import GraphState  # 图状态管理类
from langchain_openai import ChatOpenAI  # OpenAI聊天模型

# 自纠错模块
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from reflection import SQLReflector, VizCodeReflector

# 全局 Reflector 实例（共享 llm 避免重复初始化）
_sql_reflector: SQLReflector = None
_viz_reflector: VizCodeReflector = None

def _get_sql_reflector(llm_instance) -> SQLReflector:
    global _sql_reflector
    if _sql_reflector is None:
        _sql_reflector = SQLReflector(llm=llm_instance)
    return _sql_reflector

def _get_viz_reflector(llm_instance) -> VizCodeReflector:
    global _viz_reflector
    if _viz_reflector is None:
        _viz_reflector = VizCodeReflector(llm=llm_instance)
    return _viz_reflector

# 数据库相关导入
import json  # JSON数据处理
import sqlite3  # SQLite数据库操作
from sqlalchemy import create_engine, text  # SQLAlchemy数据库工具

# 数据库配置
DB_NAME = "my_database.db"  # 数据库文件名
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", DB_NAME)  # 数据库文件路径


def get_db_engine() -> object:
    """创建并返回一个SQLAlchemy引擎对象，用于连接SQLite数据库"""
    return create_engine(f"sqlite:///{DB_PATH}")


def get_db_connection():
    """创建并返回一个sqlite3数据库连接对象"""
    return sqlite3.connect(DB_PATH)


def get_schema(engine):
    """获取数据库的表结构定义"""
    with engine.connect() as connection:
        # 查询sqlite_master表获取所有表的定义
        result = connection.execute(text("SELECT sql FROM sqlite_master WHERE type='table';"))
        schema = "\n".join([row[0] for row in result])
    return schema


# 引入统一配置
from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

# 初始化LLM
llm = ChatOpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL,
    model=LLM_MODEL
)

# 可观测性：全局 trace_logger（由 main_graph.py 通过 set_trace_logger 注入）
_trace_logger = None

def set_trace_logger(logger):
    """由 main_graph.py 调用，将 TraceLogger 实例注入到本模块"""
    global _trace_logger
    _trace_logger = logger

def _log(event: str, payload: dict, step: int = None):
    """便捷日志函数，若 trace_logger 未初始化则静默跳过"""
    if _trace_logger is not None:
        try:
            _trace_logger.log_event(event, payload, step=step)
        except Exception:
            pass


class VisualizationPlan(BaseModel):
    """
    可视化图表参数定义类
    属性:
        chart_type: 图表类型(柱状图/折线图/饼图等)
        title: 图表标题
        x_column: X轴数据列，X轴对应的数据列名。对于饼图，是标签列。
        y_column: Y轴数据列，Y轴对应的数据列名。对于饼图，是数值列。支持列表形式以绘制多个系列。
        error_message: 错误信息(可选)
    """
    chart_type: str = Field(description="Type of chart to generate (e.g., 'bar', 'line', 'pie', 'scatter', 'table').")
    title: str = Field(description="A descriptive title for the chart.")
    x_column: Optional[str] = Field(
        description="Column name for the X-axis (for bar, line, scatter). For pie, this is the labels column.")
    y_column: Optional[str] = Field(
        description="Column name for the Y-axis (for bar, line, scatter). For pie, this is the values column. Can be a list for multiple lines/bars.")
    error_message: Optional[str] = Field(description="Error message if a suitable visualization cannot be determined.")

# AI Agent或自动化数据分析管道：一个AI模型分析了一份数据集（如销售数据）后，
# 得出结论：“过去三个月产品A销量持续增长，但产品B下降。” 它需要同时生成一个折线图来展示这个趋势
# 。AI就可以将文本结论填入analysis_summary，并将图表类型、所需数据列等参数填入VisualizationPlan，
# 最终组装成一个AnalysisAndPlan实例返回。后续程序拿到这个实例，即可无误地提取参数并调用绘图库（如Matplotlib）生成图表。
class AnalysisAndPlan(BaseModel):
    """数据分析结果和可视化计划"""
    analysis_summary: str = Field(description="Brief analysis of the data.")
    visualization_plan: VisualizationPlan


def sanitize_code(python_code: str) -> str:
    """
    强化版代码消毒函数，防止执行危险代码
    """
    import re
    # 彻底禁止敏感操作词汇 (P0: RCE 安全防护)
    forbidden_patterns = [
        r'\bimport\s+os\b', r'\bimport\s+sys\b', r'\bimport\s+subprocess\b',
        r'\b__import__\b', r'\beval\s*\(', r'\bexec\s*\(', r'\bopen\s*\(',
        r'\bshutil\b', r'\brequests\b'
    ]
    for pattern in forbidden_patterns:
        if re.search(pattern, python_code):
            raise ValueError(f"生成的代码触发安全拦截规则: {pattern}")

    allowed_imports = [
        "import pandas as pd",
        "import matplotlib.pyplot as plt",
        "from pandas import DataFrame, Series"
    ]
    safe_lines = []
    for line in python_code.splitlines():
        stripped_line = line.strip()
        is_allowed_import = any(allowed_import == stripped_line for allowed_import in allowed_imports)
        is_other_import = stripped_line.startswith("import ") or stripped_line.startswith("from ")

        if is_allowed_import or not is_other_import:
            safe_lines.append(line)
        elif is_other_import:
            print(f"Sanitizer: Blocked import: {line}")
    return "\n".join(safe_lines)


def classify_intent_node(state: GraphState) -> GraphState:
    """分类用户意图节点(数据分析或闲聊)"""
    print("--- Classifying Intent ---")
    _log("node_start", {"node": "classify_intent", "query": state.get("original_query", "")})
    intent_prompt = ChatPromptTemplate.from_messages([
        {"role": "system", "content": """你是一个数据分析助手。请判断用户的问题是数据分析相关的还是聊天相关的。
        如果是数据分析相关（如查询数据、画图、统计等），请返回 'data_analysis'。
        如果是普通聊天或问候，请返回 'chat'。
        注意：只需返回这两个关键词之一，不要包含其他任何文字。
        """},
        {"role": "user", "content": "{question}"}]
    )
    chain = intent_prompt | llm | StrOutputParser()
    intent = chain.invoke(input={"question": state.get("original_query")})
    if intent == "data_analysis":
        state["intent"] = "data_analysis"
    else:
        state["intent"] = "chat"
    print("Intent classified as:", intent)
    _log("node_end", {"node": "classify_intent", "intent": state.get("intent")})
    return state


def chit_chat_node(state: GraphState) -> GraphState:
    """处理闲聊请求节点"""
    print("--- Generating Chit-Chat Response ---")
    _log("node_start", {"node": "chit_chat"})
    history_ctx = state.get("conversation_history") or ""
    history_part = f"\n\n[对话历史]\n{history_ctx}" if history_ctx else ""
    chit_prompt = ChatPromptTemplate.from_messages([
        {"role": "system", "content": f"你是一个友好的聊天助手，请务必使用**中文**与用户交流。{history_part}"},
        {"role": "user", "content": "{question}"}
    ])
    chain = chit_prompt | llm | StrOutputParser()
    response = chain.invoke(input={"question": state.get("original_query")})
    print("Chit-Chat Response:", response)
    state['chit_chat_response'] = response
    _log("node_end", {"node": "chit_chat"})
    return state


def generate_sql_node(state: GraphState) -> GraphState:
    """生成SQL查询节点"""
    print("--- Node: Generate SQL ---")
    _log("node_start", {"node": "generate_sql", "query": state.get("original_query", "")})
    original_query = state['original_query']
    if state.get('db_schema') is None:
        engine = get_db_engine()
        db_schema = get_relevant_schema(engine, original_query)
        state['db_schema'] = db_schema
    else:
        db_schema = state['db_schema']
    history_ctx = state.get("conversation_history") or ""
    history_part = f"\n\n[对话历史，供理解用户追问时参考]：\n{history_ctx}" if history_ctx else ""
    prompt = ChatPromptTemplate.from_messages([
        ("system", f"""你是一位 SQL 专家。请根据提供的数据库 Schema 和对话历史，生成一个适用于 SQLite 的 SQL 查询语句。

【约束条件】
1. **只能** 使用下面 【Database Schema】 中定义的表和列，严禁虚构表名。
2. 必须输出可执行的 SQL。
3. SQL 必须放在 `<SQL>` 标签内。
4. 所有的回复（除了 SQL 标签外）必须使用 **中文**。
5. 如果用户的问题不清晰，请根据对话历史推断。

【Database Schema】
{db_schema}{history_part}"""),
        ("human", "{question}")
    ])
    # 一条"system"角色消息：定义一个f-string（格式化字符串），其中包含给大模型的指令和上下文。它告诉大模型其角色是SQL专家，任务是根据用户问题和数据库模式生成
    # SQLite可执行的SQL，并要求将SQL放在 < SQL > 标签内。{db_schema}会被替换为前面获取的实际数据库模式字符串。
    # 一条"human"角色消息：模板字符串"{question}"是一个占位符，在实际调用时会被具体的用户问题替换。

    sql_generator_chain = prompt | llm | StrOutputParser()
    # 代码使用 |（管道操作符）将三个组件连接成一个处理链（Chain），这种语法常见于langchain等库
    # prompt: 上一步创建的提示模板。
    # llm: 一个大语言模型对象（假设已在其他地方初始化），用于接收提示并生成文本。
    # StrOutputParser(): 一个输出解析器，用于将模型的原始输出解析为字符串。
    # 链式调用意味着数据会按顺序流经这些组件：prompt -> llm -> StrOutputParser

    try:
        generated_sql = sql_generator_chain.invoke({"question": original_query})
        if generated_sql.startswith("<SQL>") and generated_sql.endswith("</SQL>"):
            generated_sql = generated_sql[5:-6].strip()
        print(f"Generated SQL: {generated_sql}")

        # 使用 SQLReflector 执行并自纠错
        reflector = _get_sql_reflector(llm)
        final_sql, results_df, error = reflector.generate_and_validate(
            original_query=original_query,
            db_schema=db_schema,
            initial_sql=generated_sql,
            execute_fn=execute_sql_query
        )
        state['sql_query'] = final_sql
        if error:
            state['sql_query_error'] = error
            state['error_message'] = error
            state['query_results'] = None
            state['query_results_str'] = None
        else:
            state['sql_query_error'] = None
            state['query_results'] = results_df
            if results_df is not None and not results_df.empty:
                state['query_results_str'] = results_df.to_markdown(index=False)
            else:
                state['query_results_str'] = "查询结果为空。"
    except Exception as e:
        print(f"Error generating SQL: {e}")
        state['sql_query'] = None
        state['sql_query_error'] = f"生成 SQL 失败: {str(e)}"
        state['error_message'] = state['sql_query_error']
    return state


def execute_sql_node(state: GraphState) -> GraphState:
    """执行SQL查询节点"""
    print("--- Node: Execute SQL ---")
    _log("node_start", {"node": "execute_sql", "sql": state.get("sql_query")})
    sql_query = state.get('sql_query')
    if not sql_query:
        state['error_message'] = "No SQL query to execute."
        print(state['error_message'])
        return state

    # --- P0: SQL 注入防护 (只读拦截) ---
    sql_upper = sql_query.strip().upper()
    forbidden_keywords = {'DROP', 'DELETE', 'UPDATE', 'INSERT', 'ALTER', 'CREATE', 'TRUNCATE', 'EXEC', 'EXECUTE'}
    
    if not (sql_upper.startswith('SELECT') or sql_upper.startswith('WITH')):
        error_msg = f"Security Block: Only SELECT queries are allowed. Your query starts with: {sql_upper[:20]}"
        state['sql_query_error'] = error_msg
        state['error_message'] = error_msg
        print(error_msg)
        return state
        
    for kw in forbidden_keywords:
        # 简单分词判断，防止匹配到列名包含 UPDATE 等
        import re
        if re.search(r'\b' + kw + r'\b', sql_upper):
            error_msg = f"Security Block: Forbidden keyword '{kw}' detected in SQL."
            state['sql_query_error'] = error_msg
            state['error_message'] = error_msg
            print(error_msg)
            return state
    # ---------------------------------

    results_df, error = execute_sql_query(sql_query)

    if error:
        state['query_results'] = None
        state['query_results_str'] = None
        state['sql_query_error'] = f"SQL Execution Error: {error}"
        state['error_message'] = state['sql_query_error']
        print(state['sql_query_error'])
    else:
        state['query_results'] = results_df
        if results_df is not None and not results_df.empty:
            state['query_results_str'] = results_df.to_markdown(index=False)
        elif results_df is not None and results_df.empty:
            state['query_results_str'] = "The query returned no results."
        else:
            state['query_results_str'] = "An unexpected issue occurred with query results."

        state['sql_query_error'] = None  # 执行成功的话，清除之前的错误信息
        print(f"Query Results:\n{state['query_results_str']}")
    return state
# 执行出错（if error:）：会清理结果，并在state中记录具体的错误信息。
# 执行成功（else:）：会将结果（一个DataFrame，可以理解为表格数据）存回state。
# 如果查询有结果（not results_df.empty），就把结果表格转换成markdown格式的字符串存起来，方便显示。
# 如果查询没有结果（results_df.empty），就记录一个提示信息。
# 最后，成功执行后会清除之前可能存在的错误信息（state['sql_query_error'] = None），确保状态干净。

def analyze_data_and_plan_visualization_node(state: GraphState) -> GraphState:
    """分析数据并制定可视化计划节点"""
    print("--- Node: Analyze Data & Plan Visualization ---")
    prompt = ChatPromptTemplate.from_template(
        """你是一位数据分析专家。请根据查询结果和用户的问题，分析数据并制定一个可视化图表计划。
        
【要求】
1. 必须使用 **中文** 进行数据分析总结。
2. 计划中应明确图表类型（bar, line, pie, scatter, table）。

【输入信息】
【用户问题】
{original_query}
【查询 SQL】
{query_sql}
【查询结果】
{query_results_str}
"""
    )

    query_results_str = state.get('query_results_str')
    original_query = state['original_query']

    # 如果前面已经发生错误，可以直接返回
    if not query_results_str:
        state['error_message'] = "No query results to analyze."
        if state.get('sql_query_error'):
            state['error_message'] = f"Cannot analyze data due to SQL error: {state['sql_query_error']}"
        print(state['error_message'])
        return state

    # 如果查询结果为空，则直接返回
    if query_results_str == "查询结果为空。":
        state['analysis_summary'] = "查询没有返回任何数据，无法生成可视化。"
        state['visualization_plan'] = None
        print(state['analysis_summary'])
        return state

    chain = prompt | llm.with_structured_output(AnalysisAndPlan, method="function_calling")
    try:
        response_obj: AnalysisAndPlan = chain.invoke({
            "query_results_str": query_results_str,
            "original_query": original_query,
            "query_sql": state.get('sql_query')
        })
        # llm.with_structured_output(AnalysisAndPlan, method="function_calling") 这是最关键的部分。
        # 意思是让大模型严格按照你定义的数据结构 AnalysisAndPlan 输出结果，而不是自由发挥地生成一段自然语言文本。
        # 而是严格按照我给的格式（AnalysisAndPlan）填写一份标准化的报表”。
        # AnalysisAndPlan是一个预定义好的格式，大概规定了报表里要有“分析总结”和“可视化计划”等栏目。
        # 利用模型的函数调用能力，强制输出结构化数据，准确率高
        # {
        #     "analysis_summary": "销售额呈上升趋势...",
        #     "visualization_plan": {
        #         "chart_type": "line",
        #         "title": "月度销售趋势",
        #         "x_column": "month",
        #         "y_column": "sales"
        #     }
        # }
        state['analysis_summary'] = response_obj.analysis_summary
        state['visualization_plan'] = response_obj.visualization_plan.dict()
        print(f"Analysis Summary: {state['analysis_summary']}")
        print(f"Visualization Plan: {state['visualization_plan']}")
        # 流水线工作完成后，我们从专家出具的标准化报告（response_obj）中，
        # 取出“分析总结”（analysis_summary）和“可视化计划”（visualization_plan）这两部分内容
        if response_obj.visualization_plan.error_message:
            print(f"Viz Plan Note: {response_obj.visualization_plan.error_message}")
            if response_obj.visualization_plan.chart_type != 'table':
                state['visualization_plan'] = None
                state['error_message'] = response_obj.visualization_plan.error_message
    except Exception as e:
        error_msg = f"Error analyzing data or planning visualization: {str(e)}"
        print(error_msg)
        state['analysis_summary'] = "Failed to analyze data."
        state['visualization_plan'] = None
        state['error_message'] = error_msg
    return state


def generate_visualization_code_node(state: GraphState) -> GraphState:
    """生成可视化代码节点"""
    print("--- Node: Generate Visualization Code ---")
    visualization_plan = state.get('visualization_plan')
    query_results_df = state.get('query_results')

    # 如果没有可视化计划，或者计划是表格类型，或者有错误信息，则跳过代码生成
    if not visualization_plan or visualization_plan.get('chart_type') == 'table' or visualization_plan.get(
            'error_message'):
        if visualization_plan and visualization_plan.get('error_message'):
            summary = f"Skipping visualization code generation: {visualization_plan.get('error_message')}"
        elif visualization_plan and visualization_plan.get('chart_type') == 'table':
            summary = "Data will be presented as a table (from query results), no specific chart code needed."
            state['analysis_summary'] = state.get('analysis_summary', "") + f"\n{summary}"
        else:
            summary = "No visualization plan available or plan indicates no chart. Skipping code generation."
        print(summary)
        state['visualization_code'] = None
        return state

    # 如果没有查询结果，则跳过代码生成
    if query_results_df is None or query_results_df.empty:
        state['visualization_code'] = None
        state['error_message'] = "No data available to generate visualization code."
        print(state['error_message'])
        return state

    # 取一些示例数据用于prompt中作为示例
    df_string_for_prompt = query_results_df.head().to_string(index=False)

    x_col = visualization_plan.get('x_column')
    y_col = visualization_plan.get('y_column')

    # 进行一些容错处理
    if x_col and x_col not in query_results_df.columns:
        state['error_message'] = f"X-axis column '{x_col}' not found in query results."
        print(state['error_message'])
        state['visualization_code'] = None
        return state

    if isinstance(y_col, str) and y_col not in query_results_df.columns:
        state['error_message'] = f"Y-axis column '{y_col}' not found in query results."
        print(state['error_message'])
        state['visualization_code'] = None
        return state
    elif isinstance(y_col, list):
        for col in y_col:
            if col not in query_results_df.columns:
                state['error_message'] = f"Y-axis column '{col}' not found in query results."
                print(state['error_message'])
                state['visualization_code'] = None
                return state

    prompt_template = ChatPromptTemplate.from_template(
        """You are a Python data visualization expert.
            Given a pandas DataFrame snippet, a chart type, column specifications, and a title,
            generate Python code using Matplotlib to create the described chart and save it to a file.

            You have access to a pandas DataFrame named `df`.
            The DataFrame has the following columns (example snippet of data):
            {dataframe_snippet}

            Full list of DataFrame columns: {column_list}

            Chart Details:
            - Type: {chart_type}
            - Title: {title}
            - X-axis column: {x_column}
            - Y-axis column(s): {y_column}

            Instructions for code generation:
            1.  Import `matplotlib.pyplot as plt` and `pandas as pd`.
            2.  Assume the data is already loaded into a pandas DataFrame variable named `df`.
            3.  The code should generate one plot.
            4.  Set the chart title using `plt.title()`.
            5.  Set X and Y axis labels using `plt.xlabel()` and `plt.ylabel()` if appropriate.
            6.  For bar charts, use `plt.bar()`. If x-axis labels are long, rotate them using `plt.xticks(rotation=45, ha='right')`.
            7.  For line charts, use `plt.plot()`.
            8.  For pie charts, use `plt.pie()`. Use `autopct='%1.1f%%'` for percentages. Ensure labels are from the x_column and values from y_column.
            9.  For scatter plots, use `plt.scatter()`.
            10. Ensure `plt.tight_layout()` is called before saving.
            11. Save the plot to a file named '{output_filename}' using `plt.savefig()`.
            12. Close the plot using `plt.close()` to free up memory.
            13. Only output the Python code block. Do not include any explanations or markdown backticks for the code block itself.
                Start directly with `import pandas as pd`.

            Example for a bar chart:
            import pandas as pd
            import matplotlib.pyplot as plt

            # The settings here are essential/required to support Chinese character display
            plt.rcParams['font.sans-serif'] = ['SimHei']
            plt.style.use('dark_background')
            # df is pre-defined with data like:
            #   category  total_sales
            # 0      Bob         5000
            # 1      Furn         3000

            plt.figure(figsize=(10, 6)) # You can add figsize
            plt.bar(df['{x_column}'], df['{y_column}'])
            plt.xlabel('{x_column_label}')
            plt.ylabel('{y_column_label}')
            plt.title('{title}')
            plt.xticks(rotation=45, ha='right')
            plt.tight_layout()

            plt.savefig(r'{output_filename}')
            plt.close()

            Now generate the code for the request above.
            """
    )
    # 角色：你是一个Python数据可视化专家。
    # 任务：根据提供的数据样本、图表类型、列名等信息，生成Matplotlib绘图代码。
    # 要求：代码必须完整、规范，包括导入库、创建图表、设置标签、保存文件等所有步骤。说明书末尾还提供了一个条形图的示例。
# '''你是一位 Python 数据可视化专家。
# 给定一个 pandas DataFrame 的片段、图表类型、列信息和标题，
# 请使用 Matplotlib 生成 Python 代码，以创建指定的图表并将其保存到文件中。
#
# 你可以访问一个名为 `df` 的 pandas DataFrame。
# 该 DataFrame 具有以下列（数据示例片段）：
# {dataframe_snippet}
# DataFrame 所有列的完整列表：{column_list}
# 图表详细信息：
# - 类型：{chart_type}
# - 标题：{title}
# - X 轴列：{x_column}
# - Y 轴列：{y_column}
#
# 代码生成说明：
# 1.  导入 `matplotlib.pyplot as plt` 和 `pandas as pd`。
# 2.  假设数据已加载到名为 `df` 的 pandas DataFrame 变量中。
# 3.  代码应生成一个图表。
# 4.  使用 `plt.title()` 设置图表标题。
# 5.  在适当的情况下，使用 `plt.xlabel()` 和 `plt.ylabel()` 设置 X 轴和 Y 轴标签。
# 6.  对于柱状图，使用 `plt.bar()`。如果 X 轴标签较长，请使用 `plt.xticks(rotation=45, ha='right')` 旋转标签。
# 7.  对于折线图，使用 `plt.plot()`。
# 8.  对于饼图，使用 `plt.pie()`。使用 `autopct='%1.1f%%'` 显示百分比。确保标签来自 x_column，数值来自 y_column。
# 9.  对于散点图，使用 `plt.scatter()`。
# 10. 在保存图表前，务必调用 `plt.tight_layout()`。
# 11. 使用 `plt.savefig()` 将图表保存为名为 '{output_filename}' 的文件。
# 12. 使用 `plt.close()` 关闭图表，以释放内存。
# 13. 只输出 Python 代码块。不要包含任何解释或代码块的 Markdown 反引号。
#     直接以 `import pandas as pd` 开始。
#
# 柱状图示例：
# import pandas as pd
# import matplotlib.pyplot as plt
#
# # 以下设置对于支持中文字符显示至关重要/必需
# plt.rcParams['font.sans-serif'] = ['SimHei']
# plt.style.use('dark_background')
# # df 已预先定义，数据如下：
# #   category  total_sales
# # 0      Bob         5000
# # 1      Furn         3000
#
# plt.figure(figsize=(10, 6)) # 可添加 figsize
# plt.bar(df['{x_column}'], df['{y_column}'])
# plt.xlabel('{x_column_label}')
# plt.ylabel('{y_column_label}')
# plt.title('{title}')
# plt.xticks(rotation=45, ha='right')
# plt.tight_layout()
#
# plt.savefig(r'{output_filename}')
# plt.close()
# 现在请根据上述请求生成代码。'''
    timestamp = int(time.time())
    filename = "chart_{timestamp}.png".format(timestamp=timestamp)
    full_output_path = os.path.join(os.path.join(os.path.dirname(__file__), "data", "output_charts"), filename)

    x_label = str(x_col) if x_col else "X-axis"
    if isinstance(y_col, list):
        y_label = ", ".join(y_col)
    elif y_col:
        y_label = str(y_col)
    else:
        y_label = "Y-axis"

    code_generation_chain = prompt_template | llm | StrOutputParser()
    try:
        generated_code = code_generation_chain.invoke({
            "dataframe_snippet": df_string_for_prompt,  # 数据框的字符串表示，用于提供数据上下文
            "column_list": ", ".join(query_results_df.columns.tolist()),  # 数据框所有列名的列表
            "chart_type": visualization_plan['chart_type'],  # 计划生成的图表类型，如 'bar', 'line' 等
            "title": visualization_plan['title'],  # 图表的标题
            "x_column": str(x_col),  # 用作X轴的列名
            "y_column": str(y_col) if not isinstance(y_col, list) else y_col,  # 用作Y轴的列名或列名列表
            "x_column_label": x_label,  # X轴的标签
            "y_column_label": y_label,  # Y轴的标签
            "output_filename": full_output_path  # 图表保存的完整文件路径
        })

        # 进行一些处理，因为正常的代码块是以```python开头的，当然你也可以结合一些标签化语义来进行约束
        if generated_code.strip().startswith("```python"):
            generated_code = generated_code.strip()[9:-3].strip()
        elif generated_code.strip().startswith("```"):
            generated_code = generated_code.strip()[3:-3].strip()

        generated_code = sanitize_code(generated_code)
        state['visualization_code'] = generated_code
        state['chart_image_path'] = full_output_path
        state['visualization_code_error'] = None
        print(f"Generated Visualization Code:\n{generated_code}")
        print(f"Chart will be saved to: {full_output_path}")
    except Exception as e:
        error_msg = f"Error generating visualization code: {str(e)}"
        print(error_msg)
        state['visualization_code'] = None
        state['visualization_code_error'] = error_msg
        state['error_message'] = error_msg
    return state


def execute_visualization_code_node(state: GraphState) -> GraphState:
    """执行可视化代码节点"""
    print("--- Node: Execute Visualization Code ---")
    python_code = state.get('visualization_code')
    df = state.get('query_results')
    output_path = state.get('chart_image_path')

    if not python_code:
        if state.get('visualization_plan') and state['visualization_plan'].get('chart_type') == 'table':
            print("Visualization is a table, no code to execute.")
        elif state.get('visualization_plan') and state['visualization_plan'].get('error_message'):
            print(f"Skipping code execution due to: {state['visualization_plan'].get('error_message')}")
        else:
            print("No visualization code to execute.")
        return state

    if df is None:
        state['error_message'] = "DataFrame not available for visualization."
        print(state['error_message'])
        return state

    print("WARNING: Executing LLM-generated code. This can be a security risk.")

    # 使用 VizCodeReflector 执行并自纠错
    reflector = _get_viz_reflector(llm)
    column_list = list(df.columns) if df is not None else []
    success, error = reflector.execute_with_retry(
        code=python_code,
        df=df,
        output_path=output_path,
        column_list=column_list
    )

    if success:
        state['chart_image_path'] = output_path
        state['visualization_code_error'] = None
    else:
        state['visualization_code_error'] = error
        state['error_message'] = error
        state['chart_image_path'] = None
    return state