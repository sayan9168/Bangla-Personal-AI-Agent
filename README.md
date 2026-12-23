# Bangla Personal AI Agent

**Self-hosted Personal AI Agent** (OpenClaw-style) with **Telegram + WhatsApp** support.

- Bangla + English
- Persistent memory
- Tool calling, reminders and scheduled tasks
- Designed so other AIs can continue development easily

**GitHub**: https://github.com/sayan9168/Bangla-Personal-AI-Agent  
**Author**: Sayan Mahata (@sayan9168)

---

## Features

- **Telegram** bot and **WhatsApp** (linked device, through a Node bridge with Baileys)
- **Web dashboard** in Bangla and English: chat, reminders, calendar, memory, WhatsApp QR code
- Understands **Bangla, Banglish and English** and answers in the same way
- **Memory**: separate conversations per user, automatic summaries, long-term vector memory (FAISS)
- **Reminders and scheduled tasks**: "remind me at 8", "every morning send me the news", "tell me when new mail arrives"
- **Voice messages, photos, PDF and DOCX**: send them on Telegram, WhatsApp or the dashboard
- **To-do list and expense book**, in chat ("ajke cha 20 taka") or on the dashboard
- **Daily briefing**: weather, events, reminders, to-dos and yesterday's spending
- **One memory everywhere**: link Telegram, WhatsApp and the dashboard with `/link`
- **Tools**: web search, reading web pages, weather, calculator, calendar, private file workspace, email reading (IMAP), restricted shell
- **Multi-user**: allow list, admins, rate limit; every user has their own data
- **LLM**: OpenAI, Groq or Ollama (local), all with tool calling and an optional fallback model
- **Docker** and **systemd** files

---

## Quick Start

Needs Python 3.10+. WhatsApp also needs Node.js 20+.

```bash
git clone https://github.com/sayan9168/Bangla-Personal-AI-Agent.git
cd Bangla-Personal-AI-Agent
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # then edit .env
python main.py
```

In `.env` you need one LLM key (`GROQ_API_KEY` or `OPENAI_API_KEY`), or `LLM_PROVIDER=ollama`.
Then open <http://localhost:8000>. The password is `DASHBOARD_PASSWORD`, or the one printed in the log.

### Telegram

1. Create a bot with [@BotFather](https://t.me/BotFather) and put the token in `TELEGRAM_BOT_TOKEN`.
2. Restart, send `/id` to your bot, and put the answer in `ALLOWED_USERS` and `ADMIN_USERS`.
   While `ALLOWED_USERS` is empty, anyone who finds the bot can use your LLM key.

The bot answers in private chats only.

### WhatsApp

```bash
cd bridge/whatsapp && npm ci && cd ../..
```

Set `WHATSAPP_ENABLED=true`, restart, and scan the QR code on the dashboard's *Channels* page
(WhatsApp → Linked devices). Then write in your own **Message yourself** chat.

Your contacts get no answer unless you add them: `ALLOWED_USERS=tg:123456,wa:919812345678`.
Groups are ignored, and so are messages that arrive while the agent is off.

> Baileys is not an official WhatsApp API. WhatsApp can restrict accounts that use it; a second number is safer.

### Docker

```bash
cp .env.example .env    # then edit .env
docker compose up -d --build
# with WhatsApp (also set WHATSAPP_ENABLED=true and BRIDGE_SECRET):
docker compose --profile whatsapp up -d --build
```

For Ollama on the same machine use `OLLAMA_BASE_URL=http://host.docker.internal:11434`.
For a server without Docker see [`deploy/bangla-agent.service`](deploy/bangla-agent.service).

---

## Commands

They work on Telegram, WhatsApp and the dashboard.

| Command | |
|---|---|
| `/help` | All commands |
| `/new`, `/sessions`, `/switch 3`, `/clear` | Conversations |
| `/remember <text>`, `/memory`, `/forget 5`, `/forget all` | Saved facts |
| `/reminders`, `/cancel 2`, `/calendar` | Reminders, tasks, events |
| `/snooze 10` | Last reminder again in 10 minutes |
| `/briefing 08:00 Kolkata`, `/briefing now`, `/briefing off` | Daily briefing |
| `/weather Kolkata` | Weather |
| `/todo milk, eggs`, `/done 4` | To-do list |
| `/spent 120 food lunch`, `/expenses 2026-12` | Expenses |
| `/link`, `/unlink` | Share one memory between your apps |
| `/lang bn`, `en`, `banglish`, `auto` | Answer language |
| `/tz Asia/Dhaka` | Timezone |
| `/id` | Your id, for `ALLOWED_USERS` |

---

## Configuration

Every setting is explained in [`.env.example`](.env.example). Worth knowing:

- **Models**: leave `MODEL_NAME` empty for a current default. `llama-3.3-70b-versatile` no longer works on
  Groq's free and developer plans, and `gpt-4o-mini` ends on 14 January 2027. On OpenAI choose a model that supports tools in
  Chat Completions.
- **Voice and photos** need a Groq or OpenAI key (photos also work with a local Ollama vision model). The files are
  sent to that provider. If Bangla voice messages come out as Hindi, set your language with `/lang bn`.
- **Limits**: Groq's documented base limits are low (8,000 tokens a minute and 100 requests a day per model). Set
  `FALLBACK_PROVIDER` so that the agent goes on with another model.
- **Linking**: the account that enters the code moves its data to the account that made it. `/unlink` separates the
  app again, but the data stays with the main account.
- **Weather** comes from [Open-Meteo](https://open-meteo.com/), free for non-commercial use.
- **Memory search**: without an embedding provider the agent matches spelling, not meaning.
  For real semantic search use `EMBEDDING_PROVIDER=openai`, or `ollama` after `ollama pull bge-m3`.
- **Email and shell** are for admins only: `ADMIN_USERS`, the dashboard, and the linked WhatsApp owner.
  Email is read-only. The shell is off by default and runs only allowlisted programs inside the user's workspace.
- **Dashboard**: anyone with the password can read all users' chats. Do not expose port 8000 without HTTPS.

All data is in `data/` (`agent.db`, files, WhatsApp login). Back up that folder and keep it private.
Old `data/memory_<id>.json` files are imported when that user writes again.

---

## Development

```bash
pip install -r requirements-dev.txt && pytest
cd bridge/whatsapp && npm ci && npm test
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## For Other AIs / Contributors

Read **`docs/AI_CONTINUATION.md`** first.  
It contains the current state, the rules for extending it, and ideas for next tasks.

---

## License

MIT
