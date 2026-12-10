"""Check Person 4 storage against the team message router."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from server.core import router
from server.core.connection_manager import ConnectionManager, Session
from server.db import database


class RecordedSession(Session):
    def __init__(self, username):
        super().__init__(username, "ws")
        self.messages = []

    async def send(self, envelope):
        if envelope["type"] == "chat":
            self.messages.append(envelope["id"])


class Person4IntegrationTest(unittest.IsolatedAsyncioTestCase):
    async def test_group_replay_and_account_history(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(database, "DB_PATH", Path(folder) / "test.sqlite3"),
            patch.object(router, "db", database),
            patch.object(router, "manager", ConnectionManager()),
        ):
            database.init_db()
            for username in ("alice", "bob", "carol", "dave"):
                self.assertTrue(database.create_user(username, "test-password"))

            alice = RecordedSession("alice")
            bob = RecordedSession("bob")
            carol = RecordedSession("carol")
            await router.on_connect(alice)
            await router.on_connect(bob)

            group_id = database.create_group("Study group", ["bob", "carol"], "alice")
            self.assertEqual(
                database.get_user_groups("carol"),
                [{"id": group_id, "name": "Study group", "members": ["alice", "bob", "carol"]}],
            )
            group_message = {
                "type": "chat", "id": "group-message", "to": group_id,
                "chat_type": "group", "body": "Meeting today?",
            }
            await router.handle_incoming(alice, group_message)
            await router.handle_incoming(alice, group_message)
            await router.handle_incoming(alice, {
                "type": "chat", "id": "direct-message", "to": "bob",
                "chat_type": "direct", "body": "See you there.",
            })
            self.assertEqual(bob.messages, ["group-message", "direct-message"])

            await router.on_connect(carol)
            self.assertEqual(carol.messages, ["group-message"])
            await router.handle_incoming(carol, {"type": "ack", "id": "group-message"})
            await router.on_disconnect(carol)
            reconnect = RecordedSession("carol")
            await router.on_connect(reconnect)
            self.assertEqual(reconnect.messages, [])

            first_token = database.create_token("bob")
            self.assertTrue(database.verify_user("bob", "test-password"))
            second_token = database.create_token("bob")
            self.assertNotEqual(first_token, second_token)
            database.init_db()
            for token in (first_token, second_token):
                history = database.get_history(database.user_from_token(token))
                self.assertCountEqual(
                    [(entry["id"], entry["chat_type"]) for entry in history],
                    [("group-message", "group"), ("direct-message", "direct")],
                )
            self.assertEqual(database.get_history("dave"), [])
