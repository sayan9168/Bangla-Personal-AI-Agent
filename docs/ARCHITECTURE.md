# Architecture

```
User (Telegram / WhatsApp)
        │
        ▼
   Channel Layer
   (telegram_bot.py / whatsapp_bot.py)
        │
        ▼
     Agent.core
        │
   ┌────┴────┐
   │         │
 Memory    LLM + Tools
```

- Channels only handle transport
- Agent owns conversation logic
- Tools are registered centrally
- Memory is per-user and persistent on disk
