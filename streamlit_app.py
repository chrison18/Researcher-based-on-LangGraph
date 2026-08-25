"""
Streamlit 本地调试工具（原模板保留，仅用于本地开发调试，不对外上线）。

功能：
  - 输入研究主题，调用后端 SSE 流式接口
  - 实时展示 Agent 执行轨迹（trace 时间线）
  - 展示最终 Markdown 研究报告
  - 支持 thread_id 多轮会话

使用方式：
  streamlit run streamlit_app.py

注意：需先启动 FastAPI 后端（uvicorn app.api.main:app --reload）。
"""
import json
import os

import httpx
import streamlit as st

# 后端地址，本地调试默认 8001 端口
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8001")

st.set_page_config(page_title="深度研究助手 - 本地调试", page_icon="🔬", layout="wide")

st.title("🔬 深度研究助手 - 本地调试面板")
st.caption("本工具仅用于本地开发调试，正式前端由个人作品集网站实现。")

# ===== 侧边栏：会话配置 =====
with st.sidebar:
    st.header("会话配置")
    thread_id = st.text_input(
        "Thread ID（留空自动新建）",
        value=st.session_state.get("thread_id", ""),
        help="多轮对话需保持相同 thread_id",
    )
    if thread_id:
        st.session_state["thread_id"] = thread_id

    st.divider()
    st.markdown(f"**后端地址**: `{BACKEND_URL}`")
    if st.button("清空当前会话状态"):
        for key in ["trace", "report", "thread_id"]:
            st.session_state.pop(key, None)
        st.rerun()

# ===== 主区域：研究输入 =====
col1, col2 = st.columns([3, 1])
with col1:
    topic = st.text_input(
        "研究主题",
        placeholder="例如：LangGraph 在企业级 Agent 中的应用实践",
        key="topic_input",
    )
with col2:
    st.write("")  # 对齐
    run_clicked = st.button("开始研究", type="primary", use_container_width=True)

# ===== 执行区域 =====
if run_clicked and topic.strip():
    # 清空上一次结果
    st.session_state["trace"] = []
    st.session_state["report"] = ""

    # 如果没有 thread_id，由后端生成，这里先占位
    current_thread = thread_id.strip() or None

    trace_placeholder = st.container()
    report_placeholder = st.container()

    with st.spinner("Agent 正在研究中..."):
        try:
            # 调用 SSE 流式接口
            with httpx.stream(
                "POST",
                f"{BACKEND_URL}/api/research/stream",
                json={"topic": topic.strip(), "thread_id": current_thread},
                timeout=300.0,
            ) as response:
                response.raise_for_status()

                # 逐行解析 SSE 事件
                event_type = None
                for line in response.iter_lines():
                    if line.startswith("event:"):
                        event_type = line[6:].strip()
                    elif line.startswith("data:") and event_type:
                        data_str = line[5:].strip()
                        try:
                            data = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        if event_type == "trace":
                            st.session_state["trace"].append(data)
                            # 实时更新 trace 展示
                            with trace_placeholder:
                                with st.expander(f"📋 执行轨迹 ({len(st.session_state['trace'])} 步)", expanded=True):
                                    for step in st.session_state["trace"]:
                                        node = step.get("node_name", "unknown")
                                        thought = step.get("thought", "")
                                        tool = step.get("tool_name")
                                        ts = step.get("timestamp", "")[-15:-7]  # 取时间部分
                                        st.markdown(f"**[{ts}] `{node}`**")
                                        if thought:
                                            st.write(thought)
                                        if tool:
                                            st.caption(f"工具: {tool}")
                                        st.divider()

                        elif event_type == "report":
                            st.session_state["report"] = data.get("report", "")
                            with report_placeholder:
                                st.subheader("📄 研究报告")
                                st.markdown(st.session_state["report"])

                        elif event_type == "done":
                            tid = data.get("thread_id", "")
                            if tid and not current_thread:
                                st.session_state["thread_id"] = tid
                                current_thread = tid
                            st.success(f"研究完成！Thread ID: `{current_thread}`")

                        elif event_type == "error":
                            st.error(f"错误 [{data.get('code')}]: {data.get('message')}")
                            if data.get("detail"):
                                st.caption(data["detail"])

        except httpx.ConnectError:
            st.error(f"无法连接后端服务: {BACKEND_URL}")
            st.caption("请先启动后端: `uvicorn app.api.main:app --reload`")
        except Exception as e:
            st.error(f"请求失败: {str(e)}")

# ===== 无执行时的提示 =====
elif not run_clicked:
    st.info("👆 输入研究主题后点击「开始研究」，查看 Agent 执行轨迹和研究报告。")

    # 如果有历史结果，展示出来
    if st.session_state.get("trace"):
        with st.expander(f"📋 历史执行轨迹 ({len(st.session_state['trace'])} 步)"):
            for step in st.session_state["trace"]:
                st.markdown(f"**`{step.get('node_name')}`**: {step.get('thought', '')}")
    if st.session_state.get("report"):
        st.subheader("📄 历史研究报告")
        st.markdown(st.session_state["report"])
