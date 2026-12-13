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

    def test_staff_only_routing_and_revocation(self):
        import psycopg
        from psycopg.rows import dict_row
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from backend.app import app, ROLES
        from backend.push_worker import process_one
        from werkzeug.security import generate_password_hash

        public = app.test_client()
        clients = {role: app.test_client() for role in ROLES}
        with psycopg.connect() as conn:
            for i, role in enumerate(ROLES):
                conn.execute("""INSERT INTO administradores(nome,usuario,senha_hash,perfil)
                    VALUES (%s,%s,%s,%s)""", (role, f"push-{i}", generate_password_hash("senha-ficticia"), role))
        for i, role in enumerate(ROLES):
            self.assertEqual(self.post(clients[role], "login", {
                "usuario": f"push-{i}", "senha": "senha-ficticia"}).status_code, 200)
        for path in ("push/inbox", "push/config"):
            self.assertEqual(public.get("/api/" + path).status_code, 401)
        for path in ("subscribe", "unsubscribe", "read", "test", "announcement"):
            self.assertEqual(self.post(public, "push/" + path, {}).status_code, 401)
        def sub(i):
            key = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
                Encoding.X962, PublicFormat.UncompressedPoint)
            encode = lambda raw: base64.urlsafe_b64encode(raw).decode().rstrip("=")
            return {"subscription": {
                "endpoint": f"https://fcm.googleapis.com/fcm/send/test-{i}",
                "keys": {"p256dh": encode(key), "auth": encode(bytes(16))}}}
        subscriptions = {role: sub(i) for i, role in enumerate(ROLES)}
        coord = clients["coordenação"]
        reception = clients["recepção"]
        gate = clients["portaria"]
        admin = clients["superusuário"]
        self.assertEqual(self.post(coord, "push/subscribe", subscriptions["coordenação"]).status_code, 200)
        self.assertEqual(self.post(reception, "push/subscribe", subscriptions["coordenação"]).status_code, 409)
        for role in ("recepção", "portaria"):
            self.assertEqual(self.post(clients[role], "push/subscribe", subscriptions[role]).status_code, 200)
        def unread(client):
            return client.get("/api/push/inbox").json["unread"]
        def request_body(kind, matricula):
            return dict(tipo=kind, origem="Aluno", aluno="Estudante fictício",
                        matricula=matricula, responsavel="Fictício", telefone="85987654321",
                        data="2030-01-01", hora="12:00", justificativa="Teste")
        self.assertEqual(self.post(public, "solicitar", request_body("Saída", "PUSH-TEST")).status_code, 201)
        self.assertEqual([unread(c) for c in (coord, admin, reception, gate)], [1, 1, 0, 0])
        self.assertFalse(admin.get("/api/push/inbox").json["active"])
        with psycopg.connect() as conn:
            sid = conn.execute("SELECT id FROM solicitacoes").fetchone()[0]
            self.assertEqual(conn.execute("SELECT count(*) FROM push_avisos").fetchone()[0], 1)
        self.assertEqual(self.post(coord, f"pedidos/{sid}", {"acao": "aprovar"}).status_code, 200)
        self.assertEqual([unread(c) for c in (coord, admin, reception, gate)], [2, 2, 1, 0])
        self.assertEqual(self.post(reception, f"pedidos/{sid}", {"acao": "recepção"}).status_code, 200)
        self.assertEqual(unread(gate), 1)
        self.assertEqual(self.post(gate, f"pedidos/{sid}", {"acao": "portaria"}).status_code, 200)
        self.assertEqual(unread(gate), 1)
        self.assertEqual(self.post(public, "solicitar", request_body("Entrada", "PUSH-ENTRY")).status_code, 201)
        with psycopg.connect() as conn:
            entry = conn.execute("SELECT max(id) FROM solicitacoes").fetchone()[0]
        self.assertEqual(self.post(coord, f"pedidos/{entry}", {"acao": "aprovar"}).status_code, 200)
        self.assertEqual(self.post(reception, f"pedidos/{entry}", {"acao": "recepção"}).status_code, 200)
        self.assertEqual(unread(gate), 1)
        self.assertNotIn("PUSH-TEST", str(coord.get("/api/push/inbox").json))
        self.assertNotIn("Estudante fictício", str(coord.get("/api/push/inbox").json))
        self.assertEqual(self.post(coord, "push/announcement", {"message": "Teste"}).status_code, 403)
        self.assertEqual(self.post(admin, "push/announcement", {"message": "Comunicado interno"}).status_code, 200)
        self.assertEqual(unread(gate), 2)
        before = unread(reception)
        self.assertEqual(self.post(coord, "push/test", {}).status_code, 200)
        self.assertEqual(unread(reception), before)
        with patch("backend.push_worker.deliver", return_value=201) as send:
            with psycopg.connect(row_factory=dict_row) as conn:
                self.assertTrue(process_one(conn))
                self.assertEqual(conn.execute("SELECT count(*) AS n FROM push_avisos WHERE estado='sent'").fetchone()["n"], 1)
            send.assert_called_once()
        self.assertEqual(coord.get("/api/push/inbox?antes=-1").status_code, 400)
        with patch("backend.push.PAGE_SIZE", 1):
            page = coord.get("/api/push/inbox").json
            self.assertTrue(page["more"])
            mid = page["items"][0]["id"]
            earlier = coord.get(f"/api/push/inbox?antes={mid}").json
            self.assertLess(earlier["items"][0]["id"], mid)
        self.assertEqual(self.post(coord, "push/read", {"id": None}).status_code, 400)
        self.post(reception, "push/read", {"id": mid})
        self.assertEqual(unread(coord), page["unread"])
        self.assertEqual(unread(reception), before)
        self.post(coord, "push/read", {"id": mid})
        self.assertEqual(unread(coord), page["unread"] - 1)
        self.assertEqual(self.post(coord, "push/read", {}).status_code, 200)
        self.assertEqual(unread(coord), 0)
        self.assertEqual(unread(reception), before)
        self.assertEqual(self.post(coord, "logout", {}).status_code, 200)
        self.assertEqual(coord.get("/api/push/inbox").status_code, 401)
        with psycopg.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM push_dispositivos WHERE perfil='coordenação'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM solicitacoes").fetchone()[0], 2)

    def test_role_routing(self):
        from backend.push import recipients
        self.assertEqual(recipients("cadastro", "Saída", "PENDENTE", "aguardando"),
                         ("coordenação", "superusuário"))
        self.assertIn("recepção", recipients("aprovar", "Entrada", "APROVADA", "aguardando recepção"))
        self.assertNotIn("portaria", recipients("recepção", "Entrada", "APROVADA", "entrada concluída"))
        self.assertIn("portaria", recipients("recepção", "Saída", "APROVADA", "recepção confirmada"))


class PushTransportTests(unittest.TestCase):
    def test_real_encryption_and_vapid_signature_without_network(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from requests import Response
        from backend.push_worker import deliver, NoRedirectSession

        encode = lambda raw: base64.urlsafe_b64encode(raw).decode().rstrip("=")
        server = ec.generate_private_key(ec.SECP256R1())
        client = ec.generate_private_key(ec.SECP256R1())
        raw_private = server.private_numbers().private_value.to_bytes(32, "big")
        row = {"id": 1, "unread": 1, "endpoint": "https://web.push.apple.com/test",
               "p256dh": encode(client.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)),
               "auth": encode(bytes(16))}
        response = Response()
        response.status_code = 201
        response._content = b""
        with patch.dict("os.environ", {"SISGECE_VAPID_PRIVATE_KEY": encode(raw_private),
                                       "SISGECE_VAPID_SUBJECT": "mailto:push@example.org"}):
            with patch.object(NoRedirectSession, "request", return_value=response) as send:
                self.assertEqual(deliver(row), 201)
                send.assert_called_once()
                headers = {key.lower(): value for key, value in send.call_args.kwargs["headers"].items()}
                self.assertIn("authorization", headers)
                self.assertEqual(headers["content-encoding"], "aes128gcm")
