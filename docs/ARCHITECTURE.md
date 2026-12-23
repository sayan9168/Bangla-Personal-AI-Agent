# Architecture

`main.py` runs everything in one asyncio process; the WhatsApp bridge is a Node child process
(or a separate container).

```
Telegram ── channels/telegram_bot.py ──────────────┐
WhatsApp ── bridge/whatsapp ── web/app.py ─────────┤
            (Node, Baileys)    channels/whatsapp_bot│
Dashboard ─ web/static ─────── web/app.py ─────────┤
                                                   ▼
                      agent/gateway.py   access, rate limit, commands, per-user order
                             │                     ▲
                             ▼                     │ send()
                       agent/core.py       agent/scheduler.py ── due jobs
                    ┌────────┼──────────┐
                    ▼        ▼          ▼
              memory.py   llm.py     tools.py
           vector_store   OpenAI     planner (jobs, calendar)
             embeddings   Groq       workspace (files, shell)
                          Ollama     web_search, email_reader
                    └────────┬──────────┘
                             ▼
                      agent/db.py → data/agent.db (SQLite)
```

## Rules the code relies on

- **User ids carry the channel**: `tg:123`, `wa:9198…`, `web:admin`. The prefix picks the sender for proactive messages.
- **Channels only move text.** They call `Gateway.handle()` and send back what it returns; `None` means stay silent.
- **Agent code is synchronous** and runs in threads. A per-user lock keeps one user's messages in order.
- **All times are stored as UTC epoch seconds**; cron runs in the user's timezone.
- **Jobs are closed only after delivery.** Failures retry with backoff (6 attempts). A task's finished text is kept
  for the retry, so the model is not run again. Runs missed while the agent was off are sent once.
- **Old messages are summarized after the reply**, then archived in the vector store. If the summary fails nothing is lost.
- **Changing the embedding model is safe**: a user's memories are re-embedded at their next search.

## Accounts and media

- **An address is not a user.** `users.touch()` maps the address a message came from to its user id. After `/link`
  several addresses share one user id. Access is checked per address, so removing one from `ALLOWED_USERS` works.
- **Proactive messages** go to the address used last; the others are tried when that one fails, the dashboard last.
- **Attachments become text** in `agent/media.py` before the model sees them (transcript, description, document text).
  Channels pass a `load()` function, so nothing is downloaded for people without access.
- **The daily briefing** uses no model.

## Security model

- Tool access is checked in `run_tool`, not only hidden from the model.
- Email and web results are marked as untrusted. Scheduled tasks run without the shell and without tools that create jobs or delete data.
- Web pages: only public addresses, checked again at every redirect, and connected by the checked IP. The model may open only
  links that appeared in user messages or in earlier results, so it cannot smuggle data out in a made-up link.
- Request bodies are limited before the login is checked.
- `/link` codes work once, for ten minutes, and ask for confirmation, because entering a stranger's code gives them your data.
- Files: every path is resolved and must stay in `data/workspace/<user>`.
- Shell: no shell interpreter, program allowlist, no outside paths, no inherited environment, timeout.
- WhatsApp: strangers get no reply. The number that linked the device is the owner (admin).
- Dashboard: one password, bearer tokens in memory (a restart logs out), login rate limit, CSP.
