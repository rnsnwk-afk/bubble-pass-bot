from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: str
    admin_ids: frozenset[int]          # bot owners: see every group and get sale alerts
    brand: str
    support_username: str | None
    platega_merchant_id: str | None = None
    platega_secret: str | None = None
    platega_base: str = "https://api.payplatform.cc"
    cryptobot_token: str | None = None
    cryptobot_testnet: bool = False
    demo_payments: bool = False
    order_ttl_min: int = 30
    max_plans: int = 6
    kicks_per_tick: int = 20


def load_config() -> Config:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN не задан (см. .env.example)")
    return Config(
        bot_token=token,
        db_path=os.getenv("DB_PATH", "pass.db"),
        admin_ids=frozenset(int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x),
        brand=os.getenv("BRAND", "Bubble Pass"),
        support_username=(os.getenv("SUPPORT_USERNAME") or "").lstrip("@") or None,
        platega_merchant_id=os.getenv("PLATEGA_MERCHANT_ID") or None,
        platega_secret=os.getenv("PLATEGA_SECRET") or None,
        platega_base=os.getenv("PLATEGA_BASE", "https://api.payplatform.cc").rstrip("/"),
        cryptobot_token=os.getenv("CRYPTOBOT_TOKEN") or None,
        cryptobot_testnet=os.getenv("CRYPTOBOT_TESTNET", "0") == "1",
        demo_payments=os.getenv("DEMO_PAYMENTS", "0") == "1",
        order_ttl_min=int(os.getenv("ORDER_TTL_MIN", "30")),
    )
