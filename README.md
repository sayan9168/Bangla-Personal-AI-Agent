# Bangla Personal AI Agent

**Self-hosted Personal AI Agent** (OpenClaw-style) with **Telegram + WhatsApp** support.

- Bangla + English
- Persistent memory
- Tool calling
- Designed so other AIs can continue development easily

**GitHub**: https://github.com/sayan9168/Bangla-Personal-AI-Agent  
**Author**: Sayan Mahata (@sayan9168)

---

## Features (MVP + Roadmap)

### Working / Scaffold Ready
- [x] Project structure
- [x] Config system (`.env`)
- [x] Telegram channel (python-telegram-bot)
- [x] WhatsApp channel (stub + Baileys/WhatsApp Web ready structure)
- [x] Multi-language system prompt (Bangla + English)
- [x] Simple file-based memory
- [x] Basic tool system (web search, calculator, datetime)
- [x] LLM providers: OpenAI / Groq / Ollama (local)

### Next Steps (for AI continuation)
- [ ] Full WhatsApp Web integration (Baileys or whatsapp-web.js via Node bridge)
- [ ] Vector memory (Chroma / FAISS)
- [ ] Tool: file read/write, shell (safe), calendar
- [ ] Scheduled tasks / proactive messages
- [ ] Multi-user / multi-session support
- [ ] Web UI dashboard
- [ ] Docker + systemd service

---

## Quick Start

### 1. Clone
```bash
git clone https://github.com/sayan9168/Bangla-Personal-AI-Agent.git
cd Bangla-Personal-AI-Agent
```

### 2. Install
```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Config
```bash
cp .env.example .env
# Edit .env with your keys
```

### 4. Run
```bash
python main.py
```

---

## Environment Variables

See `.env.example`

| Variable | Description |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | From @BotFather |
| `LLM_PROVIDER` | `openai` / `groq` / `ollama` |
| `OPENAI_API_KEY` / `GROQ_API_KEY` | API keys |
| `OLLAMA_BASE_URL` | Default `http://localhost:11434` |
| `MODEL_NAME` | e.g. `llama3.2`, `gpt-4o-mini`, `llama-3.3-70b-versatile` |
| `DEFAULT_LANGUAGE` | `bn` or `en` |
| `WHATSAPP_ENABLED` | `true` / `false` |

---

## Architecture

```
Bangla-Personal-AI-Agent/
├── main.py                 # Entry point
├── config.py               # Settings from .env
├── agent/
│   ├── core.py             # Main agent loop
│   ├── llm.py              # LLM providers
│   ├── memory.py           # Memory system
│   └── tools.py            # Tool registry + implementations
├── channels/
│   ├── telegram_bot.py     # Telegram handler
│   └── whatsapp_bot.py     # WhatsApp (stub + instructions)
├── prompts/
│   └── system.py           # System prompts (Bangla + English)
├── data/                   # Runtime data (memory, sessions)
├── docs/
│   └── AI_CONTINUATION.md  # Instructions for other AIs
└── requirements.txt
```

---

## For Other AIs / Contributors

Read **`docs/AI_CONTINUATION.md`** first.  
It contains the exact current state, missing pieces, and recommended next tasks.

---

## License

MIT
