"""The tool-calling agent, ported from notebooks/agents-in-langchain.ipynb.

The notebook used the legacy ReAct prompt + AgentExecutor. LangChain 1.x's
create_agent does the same loop (think -> call tool -> observe -> answer) with
native tool calling, and lets us stream each step to the UI.
"""

import re
from collections.abc import Iterator
from datetime import date
from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_groq import ChatGroq
from pydantic import SecretStr

from .config import settings
from .tools import TOOLS

SYSTEM_PROMPT = """You are a helpful AI agent with access to tools.
Today's date is {today}.

- Use `web_search` for facts, recent events, people, places, or anything you are unsure about.
- Use `get_weather` for current weather in a city.
- For multi-part questions, work step by step: e.g. find the city first, then get its weather.
- Do not invent facts. If the tools don't give an answer, say so.
- Answer concisely in Markdown. Mention where information came from when it helps."""

TOOL_RESULT_PREVIEW = 4000  # characters of a tool result sent to the UI

# gpt-oss models sometimes add citation markers like 【source】; strip them.
_CITATION = re.compile(r"\s*【[^】]*】")


def build_agent():
    llm = ChatGroq(
        model=settings.chat_model,
        temperature=settings.temperature,
        api_key=SecretStr(settings.groq_api_key),
    )
    return create_agent(
        llm,
        tools=TOOLS,
        system_prompt=SYSTEM_PROMPT.format(today=date.today().strftime("%d %B %Y")),
    )


def _text(message) -> str:
    return str(message.text or "")


def stream_agent(history: list[dict]) -> Iterator[dict]:
    """Run the agent on a conversation and yield UI events:

    {"type": "tool_call", "id", "name", "args"}
    {"type": "tool_result", "id", "name", "content"}
    {"type": "answer", "text"}
    """
    messages = [(m["role"], m["content"]) for m in history[-settings.max_history :]]
    agent_input: Any = {"messages": messages}
    agent = build_agent()
    # Each tool round is a model step plus a tool step.
    config: RunnableConfig = {"recursion_limit": settings.max_steps * 2 + 1}

    answered = False
    for update in agent.stream(agent_input, config=config, stream_mode="updates"):
        for node_output in update.values():
            if not node_output:
                continue
            for msg in node_output.get("messages", []):
                if isinstance(msg, AIMessage):
                    for call in msg.tool_calls:
                        yield {"type": "tool_call", "id": call["id"], "name": call["name"], "args": call["args"]}
                    answer = _CITATION.sub("", _text(msg)).strip()
                    if not msg.tool_calls and answer:
                        answered = True
                        yield {"type": "answer", "text": answer}
                elif isinstance(msg, ToolMessage):
                    yield {
                        "type": "tool_result",
                        "id": msg.tool_call_id,
                        "name": msg.name,
                        "content": _text(msg)[:TOOL_RESULT_PREVIEW],
                    }
    if not answered:
        yield {"type": "answer", "text": "I couldn't come up with an answer. Please try rephrasing."}
