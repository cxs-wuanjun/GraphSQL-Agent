# Streamlit应用实现了一个AI驱动的数据可视化和分析系统，主要特点包括：
# 交互式界面：提供用户友好的聊天界面
# 数据库集成：显示数据库模式并支持SQL查询
# 智能代理：使用LangGraph代理处理复杂的数据分析和可视化任务
# 状态管理：完善的会话状态管理
# 错误处理：健壮的错误处理和降级机制
# 可视化展示：支持图表和表格数据的展示
# 主要执行流程：
# 初始化应用状态和UI组件
# 显示数据库模式和聊天历史
# 接收用户输入
# 调用LangGraph代理处理请求
# 解析代理响应并展示结果
# 更新聊天历史
import os
from dotenv import load_dotenv
load_dotenv(override=True)

import streamlit as st
from typing import Dict, Any, Tuple, Optional, List
# 导入自定义模块
from db.database_utils import get_db_schema_details  # 数据库工具函数
from graph.graph_state import GraphState  # 图状态管理类
from graph.main_graph import DB_SCHEMA, create_graph_app  # 数据库模式和创建图应用的函数
# 常量定义
ASSISTANT_WELCOME_MESSAGE = "你好！我是交通数据分析助手。今天我能帮你分析哪些数据？"  # 助手欢迎消息
MAX_GRAPH_RECURSION_LIMIT = 20  # 图递归调用的最大深度限制
DEFAULT_MAX_RETRIES = 1  # 默认最大重试次数
MAX_HISTORY_ROUNDS = 6  # 注入 LLM 的最大历史轮次（每轮 = 1个user + 1个assistant）



def initialize_app_state():
    """初始化Streamlit会话状态中的必要组件"""
    # 如果会话状态中没有LangGraph应用，则创建并初始化
    if 'lang_graph_app' not in st.session_state:
        # st.session_state：这是Streamlit提供的会话状态。对象，它是一个类字典对象，用于在Streamlit应用的重新运行之间存储和持久化数据。
        # 默认情况下，用户与应用的交互（如点击按钮）会导致整个脚本重新执行，st.session_state可以避免每次重新运行时数据被重置。
        try:
            st.session_state.lang_graph_app = create_graph_app()  # 创建图应用实例
            # 确保输出目录存在
            os.makedirs(os.path.join(os.path.dirname(__file__), "data", "output_charts"), exist_ok=True)
            st.session_state.app_initialized_successfully = True  # 标记初始化成功
        except Exception as e:
            st.error(f"Fatal Error: Could not initialize LangGraph application: {e}")
            st.session_state.app_initialized_successfully = False  # 标记初始化失败
            st.stop()  # 停止应用执行

    # 检查应用是否成功初始化
    if not st.session_state.get('app_initialized_successfully', False):
        st.error("LangGraph application could not be initialized. Please check configurations and restart.")
        st.stop()  # 停止应用执行

    # 初始化消息历史记录
    if "messages" not in st.session_state:
        st.session_state.messages = [{"role": "assistant", "content": ASSISTANT_WELCOME_MESSAGE}]

    # 初始化对话历史（用于注入 LLM prompt实现多轮对话）
    if "conversation_history" not in st.session_state:
        st.session_state.conversation_history = []  # List[Dict{role, content}]


