"""
数据 Schema 层：定义所有 HTTP 请求/响应模型、Trace 结构。
与 Agent 内部 State 解耦：HTTP 层只认这里的模型，Agent graph 内部用自己的 State。
"""
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


# ============================================
# Trace 相关模型（我方新增：用于前端可视化 Agent 执行轨迹）
# ============================================

class TraceStep(BaseModel):
    """单步执行轨迹：记录一个节点的思考、工具调用与结果。"""
    node_name: str = Field(..., description="执行的节点名称，如 planner/search/judge/writer/reviewer")
    thought: str = Field("", description="该节点的思考内容（LLM 推理摘要）")
    tool_name: Optional[str] = Field(None, description="调用的工具名称，无工具调用时为 null")
    tool_input: Optional[Any] = Field(None, description="工具入参")
    tool_output: Optional[Any] = Field(None, description="工具返回结果")
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat(), description="时间戳")


# ============================================
# 请求模型
# ============================================

class ResearchRequest(BaseModel):
    """深度研究请求。"""
    topic: str = Field(..., min_length=1, description="研究主题")
    thread_id: Optional[str] = Field(None, description="会话线程 ID，不传则新建；多轮对话需保持一致")


# ============================================
# 响应模型
# ============================================

class ResearchResponse(BaseModel):
    """非流式研究响应（SSE 场景下不使用此模型，仅作参考）。"""
    thread_id: str = Field(..., description="会话线程 ID")
    report: str = Field(..., description="最终 Markdown 研究报告")
    trace: list[TraceStep] = Field(default_factory=list, description="完整执行轨迹")


class TraceResponse(BaseModel):
    """获取指定 thread_id 的完整 trace 数据。"""
    thread_id: str
    trace: list[TraceStep] = Field(default_factory=list)


class ReportExportResponse(BaseModel):
    """导出报告为 Markdown 文本。"""
    thread_id: str
    report: str = Field(..., description="Markdown 格式研究报告")


# ============================================
# 统一错误响应
# ============================================

class ErrorResponse(BaseModel):
    """结构化错误响应，不暴露内部堆栈。"""
    code: str = Field(..., description="错误码，如 LLM_ERROR/SEARCH_RATE_LIMITED/PARAM_ERROR/INTERNAL_ERROR")
    message: str = Field(..., description="面向用户的友好错误信息")
    detail: Optional[str] = Field(None, description="可选的补充说明（不含堆栈）")
