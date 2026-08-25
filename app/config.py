"""
配置层：统一从环境变量读取所有密钥、模型参数和行为开关。
禁止在业务代码中硬编码任何密钥或地址。
"""
import os
from dataclasses import dataclass
from dotenv import load_dotenv

# 加载 .env 文件（本地开发用；Docker 中通过 env_file 注入，load_dotenv 不会覆盖已有环境变量）
load_dotenv()


def _get_bool(name: str, default: bool = False) -> bool:
    """读取布尔型环境变量，兼容 true/false/1/0 写法。"""
    val = os.getenv(name, str(default)).strip().lower()
    return val in ("true", "1", "yes", "on")


def _get_int(name: str, default: int) -> int:
    """读取整型环境变量，解析失败时回退默认值。"""
    try:
        return int(os.getenv(name, str(default)))
    except (ValueError, TypeError):
        return default


@dataclass(frozen=True)
class LLMConfig:
    """LLM 配置：DeepSeek 通过 OpenAI 兼容接口访问。"""
    base_url: str
    api_key: str
    model: str


@dataclass(frozen=True)
class SearchConfig:
    """AnySearch 搜索工具配置（支持匿名免费额度）。"""
    api_key: str
    max_results: int


@dataclass(frozen=True)
class AgentConfig:
    """Agent 行为开关。"""
    max_search_rounds: int   # 最大搜索循环轮次，防止死循环
    enable_reviewer: bool     # 是否启用 Reviewer 自检节点


@dataclass(frozen=True)
class AppConfig:
    """服务配置。"""
    host: str
    port: int
    debug: bool


@dataclass(frozen=True)
class Settings:
    """全局配置聚合，业务代码通过 settings 单例访问。"""
    llm: LLMConfig
    search: SearchConfig
    agent: AgentConfig
    app: AppConfig


# ===== 构建全局单例 =====
settings = Settings(
    llm=LLMConfig(
        base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        api_key=os.getenv("LLM_API_KEY", ""),
        model=os.getenv("LLM_MODEL", "deepseek-chat"),
    ),
    search=SearchConfig(
        api_key=os.getenv("ANYSEARCH_API_KEY", ""),
        max_results=_get_int("ANYSEARCH_MAX_RESULTS", 5),
    ),
    agent=AgentConfig(
        max_search_rounds=_get_int("MAX_SEARCH_ROUNDS", 5),
        enable_reviewer=_get_bool("ENABLE_REVIEWER", True),
    ),
    app=AppConfig(
        host=os.getenv("APP_HOST", "0.0.0.0"),
        port=_get_int("APP_PORT", 8001),
        debug=_get_bool("DEBUG", False),
    ),
)
