"""
reflection.py - SQL 和可视化代码的自纠错模块

实现两个 Reflector：
- SQLReflector: SQL 生成 → 执行验证 → LLM 反思修正 循环
- VizCodeReflector: 可视化代码 → 执行 → LLM 审查修正 循环
"""

import os
import re
import pandas as pd
import matplotlib.pyplot as plt
from typing import Optional, Tuple
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv

load_dotenv()

# 共享 LLM 实例（由外部传入，或此处初始化）
def _get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        model=os.getenv("LLM_MODEL", "qwen-plus")
    )


def _extract_sql(text: str) -> str:
    """从 LLM 输出中提取 SQL，支持 <SQL>...</SQL> 和 ```sql...``` 两种格式"""
    # 尝试 <SQL>...</SQL>
    match = re.search(r'<SQL>(.*?)</SQL>', text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    # 尝试 ```sql...```
    match = re.search(r'```sql\s*(.*?)\s*```', text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    # 尝试 ```...```
    match = re.search(r'```\s*(.*?)\s*```', text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


def _extract_code(text: str) -> str:
    """从 LLM 输出中提取 Python 代码"""
    if text.strip().startswith("```python"):
        return text.strip()[9:-3].strip()
    elif text.strip().startswith("```"):
        return text.strip()[3:-3].strip()
    return text.strip()


class SQLReflector:
    """SQL 自纠错器
    
    流程: 生成 SQL → 执行 → 失败时让 LLM 分析错误并修正 → 最多重试 max_iterations 次
    """

    def __init__(self, llm: Optional[ChatOpenAI] = None, max_iterations: int = 3):
        self.llm = llm or _get_llm()
        self.max_iterations = max_iterations

    def generate_and_validate(
        self,
        original_query: str,
        db_schema: str,
        initial_sql: str,
        execute_fn,  # callable: (sql) -> (df, error_str)
    ) -> Tuple[str, Optional[pd.DataFrame], Optional[str]]:
        """
        执行 SQL 自纠错循环。
        
        Args:
            original_query: 用户的原始问题
            db_schema: 数据库 Schema 字符串
            initial_sql: 初始生成的 SQL
            execute_fn: 执行 SQL 的函数，签名 (sql) -> (DataFrame | None, error_str | None)
        
        Returns:
            (最终 SQL, 查询结果 DataFrame, 错误信息)
        """
        sql = initial_sql
        last_error = None

        for i in range(self.max_iterations):
            results_df, error = execute_fn(sql)

            if not error:
                print(f"[SQLReflector] SQL 执行成功（第 {i + 1} 次尝试）")
                return sql, results_df, None

            last_error = error
            print(f"[SQLReflector] 第 {i + 1} 次执行失败，尝试反思修正...")
            print(f"  错误: {error}")

            if i < self.max_iterations - 1:
                reflection_prompt = f"""你是 SQL 专家。以下 SQL 执行出错，请分析原因并提供修正后的 SQL。

【原始问题】
{original_query}

【数据库 Schema】
{db_schema}

【出错的 SQL】
{sql}

【错误信息】
{error}

请直接输出修正后的 SQL，放在 <SQL> 标签内。只输出 SQL，不要解释。"""

                response = self.llm.invoke([
                    {"role": "system", "content": "你是 SQL 专家，专门修正 SQLite SQL 语法错误。"},
                    {"role": "user", "content": reflection_prompt}
                ])
                sql = _extract_sql(response.content)
                print(f"  修正后的 SQL: {sql}")

        return sql, None, f"SQL 自纠错失败（{self.max_iterations} 次后仍有错误）: {last_error}"


class VizCodeReflector:
    """可视化代码自纠错器
    
    流程: 执行代码 → 失败时让 LLM 审查错误并修正 → 最多重试 max_iterations 次
    """

    def __init__(self, llm: Optional[ChatOpenAI] = None, max_iterations: int = 3):
        self.llm = llm or _get_llm()
        self.max_iterations = max_iterations

    def execute_with_retry(
        self,
        code: str,
        df: pd.DataFrame,
        output_path: str,
        column_list: list,
    ) -> Tuple[bool, Optional[str]]:
        """
        执行可视化代码，失败时自动反思修正。
        
        Args:
            code: 初始生成的 Python 可视化代码
            df: 查询结果 DataFrame
            output_path: 图表输出路径
            column_list: DataFrame 列名列表（用于修正时提示）
        
        Returns:
            (success: bool, final_error: str | None)
        """
        current_code = code
        last_error = None

        for i in range(self.max_iterations):
            local_scope = {
                'df': df,
                'pd': pd,
                'plt': plt,
                'output_filename': output_path
            }
            try:
                # P0: RCE 安全防护，清空 __builtins__ 防止恶意调用内置函数
                safe_globals = {
                    'pd': pd, 
                    'plt': plt, 
                    '__builtins__': {}
                }
                exec(current_code, safe_globals, local_scope)

                if os.path.exists(output_path):
                    print(f"[VizCodeReflector] 图表生成成功（第 {i + 1} 次尝试）")
                    return True, None
                else:
                    last_error = f"代码执行完毕，但输出文件 '{output_path}' 未找到。代码可能未调用 plt.savefig()。"

            except Exception as e:
                last_error = str(e)

            print(f"[VizCodeReflector] 第 {i + 1} 次执行失败: {last_error}")

            if i < self.max_iterations - 1:
                reflection_prompt = f"""你是 Python 数据可视化专家。以下代码执行出错，请审查并修正。

【执行出错的代码】
```python
{current_code}
```

【错误信息】
{last_error}

【可用的 DataFrame 列名】
{', '.join(column_list)}

请直接输出修正后的完整 Python 代码，放在 ```python ... ``` 代码块中。不要有任何解释。
代码中 `df` 已预先定义，无需重新加载数据。图表需保存到路径: {output_path}"""

                response = self.llm.invoke([
                    {"role": "system", "content": "你是 Python 数据可视化专家，专门修正 matplotlib 代码错误。"},
                    {"role": "user", "content": reflection_prompt}
                ])
                current_code = _extract_code(response.content)
                print(f"[VizCodeReflector] 修正后的代码已就绪，准备重试...")

        return False, f"可视化代码自纠错失败（{self.max_iterations} 次后仍有错误）: {last_error}"
