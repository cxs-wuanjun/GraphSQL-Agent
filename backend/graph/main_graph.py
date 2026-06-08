import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from langgraph.graph import StateGraph, END

from db.database_utils import setup_database, get_schema, get_db_engine
from graph.graph_nodes import generate_sql_node, execute_sql_node, analyze_data_and_plan_visualization_node, generate_visualization_code_node, \
    execute_visualization_code_node, classify_intent_node, chit_chat_node, set_trace_logger
from graph.graph_state import GraphState

# 初始化 TraceLogger
try:
    import sys as _sys
    _sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
    from hello_agents.observability.trace_logger import TraceLogger
    _traces_dir = os.path.join(os.path.dirname(__file__), "..", "traces")
    trace_logger = TraceLogger(output_dir=_traces_dir)
except Exception as e:
    print(f"[TraceLogger] 初始化失败，跳过可观测性功能: {e}")
    trace_logger = None

setup_database()

DB_SCHEMA = get_schema(get_db_engine())

# 将 trace_logger 注入到 graph_nodes 模块
if trace_logger:
    set_trace_logger(trace_logger)

def create_graph_app():
    if trace_logger:
        trace_logger.log_event("session_start", {"component": "LangGraph", "schema_tables": DB_SCHEMA[:200]})

    workflow = StateGraph(GraphState)
    workflow.add_node("classify_intent_node", classify_intent_node)
    workflow.add_node("chit_chat_node", chit_chat_node)
    workflow.add_node("generate_sql", generate_sql_node)
    workflow.add_node("execute_sql", execute_sql_node)
    workflow.add_node("analyze_data", analyze_data_and_plan_visualization_node)
    workflow.add_node("generate_viz_code", generate_visualization_code_node)
    workflow.add_node("execute_viz_code", execute_visualization_code_node)
    workflow.set_entry_point("classify_intent_node")

    workflow.add_edge("generate_sql", "execute_sql")

    # 根据用户输入的意图，走不同的分支
    workflow.add_conditional_edges(
        "classify_intent_node",
        lambda state: "chit_chat_node" if state.get("intent") == "chat" else "generate_sql",
        {
            "chit_chat_node": "chit_chat_node",
            "generate_sql": "generate_sql"
        }
    )

    # 如果执行SQL成功，则走分析数据分支，否则结束
    workflow.add_conditional_edges(
        "execute_sql",
        lambda state: "analyze_data" if state.get("query_results") is not None and state.get("sql_query_error") is None else END,
        {
            "analyze_data": "analyze_data",
            END: END
        }
    )

    # 如果生成了可视化计划，则走生成代码分支，否则结束
    workflow.add_conditional_edges(
        "analyze_data",
        lambda state: "generate_viz_code" if state.get("visualization_plan") and \
                                             state["visualization_plan"].get("chart_type") != 'table' and \
                                             not state["visualization_plan"].get("error_message") \
            else END,
        {
            "generate_viz_code": "generate_viz_code",
            END: END
        }
    )

    # 如果生成了可视化代码，则走执行代码分支，否则结束
    workflow.add_conditional_edges(
        "generate_viz_code",
        lambda state: "execute_viz_code" if state.get("visualization_code") else END,
        {
            "execute_viz_code": "execute_viz_code",
            END: END
        }
    )

    #如果走了闲聊分支，则结束
    workflow.add_conditional_edges(
        "chit_chat_node",
        lambda state: END,
        {
            END: END
        }
    )

    workflow.add_edge("execute_viz_code", END)
    return workflow.compile()
