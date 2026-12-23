# AI Continuation Guide

This document is written so **any AI coding agent** can continue this project without guessing.
Read `ARCHITECTURE.md` next.

## Current status

The original roadmap is implemented: WhatsApp bridge, vector memory and summaries, file / shell / calendar /
email / search tools, reminders and scheduled tasks, multi-user and multi-session support, dashboard, Docker, systemd.

Tests use fakes for the LLM, IMAP and web search, so they need no keys or network.

## How to extend safely

- **New tool**: add a function with `@tool(...)` in `agent/tools.py`; put larger logic in its own module.
  Raise `ValueError` for mistakes the model can fix. Use `available=` for anything privileged, destructive
  or unsafe to run unattended.
- **New command**: add it to `COMMANDS` in `agent/commands.py`. Every channel gets it.
- **New channel**: call `gateway.handle("xx:<id>", text)` and `gateway.register_sender("xx", send)`.
  Decide its default in `users.is_allowed`.
- **New setting**: add it to `config.py` and `.env.example`.
- **Database change**: `SCHEMA` in `agent/db.py` only creates missing tables. Changing an existing table needs a migration.
- Never hardcode API keys. Mark text from outside as untrusted.
- Keep Baileys at 7.2.2 or later: older versions have security advisories.

## Ideas for next

1. Voice messages (speech to text) on Telegram and WhatsApp
2. OpenAI Responses API, for models whose tools do not work in Chat Completions
3. Linking one person's Telegram and WhatsApp ids to the same memory
4. Images and documents as input
5. Google Calendar sync

## Author notes

Repo owner: sayan9168  
Project goal: OpenClaw-style personal agent optimized for Bangla + South Asia users.
