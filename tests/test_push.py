import base64
import unittest
from unittest.mock import patch
from backend.push import enabled, endpoint_allowed, valid_key


class PushValidationTests(unittest.TestCase):
    def test_endpoint_allowlist(self):
        for url in ("https://fcm.googleapis.com/fcm/send/example",
                    "https://updates.push.services.mozilla.com/wpush/v2/example",
                    "https://web.push.apple.com/example"):
            self.assertTrue(endpoint_allowed(url), url)
        for url in ("http://fcm.googleapis.com/example", "https://127.0.0.1/example",
                    "https://fcm.googleapis.com.evil.test/example",
                    "https://fcm.googleapis.com@evil.test/example",
                    "https://fcm.googleapis.com:443/example",
                    "https://evil.test/example", "https://web.push.apple.com/example#fragment"):
            self.assertFalse(endpoint_allowed(url), url)

    def test_key_validation(self):
        key = base64.urlsafe_b64encode(b"\x04" + bytes(64)).decode().rstrip("=")
        self.assertTrue(valid_key(key, 65))
        self.assertFalse(valid_key(key, 16))
        self.assertFalse(valid_key("!!!", 16))

    def test_disabled_by_default(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(enabled())


class PushFlowTests(unittest.TestCase):
    """Isolated PostgreSQL schema; no network calls to push providers."""

    def setUp(self):
        import os
        import secrets
        import psycopg
        from backend.manage import migrate

        schema = "test_push_" + secrets.token_hex(8)
        with psycopg.connect() as conn:
            conn.execute("CREATE SCHEMA " + schema)

        def cleanup():
            with psycopg.connect() as conn:
                conn.execute("DROP SCHEMA " + schema + " CASCADE")

        self.addCleanup(cleanup)
        env = patch.dict(os.environ, {
            "PGOPTIONS": "-c search_path=" + schema,
            "SISGECE_PUSH_ENABLED": "1",
            "SISGECE_VAPID_PUBLIC_KEY": "test-public",
            "SISGECE_VAPID_PRIVATE_KEY": "test-private",
            "SISGECE_VAPID_SUBJECT": "mailto:test@example.org",
            "NOTIFICATIONS_PROVIDER": "mock",
            "WHATSAPP_REAL_SEND_ENABLED": "0",
        })
        env.start()
        self.addCleanup(env.stop)
        migrate()

    @staticmethod
    def post(client, path, body):
        return client.post("/api/" + path, json=body, headers={"X-SISGECE": "1"})

    def test_consent_isolation_event_queue_and_revocation(self):
        import psycopg
        from psycopg.rows import dict_row
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from backend.app import app
        from backend.push_worker import process_one
        from werkzeug.security import generate_password_hash

        owner, other, staff = (app.test_client() for _ in range(3))
        self.assertFalse(owner.get("/api/push/inbox").json["active"])
        self.assertEqual(self.post(owner, "push/announcement", {"message": "Teste"}).status_code, 401)
        public = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            Encoding.X962, PublicFormat.UncompressedPoint)
        encode = lambda raw: base64.urlsafe_b64encode(raw).decode().rstrip("=")
        subscription = {"subscription": {
            "endpoint": "https://fcm.googleapis.com/fcm/send/test-push",
            "keys": {"p256dh": encode(public), "auth": encode(bytes(16))},
        }}
        self.assertEqual(self.post(owner, "push/subscribe", subscription).status_code, 200)
        self.assertEqual(self.post(other, "push/subscribe", subscription).status_code, 409)
        self.assertFalse(other.get("/api/push/inbox").json["active"])
        body = dict(tipo="Saída", origem="Aluno", aluno="Estudante fictício",
                    matricula="PUSH-TEST", responsavel="Fictício", telefone="85987654321",
                    data="2030-01-01", hora="12:00", justificativa="Teste")
        self.assertEqual(self.post(owner, "solicitar", body).status_code, 201)
        self.assertEqual(owner.get("/api/push/inbox").json["unread"], 1)
        self.assertEqual(other.get("/api/push/inbox").json["items"], [])

        with psycopg.connect() as conn:
            sid = conn.execute("SELECT id FROM solicitacoes").fetchone()[0]
            conn.execute("""INSERT INTO administradores(nome,usuario,senha_hash,perfil)
                VALUES ('Coordenação','push-test',%s,'coordenação')""",
                (generate_password_hash("senha-ficticia"),))
        self.assertEqual(self.post(staff, "login", {"usuario": "push-test", "senha": "senha-ficticia"}).status_code, 200)
        self.assertEqual(self.post(staff, "push/announcement", {"message": "Teste"}).status_code, 403)
        self.assertEqual(self.post(staff, f"pedidos/{sid}", {"acao": "aprovar"}).status_code, 200)
        inbox = owner.get("/api/push/inbox").json
        self.assertEqual(inbox["unread"], 2)
        self.assertNotIn("PUSH-TEST", str(inbox))
        self.assertNotIn("Estudante fictício", str(inbox))

        with patch("backend.push_worker.deliver", return_value=201) as send:
            with psycopg.connect(row_factory=dict_row) as conn:
                self.assertTrue(process_one(conn))
                self.assertEqual(conn.execute("SELECT count(*) AS n FROM push_avisos WHERE estado='sent'").fetchone()["n"], 1)
            send.assert_called_once()
        self.assertEqual(self.post(other, "push/read", {}).status_code, 200)
        self.assertEqual(owner.get("/api/push/inbox").json["unread"], 2)
        self.assertEqual(self.post(owner, "push/read", {}).status_code, 200)
        self.assertEqual(owner.get("/api/push/inbox").json["unread"], 0)
        self.assertEqual(self.post(owner, "push/unsubscribe", {}).status_code, 200)
        self.assertFalse(owner.get("/api/push/inbox").json["active"])
        with psycopg.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM push_avisos").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM solicitacoes").fetchone()[0], 1)
