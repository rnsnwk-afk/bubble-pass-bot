#!/usr/bin/env bash
# No Mini App here, so no tunnel: the bot just polls Telegram.
cd "$(dirname "$0")"
exec python3 -m bot.main
