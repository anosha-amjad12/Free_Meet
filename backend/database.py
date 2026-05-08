import os
import logging
from datetime import datetime
from typing import Optional
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


class Database:
    def __init__(self):
        mongo_uri = os.getenv("MONGODB_URI", "")
        db_name = os.getenv("MONGODB_DB", "freemeet")

        if mongo_uri:
            self.client = AsyncIOMotorClient(mongo_uri)
            self.db = self.client[db_name]
            self.meetings = self.db["meetings"]
            self.subscriptions = self.db["subscriptions"]
            logger.info(f"Connected to MongoDB database: {db_name}")
        else:
            logger.warning("MONGODB_URI not set — database operations will be no-ops")
            self.client = None
            self.db = None
            self.meetings = None
            self.subscriptions = None

    async def create_indexes(self):
        """Create indexes for efficient queries. Call once on startup."""
        if self.db is None:
            return
        await self.meetings.create_index("user_id")
        await self.meetings.create_index([("user_id", 1), ("created_at", -1)])
        await self.meetings.create_index(
            [("segments.text", "text")],
            default_language="english",
        )
        await self.subscriptions.create_index("user_id", unique=True)
        logger.info("MongoDB indexes created")

    async def save_meeting(
        self,
        meeting_id: str,
        user_id: str,
        duration: int,
        speaker_count: int,
        languages: list[str],
        segments: list[dict],
    ):
        if self.meetings is None:
            return
        doc = {
            "_id": meeting_id,
            "user_id": user_id,
            "duration": duration,
            "speaker_count": speaker_count,
            "languages": languages,
            "created_at": datetime.utcnow(),
            "segments": [
                {
                    "speaker": seg["speaker"],
                    "text": seg["text"],
                    "language": seg["language"],
                    "timestamp": seg["timestamp"],
                }
                for seg in segments
            ],
        }
        await self.meetings.replace_one(
            {"_id": meeting_id}, doc, upsert=True
        )

    async def get_user_meetings(self, user_id: str) -> list[dict]:
        if self.meetings is None:
            return []
        cursor = self.meetings.find(
            {"user_id": user_id},
            {"segments": 0},  # exclude segments for list view
        ).sort("created_at", -1)
        meetings = []
        async for doc in cursor:
            doc["id"] = doc.pop("_id")
            meetings.append(doc)
        return meetings

    async def get_meeting(self, meeting_id: str, user_id: str) -> Optional[dict]:
        if self.meetings is None:
            return None
        doc = await self.meetings.find_one(
            {"_id": meeting_id, "user_id": user_id},
            {"segments": 0},
        )
        if doc:
            doc["id"] = doc.pop("_id")
        return doc

    async def get_transcript(self, meeting_id: str, user_id: str) -> Optional[list[dict]]:
        if self.meetings is None:
            return None
        doc = await self.meetings.find_one(
            {"_id": meeting_id, "user_id": user_id},
            {"segments": 1},
        )
        if not doc:
            return None
        return doc.get("segments", [])

    async def search_transcripts(self, user_id: str, query: str) -> list[dict]:
        if self.meetings is None:
            return []
        cursor = self.meetings.find(
            {
                "user_id": user_id,
                "$text": {"$search": query},
            },
            {
                "score": {"$meta": "textScore"},
                "segments": 0,
            },
        ).sort([("score", {"$meta": "textScore"})]).limit(50)

        results = []
        async for doc in cursor:
            doc["id"] = doc.pop("_id")
            doc.pop("score", None)
            results.append(doc)
        return results

    async def get_subscription(self, user_id: str) -> Optional[dict]:
        if self.subscriptions is None:
            return None
        doc = await self.subscriptions.find_one({"user_id": user_id})
        if doc:
            doc.pop("_id", None)
        return doc

    async def update_subscription(self, user_id: str, tier: str):
        if self.subscriptions is None:
            return
        await self.subscriptions.update_one(
            {"user_id": user_id},
            {
                "$set": {"tier": tier, "updated_at": datetime.utcnow()},
                "$setOnInsert": {"user_id": user_id, "created_at": datetime.utcnow()},
            },
            upsert=True,
        )
