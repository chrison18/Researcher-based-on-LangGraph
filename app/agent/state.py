"""
Agent Graph State 定义。

【我方新增扩展】在原模板基础 State 上增加 trace 字段，
记录每一步节点名称、思考内容、工具调用与返回结果，
用于前端可视化展示 Agent 执行轨迹。

使用 TypedDict 定义 LangGraph State；
对需要累积的列表字段使用 operator.add 作为 reducer，
实现多轮追加而非覆盖。
"""
import operator
from typing import Annotated, TypedDict


class ResearchState(TypedDict, total=False):
    """
    深度研究助手的 Graph State。

    total=False 表示所有字段均可选，节点只需返回自己修改的字段。
    """
    # ===== 研究主题 =====
    topic: str

    # ===== 搜索相关 =====
    search_keywords: list[str]                                    # 当前批次搜索关键词
    search_results: Annotated[list[dict], operator.add]          # 累积的搜索结果（每条含 title/url/content）
    search_round: int                                              # 当前搜索轮次（从 0 开始）

    # ===== 信息充足判断 =====
    information_sufficient: bool                                   # judge 节点输出：信息是否足够支撑报告

    # ===== 最终报告 =====
    report: str                                                    # 最终 Markdown 研究报告

    # ===== 【我方新增】执行轨迹 =====
    # 每一步节点的执行记录，累积追加，用于前端可视化
    trace: Annotated[list[dict], operator.add]
