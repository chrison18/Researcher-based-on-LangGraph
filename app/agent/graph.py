"""
Graph 定义：将业务节点组装为深度研究工作流。

工作流：
  START → planner → search → judge → (条件边)
    ├─ 信息不足且未达最大轮次 → search（继续搜索循环）
    └─ 信息充足 / 达到最大轮次 → writer → reviewer(可选) → END

使用 LangGraph MemorySaver 做 checkpoint，支持 thread_id 多轮会话记忆。
"""
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from app.config import settings
from app.agent.state import ResearchState
from app.agent.nodes import (
    planner_node,
    search_node,
    judge_node,
    writer_node,
    reviewer_node,
)


def _route_after_judge(state: ResearchState) -> str:
    """
    judge 节点后的条件路由。

    判定逻辑：
      1. 信息充足 → 进入撰写
      2. 已达最大搜索轮次 → 强制进入撰写（防止死循环）
      3. 信息不足且未达上限 → 继续搜索
    """
    if state.get("information_sufficient", False):
        return "writer"
    if state.get("search_round", 0) >= settings.agent.max_search_rounds:
        return "writer"
    return "search"


def _route_after_writer(state: ResearchState) -> str:
    """
    writer 节点后的路由：根据开关决定是否进入 Reviewer 自检。
    """
    if settings.agent.enable_reviewer:
        return "reviewer"
    return END


def build_graph():
    """
    构建并编译深度研究 Graph。

    Returns:
        编译后的 LangGraph 实例（带 checkpoint）
    """
    # 创建 StateGraph
    graph = StateGraph(ResearchState)

    # 注册所有业务节点
    graph.add_node("planner", planner_node)
    graph.add_node("search", search_node)
    graph.add_node("judge", judge_node)
    graph.add_node("writer", writer_node)
    graph.add_node("reviewer", reviewer_node)

    # 固定边：START → planner → search → judge
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "search")
    graph.add_edge("search", "judge")

    # 条件边：judge → search（继续循环）或 writer（开始撰写）
    graph.add_conditional_edges(
        "judge",
        _route_after_judge,
        {
            "search": "search",
            "writer": "writer",
        },
    )

    # 条件边：writer → reviewer（自检）或 END（跳过自检）
    graph.add_conditional_edges(
        "writer",
        _route_after_writer,
        {
            "reviewer": "reviewer",
            END: END,
        },
    )

    # reviewer → END
    graph.add_edge("reviewer", END)

    # 使用 MemorySaver 做 checkpoint，支持 thread_id 会话记忆
    # KISS：内存级 checkpoint 足够作品集项目使用，无需引入数据库
    memory = MemorySaver()

    # 编译 Graph
    compiled_graph = graph.compile(checkpointer=memory)

    return compiled_graph


# 全局单例：Graph 只需编译一次，后续请求复用
research_graph = build_graph()
