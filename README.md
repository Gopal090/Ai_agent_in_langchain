# AI Agent in LangChain

A chat app with an AI agent that can search the web and check live weather. It decides which tools to use and shows each step as it works.

Built with LangChain, Groq and FastAPI.

## Features

- Web search (DuckDuckGo)
- Current weather (Weatherstack, with Open-Meteo as a free fallback)
- Multi-step questions, e.g. "Find the capital of Madhya Pradesh, then its weather"
- Live view of each tool step, plus follow-up questions

## Setup

```bash
git clone https://github.com/Gopal090/Ai_agent_in_langchain.git
cd Ai_agent_in_langchain
python -m venv venv
venv\Scripts\activate        # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env       # macOS/Linux: cp .env.example .env
```

Add your free [Groq API key](https://console.groq.com/keys) to `.env`:

```
GROQ_API_KEY=your-key-here
```

## Run

```bash
uvicorn app.main:app --reload
```

Then open the link shown in the terminal in your browser.

## Author

**Gopal Kaushik**: [GitHub](https://github.com/Gopal090) | [LinkedIn](https://www.linkedin.com/in/gopal-kaushik-36b89a26b/) | [Portfolio](https://gopal090.github.io)
