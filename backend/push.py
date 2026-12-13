"""Web Push exclusivo de funcionários autenticados."""
import base64
import hashlib
import os
import re
import secrets
from urllib.parse import urlsplit

from flask import abort, g, jsonify, request, send_from_directory

COOKIE = "__Host-sisgece-push" if os.getenv("LOCAL_HTTP") != "1" else "sisgece_push_local"
SECURE = os.getenv("LOCAL_HTTP") != "1"
TTL = 90 * 24 * 60 * 60
PAGE_SIZE = 50
COORD = ("coordenação", "superusuário")
ALL_ROLES = (*COORD, "recepção", "portaria")
EVENTS = {
    "cadastro": "Nova solicitação aguardando análise.",
    "aprovar": "Solicitação aprovada. Há uma etapa aguardando confirmação.",
    "reprovar": "Uma solicitação foi reprovada.",
    "recepção": "Recepção confirmou uma movimentação.",
    "portaria": "Portaria confirmou uma saída.",
    "reabrir análise": "Uma solicitação voltou para análise.",
    "corrigir recepção": "Uma etapa da recepção precisa de nova confirmação.",
    "corrigir portaria": "Uma etapa da portaria precisa de nova confirmação.",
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
    return conn.execute("""SELECT id FROM push_dispositivos
        WHERE token_hash=%s AND funcionario=%s AND perfil=%s AND expira_em>now()""",
        (token_hash(), g.user["id"], g.user["perfil"])).fetchone()


def revoke_browser(conn, response=None, keep_account=None):
    conn.execute("""DELETE FROM push_dispositivos WHERE token_hash=%s
        AND (%s::integer IS NULL OR funcionario<>%s::integer)""",
        (token_hash(), keep_account, keep_account))
    if response is not None:
        response.delete_cookie(COOKIE, secure=SECURE, httponly=True,
                               samesite="Strict", path="/")


def revoke_account(conn, uid, clear_inbox=False):
    conn.execute("DELETE FROM push_dispositivos WHERE funcionario=%s", (uid,))
    if clear_inbox:
        conn.execute("DELETE FROM push_equipe_avisos WHERE funcionario=%s", (uid,))


def recipients(action, movement, status, stage):
    # Recepção é a primeira etapa de entrada e saída; portaria só confirma saída.
    if action in ("cadastro", "reprovar", "reabrir análise"):
        return COORD
    if action in ("aprovar", "corrigir recepção") and status == "APROVADA":
        return (*COORD, "recepção")
    if action in ("recepção", "corrigir portaria") and status == "APROVADA" and stage == "recepção confirmada" and movement.lower() in ("saída", "saida"):
        return (*COORD, "portaria")
    return COORD


def notify(conn, event_id, sid, text, roles):
    conn.execute("""INSERT INTO push_equipe_avisos(funcionario,perfil,evento,solicitacao,texto)
        SELECT id,perfil,%s,%s,%s FROM administradores
        WHERE ativo AND perfil=ANY(%s)
        ON CONFLICT(funcionario,evento) DO NOTHING""",
        (event_id, sid, text, list(roles)))
    if enabled():
        conn.execute("""INSERT INTO push_avisos(dispositivo,evento,solicitacao,texto)
            SELECT d.id,n.evento,n.solicitacao,n.texto FROM push_equipe_avisos n
            JOIN push_dispositivos d ON d.funcionario=n.funcionario AND d.perfil=n.perfil
            WHERE n.evento=%s AND d.expira_em>now()
            ON CONFLICT(dispositivo,evento) DO NOTHING""", (event_id,))


def enqueue(conn, sid, event_id, action):
    if action not in EVENTS:
        return
    row = conn.execute("SELECT tipo,status,etapa FROM solicitacoes WHERE id=%s", (sid,)).fetchone()
    if row:
        notify(conn, event_id, sid, EVENTS[action],
               recipients(action, row["tipo"], row["status"], row["etapa"]))


def register(app, db, staff, limit, event):
    @app.get("/sw.js")
    def push_service_worker():
        return send_from_directory(app.static_folder, "push-sw.js", mimetype="application/javascript")

    @app.get("/api/push/config")
    @staff()
    def push_config():
        return {"enabled": bool(enabled()), "key": os.getenv("SISGECE_VAPID_PUBLIC_KEY", "") if enabled() else ""}

    @app.post("/api/push/subscribe")
    @staff()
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
        uid, role = g.user["id"], g.user["perfil"]
        conn.execute("DELETE FROM push_dispositivos WHERE endpoint=%s AND expira_em<=now()", (endpoint,))
        existing = conn.execute("""SELECT id,funcionario,perfil,p256dh,auth FROM push_dispositivos
            WHERE endpoint=%s FOR UPDATE""", (endpoint,)).fetchone()
        row = device(conn)
        # Nunca transfira uma inscrição entre contas. Reinscrição local cria novo endpoint.
        if existing and (existing["funcionario"] != uid or existing["perfil"] != role or
                         existing["p256dh"] != p256dh or existing["auth"] != auth):
            abort(409, "Inscrição vinculada a outro acesso. Reative neste dispositivo.")
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode()).hexdigest()
        if row and (not existing or row["id"] != existing["id"]):
            conn.execute("DELETE FROM push_dispositivos WHERE id=%s", (row["id"],))
        if existing:
            conn.execute("""UPDATE push_dispositivos SET token_hash=%s,
                expira_em=now()+interval '90 days' WHERE id=%s""", (digest, existing["id"]))
        else:
            conn.execute("""INSERT INTO push_dispositivos(token_hash,endpoint,p256dh,auth,funcionario,perfil)
                VALUES (%s,%s,%s,%s,%s,%s)""", (digest, endpoint, p256dh, auth, uid, role))
        response = jsonify(ok=True)
        response.set_cookie(COOKIE, token, secure=SECURE, httponly=True,
                            samesite="Strict", path="/", max_age=TTL)
        return response

    @app.post("/api/push/unsubscribe")
    @staff()
    def push_unsubscribe():
        row = device(db())
        if row:
            db().execute("DELETE FROM push_dispositivos WHERE id=%s", (row["id"],))
        response = jsonify(ok=True)
        response.delete_cookie(COOKIE, secure=SECURE, httponly=True, samesite="Strict", path="/")
        return response

    @app.get("/api/push/inbox")
    @staff()
    def push_inbox():
        conn = db()
        uid, role = g.user["id"], g.user["perfil"]
        row = device(conn)
        cursor = request.args.get("antes")
        if cursor is not None and not re.fullmatch(r"[1-9][0-9]{0,17}", cursor):
            abort(400, "Página de avisos inválida.")
        items = conn.execute("""SELECT id,texto,criado_em,lido FROM push_equipe_avisos
            WHERE funcionario=%s AND perfil=%s AND criado_em>now()-interval '30 days'
            AND id < COALESCE(%s::bigint,9223372036854775807)
            ORDER BY id DESC LIMIT %s""", (uid, role, cursor, PAGE_SIZE + 1)).fetchall()
        unread = conn.execute("""SELECT count(*) AS n FROM push_equipe_avisos
            WHERE funcionario=%s AND perfil=%s AND NOT lido AND criado_em>now()-interval '30 days'""",
            (uid, role)).fetchone()["n"]
        last = None
        if row:
            last = conn.execute("""SELECT estado,tentativas FROM push_avisos
                WHERE dispositivo=%s ORDER BY id DESC LIMIT 1""", (row["id"],)).fetchone()
        return {"active": bool(enabled() and row), "items": items[:PAGE_SIZE],
                "more": len(items) > PAGE_SIZE, "unread": unread, "last": last}

    @app.post("/api/push/read")
    @staff()
    def push_read():
        mid = request.json.get("id")
        if "id" in request.json and (type(mid) is not int or not 0 < mid < 2**63):
            abort(400, "Aviso inválido.")
        db().execute("""UPDATE push_equipe_avisos SET lido=true
                     WHERE funcionario=%s AND perfil=%s AND NOT lido
                     AND id=COALESCE(%s::bigint,id)""", (g.user["id"], g.user["perfil"], mid))
        return {"ok": True}

    @app.post("/api/push/test")
    @staff()
    def push_test():
        if not enabled():
            abort(503, "Notificações indisponíveis.")
        limit("push-test", 5)
        conn = db()
        row = device(conn)
        if not row:
            abort(409, "Ative as notificações neste dispositivo primeiro.")
        event_id = event("Teste Web Push")
        conn.execute("""INSERT INTO push_equipe_avisos(funcionario,perfil,evento,texto)
            VALUES (%s,%s,%s,'Teste de notificações SISGESE.')""",
            (g.user["id"], g.user["perfil"], event_id))
        conn.execute("""INSERT INTO push_avisos(dispositivo,evento,texto)
            VALUES (%s,%s,'Teste de notificações SISGESE.')""", (row["id"], event_id))
        return {"ok": True}

    @app.post("/api/push/announcement")
    @staff("superusuário")
    def push_announcement():
        limit("push-announcement", 5)
        message = request.json.get("message")
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 300 or "\x00" in message:
            abort(400, "Comunicado inválido.")
        conn = db()
        event_id = event("Comunicado Web Push", note=message.strip())
        notify(conn, event_id, None, message.strip(), ALL_ROLES)
        return {"ok": True}
