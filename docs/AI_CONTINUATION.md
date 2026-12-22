# AI Continuation Guide

This document is written so **any AI coding agent** can continue this project without guessing.

## Current Status (as of initial commit)

### Done
- Full project scaffold
- Config via pydantic-settings + `.env`
- Telegram bot (python-telegram-bot) working path
- Agent core with memory + basic tools
- LLM support: OpenAI, Groq, Ollama
- Bangla + English system prompts
- Simple file-based per-user memory

### Not Done / Next Priority
1. **WhatsApp full integration**
   - Recommended: Node.js Baileys bridge
   - Python side: FastAPI/Flask endpoint that receives `{user_id, message}` and returns reply
   - Session persistence for WhatsApp QR login

2. **Better memory**
   - Switch from plain JSON to vector memory (ChromaDB or FAISS)
   - Summarization of old conversations

3. **More tools**
   - Real web search (Tavily / Serper / DuckDuckGo)
   - File operations (safe sandbox)
   - Shell execution (restricted)
   - Calendar / reminders

4. **Proactive agent**
   - Cron / APScheduler for scheduled messages
   - "Check my email" style background tasks

5. **Production**
   - Dockerfile + docker-compose
   - systemd service file
   - Multi-user auth / rate limiting

## How to extend safely

- Keep `agent/core.py` as the single entry for chat logic
- Add new tools only in `agent/tools.py` + `TOOL_DEFINITIONS`
- Channel code should only translate messages → `Agent.chat()` → reply
- Never hardcode API keys

## Suggested next commit tasks for an AI

1. Implement a minimal FastAPI bridge (`bridge/api.py`) that WhatsApp Node can call
2. Add real DuckDuckGo or Tavily search in `web_search`
3. Add `Dockerfile` and `docker-compose.yml`
4. Improve language detection (langdetect library)
5. Add `/help` and `/lang` commands in Telegram

## Author notes

Repo owner: sayan9168  
Project goal: OpenClaw-style personal agent optimized for Bangla + South Asia users.
