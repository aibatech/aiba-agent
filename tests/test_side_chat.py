"""Unit tests for side_chat.py."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from side_chat import (
    REDACTED,
    SideChatError,
    SideChatManager,
    SideChatStore,
    parse_side_command,
    redact_secrets,
)


class TestSideChat(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "side_chat.sqlite"
        self.store = SideChatStore(self.db_path)
        sample_url = "https://" + "alice:hunter2" + "@example.com/api"
        self.parent_history = [
            {
                "role": "user",
                "content": f"Set API_KEY=supersecretvalue123 and check {sample_url}",
            },
            {
                "role": "assistant",
                "content": "Using Bearer abcDEF123456.token and sk-1234567890abcdefghijklmnop",
            },
        ]
        self.loader_calls = 0

        def loader(parent_id: str):
            self.loader_calls += 1
            self.assertEqual(parent_id, "conv-main-1")
            return self.parent_history

        self.manager = SideChatManager(loader, store=self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parse_side_command(self) -> None:
        self.assertEqual(parse_side_command("/btw quick check?"), ("/btw", "quick check?"))
        self.assertEqual(parse_side_command("/SIDE explain this"), ("/side", "explain this"))
        self.assertEqual(parse_side_command("/btw"), ("/btw", ""))
        self.assertIsNone(parse_side_command("/help me"))
        self.assertIsNone(parse_side_command("normal message"))

    def test_unsent_side_chat_allocates_zero_clone_and_zero_sqlite_rows(self) -> None:
        thread = self.manager.open("conv-main-1", command="/btw")
        self.assertFalse(thread.is_materialized)
        self.assertFalse(thread.persisted)
        self.assertEqual(thread.snapshot, ())
        self.assertEqual(thread.messages, ())
        self.assertEqual(self.loader_calls, 0)
        self.assertFalse(self.db_path.exists())
        self.assertEqual(self.store.count_threads(), 0)
        self.assertEqual(self.store.count_messages(), 0)

        # Discarding an unsent draft leaves zero disk artifacts
        self.assertTrue(self.manager.discard(thread.side_id))
        self.assertFalse(self.db_path.exists())
        self.assertEqual(self.loader_calls, 0)

    def test_first_send_clones_once_redacts_secrets_and_does_not_mutate_parent(self) -> None:
        original_snapshot = [dict(m) for m in self.parent_history]
        thread = self.manager.open("conv-main-1", command="/side")

        thread.send_user("Quick side question with ghp_1234567890abcdefghijklmnop")
        self.assertTrue(thread.is_materialized)
        self.assertTrue(thread.persisted)
        self.assertEqual(self.loader_calls, 1)
        self.assertEqual(self.store.count_threads(), 1)
        self.assertEqual(self.store.count_messages(thread.side_id), 1)

        # Second send reuses existing snapshot without re-calling loader
        thread.send("assistant", "Side answer")
        self.assertEqual(self.loader_calls, 1)
        self.assertEqual(len(thread.messages), 2)
        self.assertEqual(self.store.count_messages(thread.side_id), 2)

        # Parent history is completely unmutated
        self.assertEqual(self.parent_history, original_snapshot)

        # Cloned snapshot is secret-redacted and immutable
        joined_snapshot = " ".join(m["content"] for m in thread.snapshot)
        self.assertNotIn("supersecretvalue123", joined_snapshot)
        self.assertNotIn("hunter2", joined_snapshot)
        self.assertNotIn("abcDEF123456.token", joined_snapshot)
        self.assertNotIn("sk-1234567890abcdefghijklmnop", joined_snapshot)
        self.assertIn(REDACTED, joined_snapshot)

        with self.assertRaises(TypeError):
            thread.snapshot[0]["content"] = "mutated"  # type: ignore[index]

        # Persisted SQLite snapshot is also redacted
        persisted_snapshot = self.store.get_snapshot(thread.side_id)
        assert persisted_snapshot is not None
        persisted_text = " ".join(m["content"] for m in persisted_snapshot)
        self.assertNotIn("supersecretvalue123", persisted_text)
        self.assertNotIn("sk-1234567890abcdefghijklmnop", persisted_text)

        # Closing with purge=True deletes ephemeral thread rows
        thread.close(purge=True)
        self.assertEqual(self.store.count_threads(), 0)
        self.assertEqual(self.store.count_messages(), 0)
        with self.assertRaises(SideChatError):
            thread.send_user("after close")

    def test_rejects_invalid_command_or_parent_id(self) -> None:
        with self.assertRaises(SideChatError):
            self.manager.open("", command="/btw")
        with self.assertRaises(SideChatError):
            self.manager.open("conv-main-1", command="/other")

    def test_redact_secrets_patterns(self) -> None:
        sample = (
            "token=my_secret_token_value\n"
            "-----BEGIN RSA PRIVATE KEY-----\nMIIE...\n-----END RSA PRIVATE KEY-----\n"
            "key=AIzaSyDummyKeyValue1234567890"
        )
        cleaned = redact_secrets(sample)
        self.assertNotIn("my_secret_token_value", cleaned)
        self.assertNotIn("MIIE...", cleaned)
        self.assertNotIn("AIzaSyDummyKeyValue1234567890", cleaned)
        self.assertIn(REDACTED, cleaned)


if __name__ == "__main__":
    unittest.main()
