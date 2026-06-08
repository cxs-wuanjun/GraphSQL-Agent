from typing import Optional, Dict, Any, TypedDict, Literal
import pandas as pd
class GraphState(TypedDict):
    """
    图状态类，用于维护数据分析工作流中的状态信息
    使用TypedDict定义类型化的字典，明确每个字段的类型和用途
    所有字段都有明确的类型注解，便于类型检查和代码维护
    """
    # 用户输入的原始查询字符串
    original_query: str
    # 解析后的用户意图，限定为两种可能的值
    # Literal类型表示只能是"data_analysis"或"chat"中的一个
    intent: Literal["data_analysis", "chat"]
    # 可选的聊天响应内容，当intent为"chat"时使用
    chit_chat_response: Optional[str]
    # 多轮对话历史字符串（P3新增）——由 app_vis.py 构建后注入
    conversation_history: Optional[str]
    # 数据库模式的字符串表示，包含表结构等信息
    db_schema: Optional[str]
    # 生成的SQL查询语句
    sql_query: Optional[str]
    # SQL查询执行过程中的错误信息
    sql_query_error: Optional[str]
    # 查询结果，以pandas DataFrame格式存储
    query_results: Optional[pd.DataFrame]
    # 查询结果的字符串表示（如Markdown格式），用于展示
    query_results_str: Optional[str]
    # 对查询结果的简要分析摘要
    analysis_summary: Optional[str]
    # 可视化计划，以字典形式存储图表类型、坐标轴等参数
    visualization_plan: Optional[Dict[str, Any]]
    # 生成的可视化代码（Python代码字符串）
    visualization_code: Optional[str]
    # 可视化代码执行过程中的错误信息
    visualization_code_error: Optional[str]
    # 生成的可视化图表文件的保存路径
    chart_image_path: Optional[str]
    # 通用的错误信息字段
    error_message: Optional[str]
    # 最大重试次数（用于流程控制）
    max_retries: int
    # 当前已重试次数（用于流程控制）
    current_retry: int