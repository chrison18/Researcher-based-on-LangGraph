"""
Agent 业务节点：深度研究流程的每个步骤。

节点清单：
  1. planner   — 规划：拆解主题，生成搜索关键词
  2. search    — 搜索：调用 AnySearch 获取外部资料
  3. judge     — 判断：信息是否足够，不足则生成新关键词
  4. writer    — 撰写：生成 Markdown 研究报告（带来源引用）
  5. reviewer  — 自检：对报告做简单校验补全（可选节点）

【我方新增】每个节点执行后都会向 state.trace 追加一条记录，
包含节点名、思考内容、工具调用与返回结果，用于前端可视化。
"""
import json
import re
from datetime import datetime

from langchain_openai import ChatOpenAI

from app.config import settings
from app.agent.state import ResearchState
from app.agent.tools import search_web


# ============================================
# LLM 懒加载（DeepSeek，OpenAI 兼容接口）
# 原模板硬编码 OpenAI，此处改为从环境变量读取 base_url/api_key/model
# 懒加载原因：新版 openai 库在实例化时校验密钥，模块导入时空密钥会报错；
# 且懒加载避免模块导入副作用，符合 KISS 原则。
# ============================================
_llm_instance: ChatOpenAI | None = None


def get_llm() -> ChatOpenAI:
    """获取 LLM 实例，首次调用时初始化，后续复用。"""
    global _llm_instance
    if _llm_instance is None:
        _llm_instance = ChatOpenAI(
            base_url=settings.llm.base_url,
            api_key=settings.llm.api_key,
            model=settings.llm.model,
            temperature=0.3,
        )
    return _llm_instance


# ============================================
# 工具函数
# ============================================

def _make_trace_step(
    node_name: str,
    thought: str = "",
    tool_name: str | None = None,
    tool_input=None,
    tool_output=None,
) -> dict:
    """
    构造一条 trace 记录。

    【我方新增】统一 trace 格式，前端可按此结构渲染执行轨迹时间线。
    """
    return {
        "node_name": node_name,
        "thought": thought,
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_output": tool_output,
        "timestamp": datetime.now().isoformat(),
    }


