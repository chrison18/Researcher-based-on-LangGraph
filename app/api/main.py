"""
FastAPI 应用入口：创建 app 实例，注册中间件、异常处理器和路由。

分层原则：本文件只做应用组装，不包含任何 Agent 业务逻辑。
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.routes import router
from app.api.exceptions import (
    AppError,
    app_error_handler,
    unhandled_exception_handler,
)


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用实例。"""
    app = FastAPI(
        title="深度研究助手 Agent 后端",
        description="基于 LangGraph 的深度研究助手服务，提供 REST + SSE 接口，供个人作品集前端调用。",
        version="1.0.0",
        debug=settings.app.debug,
    )

    # ===== CORS 中间件 =====
    # 个人作品集前端跨域调用，开发阶段允许所有来源；生产环境应收紧
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],       # 开发用；生产环境替换为具体域名
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ===== 异常处理器 =====
    # 自定义应用异常 → 结构化 JSON
    app.add_exception_handler(AppError, app_error_handler)
    # 兜底：所有未捕获异常 → 通用错误，不暴露堆栈
    app.add_exception_handler(Exception, unhandled_exception_handler)

    # ===== 注册路由 =====
    app.include_router(router)

    return app


# 全局 app 实例，uvicorn 启动时引用
app = create_app()
