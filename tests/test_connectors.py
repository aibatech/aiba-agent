from __future__ import annotations

import hashlib
import hmac
import json
import unittest

from connectors import TelegramConnector, WhatsAppConnector


class _Crashes:
    def capture(self, exc, context):
        return "crash-test"


class _Agent:
    def __init__(self):
        self.prompts = []
        self.crashes = _Crashes()
        self.personal = _Personal()

    def handle(self, prompt, **kwargs):
        self.prompts.append(prompt)
        return "answer: " + prompt

    def start_conversation(self, user_id):
        return f"Hey, I'm AIBA. What should I call you? (starting {user_id})"


class _Personal:
    """Minimal double standing in for personality.PersonalExperience in tests."""
    def intercept(self, user_id, text):
        return None


class TelegramTests(unittest.TestCase):
    def test_only_private_allowlisted_owner_can_run_agent(self):
        calls = []
        transport = lambda method, data=None: calls.append((method, data)) or {"ok": True, "result": []}
        agent = _Agent(); connector = TelegramConnector(agent, "token", {42}, transport)
        denied = {"message": {"from": {"id": 7}, "chat": {"id": 7, "type": "private"}, "text": "secret"}}
        allowed = {"message": {"from": {"id": 42}, "chat": {"id": 42, "type": "private"}, "text": "hello"}}
        self.assertFalse(connector.handle_update(denied));self.assertTrue(connector.handle_update(allowed))
        self.assertEqual(agent.prompts, ["hello"]);self.assertEqual(calls[-1][0], "sendMessage")

    def test_owner_allowlist_is_required(self):
        with self.assertRaises(ValueError):TelegramConnector(_Agent(), "token", set(), lambda *_: {})

    def test_start_begins_personal_onboarding(self):
        calls = []
        transport = lambda method, data=None: calls.append((method, data)) or {"ok": True, "result": []}
        agent = _Agent();connector = TelegramConnector(agent, "token", {42}, transport)
        update = {"message": {"from": {"id": 42}, "chat": {"id": 42, "type": "private"}, "text": "/start"}}
        self.assertTrue(connector.handle_update(update))
        self.assertIn("What should I call you", calls[-1][1]["text"])


class WhatsAppTests(unittest.TestCase):
    def test_signed_delivery_status_binds_record_recipient_and_phone_without_resend(self):
        import tempfile
        from pathlib import Path
        from agent.tasks import TaskStore
        with tempfile.TemporaryDirectory() as tmp:
            connector=self.connector();connector.agent.tasks=TaskStore(Path(tmp)/'tasks.db');posts=[]
            connector.transport=lambda payload:posts.append(payload) or {'messages':[{'id':'wamid.exact'}]}
            result=connector.send('15551234567','hello',operation_id='message-1')[0]
            self.assertEqual(result.outcome,'reported_success')
            task=result.output['task_id']
            payload={'entry':[{'changes':[{'value':{'metadata':{'phone_number_id':'wrong'},'statuses':[{'id':'wamid.exact','recipient_id':'15551234567','status':'delivered'}]}}]}]}
            connector.observe_statuses(payload)
            self.assertEqual(connector.agent.tasks.actions(task)[0]['outcome'],'reported_success')
            value=payload['entry'][0]['changes'][0]['value'];value['metadata']['phone_number_id']='phone-id'
            body=json.dumps(payload).encode()
            self.assertFalse(connector.valid_signature(body,'sha256=forged'))
            signature='sha256='+hmac.new(b'secret',body,hashlib.sha256).hexdigest()
            if connector.valid_signature(body,signature):connector.observe_statuses(json.loads(body))
            self.assertEqual(TaskStore(connector.agent.tasks.path).actions(task)[0]['outcome'],'verified_success')
            value['statuses'][0]['status']='failed';connector.observe_statuses(payload)
            self.assertEqual(connector.agent.tasks.actions(task)[0]['outcome'],'verified_success')
            self.assertTrue(connector.send('15551234567','hello',operation_id='message-1')[0].verified)
            self.assertEqual(len(posts),1)

    def connector(self, calls=None):
        calls = calls if calls is not None else []
        return WhatsAppConnector(_Agent(), "access", "phone-id", "verify", "secret", {"15551234567"}, lambda payload: calls.append(payload) or {})

    def test_webhook_verification_and_signature(self):
        connector = self.connector();body = b'{"object":"whatsapp_business_account"}'
        signature = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
        self.assertEqual(connector.verify_webhook("subscribe", "verify", "123"), "123")
        self.assertIsNone(connector.verify_webhook("subscribe", "wrong", "123"))
        self.assertTrue(connector.valid_signature(body, signature));self.assertFalse(connector.valid_signature(body, "sha256=bad"))

    def test_allowlist_text_filter_and_duplicate_protection(self):
        connector = self.connector()
        def payload(sender, message_id, body="hello"):
            return {"entry": [{"changes": [{"value": {"messages": [{"from": sender, "id": message_id, "type": "text", "text": {"body": body}}]}}]}]}
        self.assertEqual(connector.extract_messages(payload("15550000000", "a")), [])
        self.assertEqual(connector.extract_messages(payload("15551234567", "b")), [("15551234567", "hello", "b")])
        self.assertEqual(connector.extract_messages(payload("15551234567", "b")), [])

    def test_processing_replies_through_cloud_api(self):
        calls=[];connector=self.connector(calls);connector.process("15551234567", "hello")
        self.assertEqual(calls[0]["to"], "15551234567");self.assertEqual(calls[0]["text"]["body"], "answer: hello")


if __name__ == "__main__":unittest.main()