def _extract_json(text: str):
    """
    从 LLM 输出中提取 JSON 对象/数组。

    兼容三种情况：
      1. 直接就是 JSON
      2. 被 ```json ... ``` 代码块包裹
      3. 文本中夹杂 JSON，取第一个完整 { } 或 [ ]
    """
    text = text.strip()
    # 情况1：直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 情况2：提取 markdown 代码块
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass
    # 情况3：提取第一个完整 JSON 片段
    match = re.search(r"[\[\{].*[\]\}]", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return None


def _format_search_results(results: list[dict]) -> str:
    """将搜索结果格式化为 LLM 可读的文本，编号并标注来源。"""
    if not results:
        return "（暂无搜索结果）"
    lines = []
    for i, r in enumerate(results, 1):
        title = r.get("title", "无标题")
        url = r.get("url", "")
        content = r.get("content", "")[:300]  # 截断过长内容，控制 token
        lines.append(f"[{i}] {title}\n    来源: {url}\n    摘要: {content}")
    return "\n\n".join(lines)


# ============================================
# 节点 1：规划 — 拆解主题，生成搜索关键词
# ============================================

def planner_node(state: ResearchState) -> dict:
    """
    规划节点：根据研究主题生成第一批搜索关键词。

    让 LLM 从多个角度拆解主题，返回 3-5 个搜索关键词。
    """
    topic = state["topic"]

    prompt = f"""你是一个深度研究助手。请围绕以下研究主题，从多个角度拆解并生成 3-5 个精准的搜索关键词，用于后续网页搜索搜集资料。

研究主题：{topic}

要求：
1. 关键词应覆盖主题的不同侧面（定义、背景、现状、争议、案例等）
2. 每个关键词独立成词或短语，适合直接输入搜索引擎
3. 只返回 JSON 数组，不要其他解释文字

返回格式示例：
["关键词1", "关键词2", "关键词3"]"""

    response = get_llm().invoke(prompt)
    keywords = _extract_json(response.content)

    # 解析失败时的兜底：用主题本身作为关键词
    if not isinstance(keywords, list) or len(keywords) == 0:
        keywords = [topic]

    trace = _make_trace_step(
        node_name="planner",
        thought=f"围绕主题「{topic}」生成了 {len(keywords)} 个搜索关键词：{keywords}",
    )

    return {
        "search_keywords": keywords,
        "search_round": 0,
        "trace": [trace],
    }


# ============================================
# 节点 2：搜索 — 调用 AnySearch 获取外部资料
# ============================================

def search_node(state: ResearchState) -> dict:
    """
    搜索节点：对当前批次关键词逐一执行 AnySearch 网页搜索，累积结果。
    """
    keywords = state.get("search_keywords", [])
    all_results = []

    for kw in keywords:
        try:
            results = search_web(kw)
            all_results.extend(results)
        except Exception as e:
            # 单个关键词搜索失败不中断整体流程，记录后继续
            all_results.append({
                "title": f"[搜索失败] {kw}",
                "url": "",
                "content": f"搜索关键词「{kw}」时出错：{str(e)[:100]}",
            })

    current_round = state.get("search_round", 0) + 1

    trace = _make_trace_step(
        node_name="search",
        thought=f"第 {current_round} 轮搜索，对 {len(keywords)} 个关键词执行搜索，获得 {len(all_results)} 条结果",
        tool_name="AnySearch",
        tool_input=keywords,
        tool_output=[{"title": r.get("title", ""), "url": r.get("url", "")} for r in all_results],
    )

    return {
        "search_results": all_results,   # reducer=operator.add 会自动累积
        "search_round": current_round,
        "trace": [trace],
    }


# ============================================
# 节点 3：判断 — 信息是否足够，不足则生成新关键词
# ============================================

def judge_node(state: ResearchState) -> dict:
    """
    判断节点：评估当前搜索结果是否足够支撑一份完整研究报告。

    - 信息充足：设置 information_sufficient=True，进入撰写
    - 信息不足：设置 information_sufficient=False，并生成新一批搜索关键词
    """
    topic = state["topic"]
    results = state.get("search_results", [])
    current_round = state.get("search_round", 0)

    results_text = _format_search_results(results)

    prompt = f"""你是一个深度研究助手的信息评估员。请判断以下搜索结果是否足够支撑一份关于「{topic}」的完整研究报告。

当前搜索轮次：{current_round}
搜索结果（共 {len(results)} 条）：
{results_text}

请从以下维度评估：
1. 信息覆盖度：是否覆盖了主题的主要方面？
2. 信息深度：是否有足够细节支撑论述？
3. 来源多样性：来源是否足够多元？

如果信息不足，请指出缺失的方面，并生成 2-3 个新的搜索关键词来弥补。

返回 JSON 格式：
{{
  "sufficient": true/false,
  "reason": "简要说明判断理由",
  "new_keywords": ["关键词1", "关键词2"]  // sufficient 为 false 时必填
}}"""

    response = get_llm().invoke(prompt)
    parsed = _extract_json(response.content)

    # 解析失败兜底：默认信息充足，避免死循环
    if not isinstance(parsed, dict):
        sufficient = True
        reason = "LLM 输出解析失败，默认判定信息充足"
        new_keywords = []
    else:
        sufficient = bool(parsed.get("sufficient", True))
        reason = parsed.get("reason", "")
        new_keywords = parsed.get("new_keywords", [])
        if not isinstance(new_keywords, list):
            new_keywords = []

    trace = _make_trace_step(
        node_name="judge",
        thought=f"第 {current_round} 轮评估：信息{'充足' if sufficient else '不足'}。{reason}"
                + (f" 新关键词：{new_keywords}" if not sufficient and new_keywords else ""),
    )

    result = {
        "information_sufficient": sufficient,
        "trace": [trace],
    }
    # 信息不足时，将新关键词写入 state，供下一轮搜索使用
    if not sufficient and new_keywords:
        result["search_keywords"] = new_keywords

    return result


# ============================================
# 节点 4：撰写 — 生成 Markdown 研究报告
# ============================================

def writer_node(state: ResearchState) -> dict:
    """
    撰写节点：基于搜索结果生成完整的 Markdown 研究报告，附带搜索来源引用。
    """
    topic = state["topic"]
    results = state.get("search_results", [])
    results_text = _format_search_results(results)

    prompt = f"""你是一个专业的深度研究报告撰写者。请基于以下搜索资料，撰写一份关于「{topic}」的完整研究报告。

研究资料：
{results_text}

写作要求：
1. 使用 Markdown 格式，结构清晰，包含标题、小标题、段落
2. 报告结构建议：概述/背景 → 核心内容分析 → 现状与趋势 → 争议与挑战 → 总结与展望
3. 关键事实和数据必须标注来源引用，使用 [^来源编号] 格式，在文末列出参考文献
4. 内容要客观、深入，避免泛泛而谈
5. 只输出报告正文，不要输出"以下是报告"等引导语

参考文献格式：
[^1]: 标题 - URL
[^2]: 标题 - URL"""

    response = get_llm().invoke(prompt)
    report = response.content.strip()

    # 确保报告末尾有参考文献列表（从搜索结果中提取有效 URL）
    valid_sources = [r for r in results if r.get("url")]
    if valid_sources and "[^" not in report:
        # LLM 未添加引用时，自动追加参考文献
        refs = "\n\n## 参考来源\n"
        for i, r in enumerate(valid_sources, 1):
            refs += f"- [{r.get('title', '来源' + str(i))}]({r.get('url', '')})\n"
        report += refs

    trace = _make_trace_step(
        node_name="writer",
        thought=f"基于 {len(results)} 条搜索结果撰写了研究报告，报告长度约 {len(report)} 字符",
    )

    return {
        "report": report,
        "trace": [trace],
    }


# ============================================
# 节点 5：自检 — Reviewer 对报告做简单校验补全（可选节点）
# ============================================

def reviewer_node(state: ResearchState) -> dict:
    """
    Reviewer 自检节点：对生成的报告做简单校验，检查结构完整性、引用覆盖度，
    必要时进行补全。返回改进后的报告。

    【我方新增可选节点】可通过环境变量 ENABLE_REVIEWER 开关控制。
    """
    topic = state["topic"]
    report = state.get("report", "")
    results = state.get("search_results", [])
    results_text = _format_search_results(results)

    prompt = f"""你是一个研究报告审稿人。请审阅以下关于「{topic}」的研究报告，检查：

1. 结构是否完整（是否有清晰的章节划分）
2. 关键论点是否有来源引用支撑
3. 是否有明显的事实遗漏或逻辑断层
4. 语言是否流畅专业

如果报告质量合格，直接返回原报告。
如果需要改进，请返回修改后的完整报告（不要只返回修改意见，要返回完整报告全文）。

原始报告：
{report}

参考资料（可用于补全）：
{results_text}

只返回报告全文，不要输出"修改后的报告"等引导语。"""

    response = get_llm().invoke(prompt)
    reviewed_report = response.content.strip()

    # 如果 Reviewer 返回内容明显比原报告短很多，可能只返回了意见而非全文，保留原报告
    if len(reviewed_report) < len(report) * 0.5:
        reviewed_report = report
        review_note = "Reviewer 返回内容过短，保留原报告"
    else:
        review_note = "Reviewer 已完成校验补全"

    trace = _make_trace_step(
        node_name="reviewer",
        thought=f"{review_note}。原报告 {len(report)} 字符 → 审核后 {len(reviewed_report)} 字符",
    )

    return {
        "report": reviewed_report,
        "trace": [trace],
    }
