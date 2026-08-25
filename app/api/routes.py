"""
API 路由层：HTTP 接口定义，仅负责请求/响应处理，不包含 Agent 业务逻辑。

接口清单：
  1. POST /api/research/stream  — SSE 流式研究接口（打字机效果 + 实时 trace）
  2. GET  /api/trace/{thread_id} — 获取指定会话的完整 trace 数据
  3. GET  /api/report/{thread_id} — 导出最终报告为 Markdown 文本
  4. GET  /health                — 健康检查
"""
import json
import uuid
from typing import Generator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse, JSONResponse

from app.schemas import ResearchRequest, TraceResponse, ReportExportResponse
from app.api.exceptions import NotFoundError, ParamError, LLMApiError, SearchApiError, InternalError
from app.agent.graph import research_graph


router = APIRouter(prefix="/api", tags=["research"])


def _ensure_thread_id(thread_id: str | None) -> str:
    """如果未传 thread_id，生成一个短 UUID 作为新会话标识。"""
    return thread_id or uuid.uuid4().hex[:16]


def _get_thread_state(thread_id: str):
    """
    从 checkpoint 中获取指定 thread_id 的最新状态。
    不存在时抛出 NotFoundError。
    """
    config = {"configurable": {"thread_id": thread_id}}
    state = research_graph.get_state(config)
    if state.values is None or not state.values:
        raise NotFoundError(
            message=f"会话 {thread_id} 不存在或尚无数据",
            detail="请先调用 /api/research/stream 创建会话并执行研究",
        )
    return state


# ============================================
# SSE 事件生成器
# ============================================

def _sse_format(event: str, data: dict) -> str:
    """格式化一条 SSE 事件：event: xxx\\ndata: json\\n\\n"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _research_stream_generator(topic: str, thread_id: str) -> Generator[str, None, None]:
    """
    核心流式生成器：执行 Graph 并逐节点推送 SSE 事件。

    事件类型：
      - trace  : 某个节点执行完成，附带该节点的 trace 记录
      - report : 报告生成完成（writer 或 reviewer 节点产出）
      - done   : 整个研究流程结束
      - error  : 执行过程中发生错误
    """
    config = {"configurable": {"thread_id": thread_id}}
    inputs = {"topic": topic}

    try:
        # stream_mode="updates"：每次 yield 一个节点的状态增量
        for update in research_graph.stream(inputs, config, stream_mode="updates"):
            for node_name, state_update in update.items():
                # 推送该节点的 trace 记录（每个节点返回 trace: [step]）
                new_trace = state_update.get("trace", [])
                for step in new_trace:
                    yield _sse_format("trace", step)

                # 如果该节点产出了报告，推送报告内容
                if "report" in state_update and state_update["report"]:
                    yield _sse_format("report", {
                        "node": node_name,
                        "report": state_update["report"],
                    })

        # 流程正常结束
        yield _sse_format("done", {"thread_id": thread_id})

    except Exception as exc:
        # 异常分类：尽量识别 LLM / 搜索错误，其余归为内部错误
        exc_str = str(exc).lower()
        if "anysearch" in exc_str or "rate limit" in exc_str or "429" in exc_str:
            error = SearchApiError(detail=str(exc)[:300])
        elif "openai" in exc_str or "api" in exc_str or "timeout" in exc_str or "deepseek" in exc_str:
            error = LLMApiError(detail=str(exc)[:300])
        else:
            error = InternalError(detail=str(exc)[:300])

        yield _sse_format("error", {
            "code": error.code,
            "message": error.message,
            "detail": error.detail,
        })


# ============================================
# 接口 1：SSE 流式研究
# ============================================

@router.post("/research/stream")
async def research_stream(request: ResearchRequest):
    """
    深度研究 SSE 流式接口。

    - 输入研究主题，Agent 自动执行规划→搜索→判断→撰写→自检全流程
    - 通过 SSE 实时推送每个节点的 trace 和最终报告
    - 前端可据此渲染执行轨迹时间线 + 报告打字机效果
    - 传入 thread_id 可延续历史会话（多轮对话）
    """
    if not request.topic or not request.topic.strip():
        raise ParamError(message="研究主题不能为空", detail="topic 字段为必填项")

    thread_id = _ensure_thread_id(request.thread_id)

    # 返回 SSE 流式响应
    return StreamingResponse(
        _research_stream_generator(request.topic.strip(), thread_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲，确保 SSE 实时推送
        },
    )


# ============================================
# 接口 2：获取指定 thread_id 的完整 trace
# ============================================

@router.get("/trace/{thread_id}", response_model=TraceResponse)
async def get_trace(thread_id: str):
    """
    获取指定会话的完整执行轨迹数据。

    用于前端在页面刷新后重新加载历史会话的 trace，
    或在非流式场景下一次性获取完整执行链路。
    """
    state = _get_thread_state(thread_id)
    trace = state.values.get("trace", [])
    return TraceResponse(thread_id=thread_id, trace=trace)


# ============================================
# 接口 3：导出最终报告为 Markdown
# ============================================

@router.get("/report/{thread_id}")
async def export_report(thread_id: str):
    """
    导出指定会话的最终研究报告为 Markdown 文本。

    返回 JSON 结构，report 字段为完整 Markdown 文本，
    前端可直接渲染或提供下载。
    """
    state = _get_thread_state(thread_id)
    report = state.values.get("report", "")
    if not report:
        raise NotFoundError(
            message=f"会话 {thread_id} 尚未生成报告",
            detail="研究流程可能尚未完成，请稍后重试",
        )
    return ReportExportResponse(thread_id=thread_id, report=report)


# ============================================
# 健康检查
# ============================================

@router.get("/health")
async def health_check():
    """服务健康检查接口。"""
    return {"status": "ok", "service": "research-agent-backend"}
