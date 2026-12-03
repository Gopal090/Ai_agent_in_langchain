# AI Agent in LangChain

A tool-using AI agent with a chat interface. Ask a question and the agent decides which tools to use, calls them step by step, and shows its work as it goes: every search and weather lookup appears live, with the raw results one click away.

Built with **LangChain**, **Groq**, and **FastAPI**, with a plain HTML/CSS/JS frontend.

![Screenshot](docs/screenshot.png)

## Features

- **Tool-calling agent** using LangChain 1.x `create_agent`, running on Groq (`openai/gpt-oss-120b` by default)
- **Web search** with DuckDuckGo (no key needed); optional [Tavily](https://tavily.com) for more reliable results
- **Live weather** from Weatherstack, automatically falling back to [Open-Meteo](https://open-meteo.com) (free, no key) when there is no key or the quota runs out
- **Multi-step reasoning**: for example, find a state's capital first, then check its weather
- **Live step-by-step view**: answers stream over Server-Sent Events, so each tool call appears as it happens
- **Multi-turn chat**: follow-up questions keep the conversation context
- Markdown answers, a stop button, a "New chat" button, and example prompts
- Clear error messages for missing or invalid keys, Groq rate limits, retired models and tool failures

## How it works

```mermaid
flowchart LR
    U[User question] --> A{Agent<br/>Groq LLM}
    A -- needs facts --> S[web_search<br/>DuckDuckGo / Tavily]
    A -- needs weather --> W[get_weather<br/>Weatherstack / Open-Meteo]
    S --> A
    W --> A
    A -- done --> F[Final answer]
    A -. each step streamed .-> UI[Chat UI]
```

The agent loops through **think → call a tool → read the result** until it can answer. The backend streams these events to the browser:

| Event | Meaning |
|---|---|
| `tool_call` | The agent decided to use a tool (name and arguments) |
| `tool_result` | The tool's output |
| `answer` | The final answer, in Markdown |
| `error` | Something failed, with a readable message |

The original prototype (a classic ReAct agent with `AgentExecutor`) is in [`notebooks/agents-in-langchain.ipynb`](notebooks/agents-in-langchain.ipynb).

## Project structure

```
├── app/
│   ├── main.py       # FastAPI: streaming /api/chat, /api/health, serves the UI
│   ├── agent.py      # create_agent + Groq LLM, streams steps as events
│   ├── tools.py      # web_search and get_weather tools
│   └── config.py     # settings from .env
├── static/
│   ├── index.html    # chat UI
│   ├── styles.css
│   └── app.js        # streaming client, step cards, Markdown rendering
├── notebooks/
│   └── agents-in-langchain.ipynb   # original prototype
├── docs/screenshot.png
├── requirements.txt
└── .env.example
```

## Getting started

**Requirements:** Python 3.10+ and a free [Groq API key](https://console.groq.com/keys).

```bash
git clone https://github.com/Gopal090/Ai_agent_in_langchain.git
cd Ai_agent_in_langchain

python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

Create your `.env` file and add your key:

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

```
GROQ_API_KEY=gsk_...
```

Run the server:

```bash
uvicorn app.main:app --reload
```

Open **http://localhost:8000** and ask something, or click one of the example prompts.

## API

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/health` | – | model name and which keys are configured |
| POST | `/api/chat` | `{"messages": [{"role": "user", "content": "..."}]}` | `text/event-stream` of the events above |

Send the whole conversation (`user` and `assistant` messages) in `messages` to keep context. Try it from the terminal:

```bash
curl -N -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What is the weather in Bhopal?"}]}'
```

## Configuration

| Variable | Default | |
|---|---|---|
| `GROQ_API_KEY` | – | required |
| `WEATHERSTACK_API_KEY` | – | optional; Open-Meteo is used without it |
| `TAVILY_API_KEY` | – | optional; DuckDuckGo is used without it |
| `CHAT_MODEL` | `openai/gpt-oss-120b` | any current [Groq model](https://console.groq.com/docs/models) with tool calling |
| `TEMPERATURE` | `0.2` | |
| `MAX_STEPS` | `8` | most tool calls per question |
| `MAX_HISTORY` | `20` | past messages sent to the model |

## Limitations

- DuckDuckGo sometimes blocks automated searches, depending on your network. The agent then says it couldn't search. Adding a `TAVILY_API_KEY` fixes this.
- Groq retires models from time to time. If you see a "model not found" error, set `CHAT_MODEL` in `.env` to a current model.
- The agent can make mistakes, so check important facts.

## Author

**Gopal Kaushik**: [GitHub](https://github.com/Gopal090) | [LinkedIn](https://www.linkedin.com/in/gopal-kaushik-36b89a26b/) | [Portfolio](https://gopal090.github.io)
