"""Web Push público: a inscrição pertence ao navegador que enviou o pedido."""
import base64
import hashlib
import os
import re
import secrets
from urllib.parse import urlsplit

from flask import abort, jsonify, request, send_from_directory

COOKIE = "__Host-sisgece-push" if os.getenv("LOCAL_HTTP") != "1" else "sisgece_push_local"
SECURE = os.getenv("LOCAL_HTTP") != "1"
TTL = 90 * 24 * 60 * 60
EVENTS = {
    "cadastro": "Sua solicitação foi recebida.",
    "aprovar": "Uma solicitação deste dispositivo foi aprovada.",
    "reprovar": "Uma solicitação deste dispositivo foi reprovada.",
    "recepção": "Uma etapa da solicitação foi confirmada pela recepção.",
    "portaria": "Uma etapa da solicitação foi confirmada pela portaria.",
    "reabrir análise": "Uma solicitação voltou para análise.",
    "corrigir recepção": "Uma etapa da solicitação foi atualizada.",
    "corrigir portaria": "Uma etapa da solicitação foi atualizada.",
}


def enabled():
    return (os.getenv("SISGECE_PUSH_ENABLED") == "1" and
            all(os.getenv(key) for key in ("SISGECE_VAPID_PUBLIC_KEY",
                "SISGECE_VAPID_PRIVATE_KEY", "SISGECE_VAPID_SUBJECT")))


def endpoint_allowed(value):
    # Nunca permitir que o worker faça requisições a destinos arbitrários.
    if not isinstance(value, str) or len(value) > 2048 or re.search(r"[\s\\]", value):
        return False
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        allowed = (host in ("fcm.googleapis.com", "updates.push.services.mozilla.com",
                            "web.push.apple.com") or
                   host.endswith(".notify.windows.com") or
                   host.endswith(".push.apple.com") or
                   host.endswith(".push.services.mozilla.com"))
        return (url.scheme == "https" and allowed and url.netloc == host and
                url.path.startswith("/") and len(url.path) > 1 and not url.fragment)
    except ValueError:
        return False


def valid_key(value, length):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value):
        return False
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        return len(raw) == length and (length != 65 or raw[0] == 4)
    except ValueError:
        return False


def token_hash():
    token = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    return hashlib.sha256(token.encode()).hexdigest()


def device(conn):
    return conn.execute(
        "SELECT id FROM push_dispositivos WHERE token_hash=%s AND expira_em>now()",
        (token_hash(),)).fetchone()


def bind_request(conn, sid):
    if enabled() and request.cookies.get(COOKIE):
        row = device(conn)
        if row:
            conn.execute("INSERT INTO push_pedidos VALUES (%s,%s) ON CONFLICT DO NOTHING",
                         (row["id"], sid))


def enqueue(conn, sid, event_id, action):
    if enabled() and action in EVENTS:
        conn.execute("""INSERT INTO push_avisos(dispositivo,evento,solicitacao,texto)
            SELECT p.dispositivo,%s,p.solicitacao,%s FROM push_pedidos p
            JOIN push_dispositivos d ON d.id=p.dispositivo
            WHERE p.solicitacao=%s AND d.expira_em>now()
            ON CONFLICT(dispositivo,evento) DO NOTHING""", (event_id, EVENTS[action], sid))


def register(app, db, staff, limit, event):
    @app.get("/sw.js")
    def push_service_worker():
        return send_from_directory(app.static_folder, "push-sw.js", mimetype="application/javascript")

    @app.get("/api/push/config")
    def push_config():
        return {"enabled": bool(enabled()), "key": os.getenv("SISGECE_VAPID_PUBLIC_KEY", "") if enabled() else ""}

    @app.post("/api/push/subscribe")
    def push_subscribe():
        if not enabled():
            abort(503, "Notificações indisponíveis.")
        limit("push-subscribe", 30)
        subscription = request.json.get("subscription")
        if not isinstance(subscription, dict):
            abort(400)
        endpoint, keys = subscription.get("endpoint"), subscription.get("keys")
        if not endpoint_allowed(endpoint) or not isinstance(keys, dict):
            abort(400, "Inscrição inválida.")
        p256dh, auth = keys.get("p256dh"), keys.get("auth")
        if not valid_key(p256dh, 65) or not valid_key(auth, 16):
            abort(400, "Chaves de inscrição inválidas.")
        conn = db()
        row = device(conn)
        # Inscrição não é credencial: não transferir histórico com base no endpoint.
        conn.execute("DELETE FROM push_dispositivos WHERE endpoint=%s AND expira_em<=now()", (endpoint,))
        if row:
            conn.execute("""UPDATE push_dispositivos SET endpoint=%s,p256dh=%s,auth=%s,
                expira_em=now()+interval '90 days' WHERE id=%s""",
                (endpoint, p256dh, auth, row["id"]))
            return {"ok": True}
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode()).hexdigest()
        conn.execute("INSERT INTO push_dispositivos(token_hash,endpoint,p256dh,auth) VALUES (%s,%s,%s,%s)",
                     (digest, endpoint, p256dh, auth))
        response = jsonify(ok=True)
        response.set_cookie(COOKIE, token, secure=SECURE, httponly=True,
                            samesite="Strict", path="/", max_age=TTL)
        return response

    @app.post("/api/push/unsubscribe")
    def push_unsubscribe():
        db().execute("DELETE FROM push_dispositivos WHERE token_hash=%s", (token_hash(),))
        response = jsonify(ok=True)
        response.delete_cookie(COOKIE, secure=SECURE, httponly=True, samesite="Strict", path="/")
        return response

    @app.get("/api/push/inbox")
    def push_inbox():
        if not enabled() or not token_hash():
            return {"active": False, "items": [], "unread": 0}
        conn = db()
        row = device(conn)
        if not row:
            return {"active": False, "items": [], "unread": 0}
        items = conn.execute("""SELECT id,texto,criado_em,lido FROM push_avisos
            WHERE dispositivo=%s ORDER BY id DESC LIMIT 50""", (row["id"],)).fetchall()
        unread = conn.execute("SELECT count(*) AS n FROM push_avisos WHERE dispositivo=%s AND NOT lido",
                              (row["id"],)).fetchone()["n"]
        return {"active": True, "items": items, "unread": unread}

    @app.post("/api/push/read")
    def push_read():
        if token_hash():
            db().execute("""UPDATE push_avisos SET lido=true WHERE dispositivo IN
                (SELECT id FROM push_dispositivos WHERE token_hash=%s AND expira_em>now())""",
                (token_hash(),))
        return {"ok": True}

    @app.post("/api/push/announcement")
    @staff("superusuário")
    def push_announcement():
        if not enabled():
            abort(503, "Notificações indisponíveis.")
        limit("push-announcement", 5)
        message = request.json.get("message")
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 300 or "\x00" in message:
            abort(400, "Comunicado inválido.")
        conn = db()
        event_id = event("Comunicado Web Push", note=message.strip())
        conn.execute("""INSERT INTO push_avisos(dispositivo,evento,texto)
            SELECT id,%s,%s FROM push_dispositivos WHERE expira_em>now()
            ON CONFLICT(dispositivo,evento) DO NOTHING""", (event_id, message.strip()))
        return {"ok": True}