def display_db_schema_sidebar():
    """在Streamlit侧边栏显示数据库模式"""
    st.sidebar.subheader("数据库表结构")
    
    @st.cache_data(ttl=300)
    def load_schema_cached():
        return get_db_schema_details()
        
    # 刷新按钮：用于清除缓存重新加载新导入的表
    if st.sidebar.button("刷新数据库结构"):
        if 'lang_graph_app' in st.session_state:
            del st.session_state.lang_graph_app
        load_schema_cached.clear()
        st.rerun()

    schema, error = load_schema_cached()  # 获取数据库模式详情

    if error:
        st.sidebar.error(f"Error loading schema: {error}")
        return
    if not schema:
        st.sidebar.info("Database schema is empty or could not be loaded.")
        return

    # 遍历数据库表并显示列信息
    for table_name, columns in schema.items():
        with st.sidebar.expander(table_name):  # 使用可折叠面板显示每个表
            for col in columns:
                col_desc_parts = [f"`{col['name']}` ({col['type']})"]  # 列名和类型
                if col.get('is_pk'):
                    col_desc_parts.append("​**PK**​")  # 主键标记
                if col.get('not_null'):
                    col_desc_parts.append("*NN*")  # 非空标记
                st.markdown(f"- {' '.join(col_desc_parts)}")  # 显示列信息
    st.sidebar.markdown("---")
    st.sidebar.caption("*PK*: Primary Key, *NN*: Not Null")  # 添加图例说明

# 遍历会话状态中的所有聊天消息
# 根据消息角色（用户或AI）以相应样式显示每条消息
# 显示消息的文本内容（支持Markdown格式）
# 如果消息中包含查询结果，也会显示这些结果
# 如果消息中包含图表路径，会尝试显示图表，并在失败时显示错误信息
def display_chat_history():
    """从会话状态显示聊天消息历史"""
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):  # 根据角色显示消息
            st.markdown(message["content"])  # 显示消息内容
            # 如果有查询结果，显示结果
            if query_result := message.get("query_results_str"):
                st.markdown(query_result)
            # 如果有图表路径，尝试显示图表
            if chart_path := message.get("chart_image_path"):
                try:
                    st.image(chart_path)
                except Exception as e:
                    st.error(f"Could not load image: {chart_path}. Error: {e}")


def process_agent_response(final_state_dict: Optional[Dict[str, Any]]) -> Tuple[str, Optional[str], Optional[str]]:
    """
    处理LangGraph的最终状态以生成助手响应组件
    返回: (response_text, chart_path, table_data_str)
    """
    response_parts = []  # 响应文本部分
    chart_to_display_path: Optional[str] = None  # 图表路径
    table_data_str: Optional[str] = None  # 表格数据字符串

    if not final_state_dict:
        response_parts.append("Sorry, I encountered an issue processing your request and received no response state.")
        return "\n".join(response_parts), chart_to_display_path, table_data_str

    # 处理错误信息
    if error_msg := final_state_dict.get("error_message"):
        response_parts.append(f"⚠️ ​**Error:​**​ {error_msg}")
        # 容错降级处理，如果出现错误信息，则尝试直接显示查询结果
        if query_res_str := final_state_dict.get("query_results_str"):
            table_data_str = query_res_str

    # 添加分析摘要
    if summary := final_state_dict.get("analysis_summary"):
        response_parts.append(f"💡 ​**Analysis Summary:​**​\n{summary}")

    # 处理可视化结果
    if (chart_path := final_state_dict.get("chart_image_path")) and os.path.exists(chart_path):
        chart_to_display_path = chart_path
    elif final_state_dict.get("visualization_plan") and final_state_dict.get("visualization_plan").get(
            'chart_type') == 'table':
        response_parts.append("📝 Data presented as a table.")
        if query_res_str := final_state_dict.get("query_results_str"):
            table_data_str = query_res_str
        else:
            response_parts.append("Note: Query results for the table were not found in the final state.")
    elif viz_code_error := final_state_dict.get("visualization_code_error"):
        response_parts.append(f"⚠️ ​**Visualization Issue:​**​ {viz_code_error}")
    elif final_state_dict.get("visualization_plan") and not chart_to_display_path:
        response_parts.append("A visualization was planned but could not be generated or found.")

    # 处理闲聊响应
    if chit_chat := final_state_dict.get("chit_chat_response"):
        if not response_parts:
            response_parts.append(chit_chat)
        else:
            response_parts.insert(0, chit_chat + "\n---")

    # 显示执行的SQL查询
    if sql_query := final_state_dict.get("sql_query"):
        response_parts.append(f"\n🔍 ​**Executed SQL Query:​**​\n```sql\n{sql_query}\n```")

    # 如果没有生成任何输出
    if not response_parts and not chart_to_display_path and not table_data_str:
        response_parts.append(
            "Processing complete. No specific output to display for this query, or the action was self-contained.")

    return "\n\n".join(filter(None, response_parts)), chart_to_display_path, table_data_str


