-- Seed data for testing

INSERT INTO subscriptions (user_id, tier) VALUES
    ('test_user_1', 'free'),
    ('test_user_2', 'paid')
ON CONFLICT (user_id) DO NOTHING;

INSERT INTO meetings (id, user_id, duration, speaker_count, languages) VALUES
    ('meet_test_001', 'test_user_1', 1800, 3, ARRAY['en', 'hi']),
    ('meet_test_002', 'test_user_1', 3600, 5, ARRAY['en', 'fr', 'pt']),
    ('meet_test_003', 'test_user_2', 2400, 4, ARRAY['en', 'ur', 'hi'])
ON CONFLICT (id) DO NOTHING;

INSERT INTO transcript_segments (meeting_id, speaker, text, language, timestamp) VALUES
    ('meet_test_001', '1', 'Welcome everyone to the standup meeting.', 'en', 0),
    ('meet_test_001', '2', 'Good morning! I finished the API changes yesterday.', 'en', 5),
    ('meet_test_001', '3', 'मैंने भी फ्रंटएंड का काम पूरा कर लिया है।', 'hi', 12),
    ('meet_test_001', '1', 'Great progress. Let us discuss the blockers.', 'en', 18),
    ('meet_test_001', '2', 'The database migration is taking longer than expected.', 'en', 25),
    ('meet_test_001', '3', 'मुझे लगता है हमें और टेस्ट लिखने चाहिए।', 'hi', 32),

    ('meet_test_002', '1', 'Bonjour tout le monde, commençons la réunion.', 'fr', 0),
    ('meet_test_002', '2', 'Hello, I have updates on the deployment pipeline.', 'en', 8),
    ('meet_test_002', '3', 'Eu terminei a integração com o novo serviço.', 'pt', 15),
    ('meet_test_002', '4', 'We need to address the performance issues first.', 'en', 22),
    ('meet_test_002', '5', 'Je suis d''accord, la performance est prioritaire.', 'fr', 30),

    ('meet_test_003', '1', 'آج ہم پروجیکٹ کی پیش رفت پر بات کریں گے۔', 'ur', 0),
    ('meet_test_003', '2', 'I have completed the backend refactoring.', 'en', 7),
    ('meet_test_003', '3', 'हमें सिक्योरिटी ऑडिट भी करनी चाहिए।', 'hi', 14),
    ('meet_test_003', '4', 'The security audit report is ready for review.', 'en', 21);
