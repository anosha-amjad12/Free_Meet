import os
import logging
from database import Database

logger = logging.getLogger(__name__)

MAX_FREE_SPEAKERS = int(os.getenv("MAX_FREE_SPEAKERS", "5"))


class SubscriptionManager:
    def __init__(self, db: Database):
        self.db = db

    async def get_subscription(self, user_id: str) -> dict:
        sub = await self.db.get_subscription(user_id)
        if sub and sub.get("tier") == "paid":
            return {
                "tier": "paid",
                "max_speakers": 99,
                "price": 20,
            }
        return {
            "tier": "free",
            "max_speakers": MAX_FREE_SPEAKERS,
            "price": 0,
        }

    async def is_paid(self, user_id: str) -> bool:
        sub = await self.get_subscription(user_id)
        return sub["tier"] == "paid"

    async def check_speaker_limit(self, user_id: str, current_speakers: int) -> dict:
        sub = await self.get_subscription(user_id)
        allowed = current_speakers <= sub["max_speakers"]
        return {
            "allowed": allowed,
            "current": current_speakers,
            "max": sub["max_speakers"],
            "tier": sub["tier"],
            "upgrade_needed": not allowed,
        }
