#!/usr/bin/env python3
"""Seed MongoDB with test data for FreeMeet Transcriber."""

import asyncio
from datetime import datetime, timedelta
from motor.motor_asyncio import AsyncIOMotorClient

MONGO_URI = "mongodb://localhost:27017"
DB_NAME = "freemeet"


async def seed():
    client = AsyncIOMotorClient(MONGO_URI)
    db = client[DB_NAME]

    # Subscriptions
    await db.subscriptions.delete_many({})
    await db.subscriptions.insert_many([
        {"user_id": "test_user_1", "tier": "free", "created_at": datetime.utcnow()},
        {"user_id": "test_user_2", "tier": "paid", "created_at": datetime.utcnow()},
    ])
    print("Seeded subscriptions")

    # Meetings with embedded segments
    await db.meetings.delete_many({})
    await db.meetings.insert_many([
        {
            "_id": "meet_test_001",
            "user_id": "test_user_1",
            "duration": 1800,
            "speaker_count": 3,
            "languages": ["en", "hi"],
            "created_at": datetime.utcnow() - timedelta(days=2),
            "segments": [
                {"speaker": "1", "text": "Welcome everyone to the standup meeting.", "language": "en", "timestamp": 0},
                {"speaker": "2", "text": "Good morning! I finished the API changes yesterday.", "language": "en", "timestamp": 5},
                {"speaker": "3", "text": "मैंने भी फ्रंटएंड का काम पूरा कर लिया है।", "language": "hi", "timestamp": 12},
                {"speaker": "1", "text": "Great progress. Let us discuss the blockers.", "language": "en", "timestamp": 18},
                {"speaker": "2", "text": "The database migration is taking longer than expected.", "language": "en", "timestamp": 25},
                {"speaker": "3", "text": "मुझे लगता है हमें और टेस्ट लिखने चाहिए।", "language": "hi", "timestamp": 32},
            ],
        },
        {
            "_id": "meet_test_002",
            "user_id": "test_user_1",
            "duration": 3600,
            "speaker_count": 5,
            "languages": ["en", "fr", "pt"],
            "created_at": datetime.utcnow() - timedelta(days=1),
            "segments": [
                {"speaker": "1", "text": "Bonjour tout le monde, commençons la réunion.", "language": "fr", "timestamp": 0},
                {"speaker": "2", "text": "Hello, I have updates on the deployment pipeline.", "language": "en", "timestamp": 8},
                {"speaker": "3", "text": "Eu terminei a integração com o novo serviço.", "language": "pt", "timestamp": 15},
                {"speaker": "4", "text": "We need to address the performance issues first.", "language": "en", "timestamp": 22},
                {"speaker": "5", "text": "Je suis d'accord, la performance est prioritaire.", "language": "fr", "timestamp": 30},
            ],
        },
        {
            "_id": "meet_test_003",
            "user_id": "test_user_2",
            "duration": 2400,
            "speaker_count": 4,
            "languages": ["en", "ur", "hi"],
            "created_at": datetime.utcnow(),
            "segments": [
                {"speaker": "1", "text": "آج ہم پروجیکٹ کی پیش رفت پر بات کریں گے۔", "language": "ur", "timestamp": 0},
                {"speaker": "2", "text": "I have completed the backend refactoring.", "language": "en", "timestamp": 7},
                {"speaker": "3", "text": "हमें सिक्योरिटी ऑडिट भी करनी चाहिए।", "language": "hi", "timestamp": 14},
                {"speaker": "4", "text": "The security audit report is ready for review.", "language": "en", "timestamp": 21},
            ],
        },
    ])
    print("Seeded meetings with transcripts")

    # Create indexes
    await db.meetings.create_index("user_id")
    await db.meetings.create_index([("user_id", 1), ("created_at", -1)])
    await db.meetings.create_index([("segments.text", "text")])
    await db.subscriptions.create_index("user_id", unique=True)
    print("Created indexes")

    client.close()
    print("\nDone! Test data seeded successfully.")


if __name__ == "__main__":
    asyncio.run(seed())