def run_lang_graph_agent(prompt: str, lang_graph_app: Any) -> Optional[Dict[str, Any]]:
    """使用给定的提示和初始状态调用LangGraph代理"""
    # 构建多轮对话历史上下文字符串（P3: 历史注入）
    history: List[Dict] = st.session_state.get("conversation_history", [])
    # 为防止 Token 溢出，只保留最近 MAX_HISTORY_ROUNDS 轮（P4）
    recent_history = history[-(MAX_HISTORY_ROUNDS * 2):] if history else []
    history_context = ""
    if recent_history:
        history_context = "\n".join(
            f"[{msg['role']}]: {msg['content'][:300]}"  # 每条消息最多取前300字防止过长
            for msg in recent_history
        )

    try:
        # 创建初始状态
        initial_state_for_graph = GraphState(
            intent="chat",
            chit_chat_response=None,
            original_query=prompt,
            conversation_history=history_context,  # P3: 注入对话历史
            db_schema=None,  # 设置为None强制generate_sql_node实时获取最新Schema
            sql_query=None,
            sql_query_error=None,
            query_results=None,
            query_results_str=None,
            analysis_summary=None,
            visualization_plan=None,
            visualization_code=None,
            visualization_code_error=None,
            chart_image_path=None,
            error_message=None,
            max_retries=DEFAULT_MAX_RETRIES,
            current_retry=0
        )
        # 调用LangGraph应用
        response_dict = lang_graph_app.invoke(
            initial_state_for_graph,
            {"recursion_limit": MAX_GRAPH_RECURSION_LIMIT}
        )
        return response_dict
    except Exception as e:
        st.error(f"An error occurred during agent execution: {e}")
        return {"error_message": str(e)}


def main():
    """运行Streamlit应用的主函数"""
    # 设置页面配置
    st.set_page_config(layout="wide", page_title="LangGraph Powered Charting")
    st.title("AI-Powered Data Visualization & Analytics System")
    st.markdown("Talk to the AI to generate data visualizations from your queries.")

    # 初始化应用状态
    initialize_app_state()
    # 显示数据库模式和聊天历史
    display_db_schema_sidebar()
    display_chat_history()

    # 获取用户输入
    if prompt := st.chat_input("Enter your data analysis question..."):
        # 添加用户消息到历史
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # 准备助手响应
        with st.chat_message("assistant"):
            message_placeholder = st.empty()  # 创建占位符
            message_placeholder.markdown("Processing your request with Agent... ⚙️")

            # 运行LangGraph代理
            lang_graph_app = st.session_state.lang_graph_app
            final_state_dict = run_lang_graph_agent(prompt, lang_graph_app)

            # 处理代理响应
            response_text, chart_path, table_data_str = process_agent_response(final_state_dict)

            # 更新占位符显示最终响应
            message_placeholder.markdown(response_text)
            current_assistant_message = {"role": "assistant", "content": response_text}

            # 处理图表和表格数据
            if chart_path:
                st.image(chart_path)
                current_assistant_message["chart_image_path"] = chart_path
            if table_data_str:
                st.markdown(table_data_str)
                current_assistant_message["query_results_str"] = table_data_str

            # 添加助手消息到历史
            st.session_state.messages.append(current_assistant_message)

            # P3: 同步更新对话历史（下一轮请求时会注入 LLM）
            st.session_state.conversation_history.append({"role": "user", "content": prompt})
            # 只保留纯文本回答为历史（不包含图表路径）
            st.session_state.conversation_history.append({"role": "assistant", "content": response_text})


if __name__ == "__main__":
    main()