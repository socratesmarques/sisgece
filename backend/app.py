import hashlib
from ipaddress import ip_address
import os
import re
import secrets
from datetime import date, datetime, time
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

import bcrypt
import psycopg
from flask import Flask, Response, abort, g, jsonify, render_template, request
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from backend import push, reports
from backend.notifications.webhooks import register as register_webhook
from backend.notifications.outbox import enqueue
from backend.notifications.message_editor import register as register_message_editor
from backend.notifications.config import CONSENT_VERSION, CONSENT_TEXT, automatic_notifications_enabled
from backend.notifications.phone import normalize_phone
from backend.notifications.consent import revoke, subscribe
from backend.notifications.routes import register as register_notifications
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
# Fingerprints do conteúdo evitam cache antigo após uma atualização.
STATIC_ASSET_VERSIONS = {
    name: hashlib.sha256((ROOT / "frontend/static" / name).read_bytes()).hexdigest()[:12]
    for name in (
        "main.css", "shared.js", "public.js", "staff.js", "mascote.css", "mascote.js",
        "img/sisgece.svg", "img/sisgece-icone.svg", "push.js", "reports.js", "reports.css",
    )
}
app = Flask(
    __name__,
    template_folder=ROOT / "frontend/templates",
    static_folder=ROOT / "frontend/static",
)
app.config["MAX_CONTENT_LENGTH"] = 16384


def public_site_url(value):
    # Aceita a origem HTTPS da publicação, inclusive quando usa uma porta própria.
    origin = value.strip().lower().removesuffix("/")
    if not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]{1,5})?", origin):
        return None
    parsed = urlsplit(origin)
    labels = parsed.hostname.split(".")
    if len(labels) < 2 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels
    ):
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    if port == 0:
        return None
    return origin + "/"


app.config["PUBLIC_SITE_URL"] = public_site_url(os.getenv("SISGECE_PUBLIC_URL", ""))
app.config["GOOGLE_SITE_VERIFICATION"] = os.getenv("SISGECE_GOOGLE_SITE_VERIFICATION", "").strip()
LOCAL = os.getenv("LOCAL_HTTP") == "1"
ROLES = ("coordenação", "recepção", "portaria", "superusuário")
DUMMY = generate_password_hash(secrets.token_urlsafe())
COOKIE = "sisgece_local" if LOCAL else "__Host-sisgece"


def db():
    if "db" not in g:
        g.db = psycopg.connect(row_factory=dict_row, connect_timeout=4)
    return g.db


def query(sql, args=()):
    return db().execute(sql, args)


@app.after_request
def finish(response):
    if "db" in g and response.status_code < 400:
        g.db.commit()
    # Only public static files may be cached; pages and APIs carry personal data.
    cache_control = "no-store"
    if request.endpoint == "static":
        cache_control = "public, max-age=0, must-revalidate"
        filename = (request.view_args or {}).get("filename", "")
        version = STATIC_ASSET_VERSIONS.get(filename)
        is_versioned = (
            version is not None
            and request.args.getlist("v") == [version]
            and len(request.args) == 1
        )
        if (request.path == "/static/img/ifce-logo.374f13b.png" or is_versioned) and response.status_code in (200, 304):
            cache_control = "public, max-age=31536000, immutable"
    response.headers.update(
        {
            "Cache-Control": cache_control,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        }
    )
    public_resource = request.endpoint in {"public_home", "sitemap", "static"}
    if not (public_resource and app.config["PUBLIC_SITE_URL"] and response.status_code in (200, 304)):
        response.headers["X-Robots-Tag"] = "noindex"
    if not LOCAL:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.teardown_request
def close(error):
    if "db" in g:
        g.db.close()


@app.errorhandler(HTTPException)
def http_error(e):
    return jsonify(erro=e.description), e.code


@app.errorhandler(psycopg.Error)
def database_error(e):
    return jsonify(
        erro="Banco indisponível ou operação conflitante."
    ), 409 if isinstance(e, psycopg.IntegrityError) else 503


@app.before_request
def protect():
    if request.endpoint == "whatsapp_webhook":
        request.max_content_length = 1048576
        return
    if request.method == "POST":
        # Custom header cannot be sent cross-origin without a successful CORS preflight.
        if request.headers.get("X-SISGECE") != "1" or not request.is_json:
            abort(403)
        if not isinstance(request.get_json(), dict):
            abort(400)


def value(key, maximum=200, required=True):
    v = request.json.get(key, "")
    if (
        not isinstance(v, str)
        or len(v) > maximum
        or "\x00" in v
        or re.search(r"[\ud800-\udfff]", v)
        or (required and not v.strip())
    ):
        abort(400, "Campo inválido: " + key)
    return v.strip()


def digest(v):
    return hashlib.sha256(v.encode()).hexdigest()


PROXY_SECRET = os.environ.get("SISGECE_PROXY_SECRET", "")
if PROXY_SECRET and len(PROXY_SECRET) < 32:
    raise RuntimeError("SISGECE_PROXY_SECRET requer pelo menos 32 caracteres.")


def client_address():
    # Caddy overwrites both private headers. Ignore untrusted forwarding chains.
    provided = request.headers.get("X-SISGECE-Proxy", "")
    if PROXY_SECRET and secrets.compare_digest(provided.encode(), PROXY_SECRET.encode()):
        try:
            return str(ip_address(request.headers.get("X-SISGECE-Client", "")))
        except ValueError:
            pass
    return request.remote_addr or "unknown"


def increment(conn, key):
    return conn.execute("""INSERT INTO limites VALUES (%s,floor(extract(epoch FROM now())/600),1)
        ON CONFLICT(chave) DO UPDATE SET quantidade=CASE WHEN limites.janela=excluded.janela
        THEN limites.quantidade+1 ELSE 1 END, janela=excluded.janela RETURNING quantidade""",
        (key,)).fetchone()[0]


def expire_counters(conn):
    conn.execute("DELETE FROM limites WHERE janela < floor(extract(epoch FROM now())/600)-1")


def limited():
    abort(429, "Limite de tentativas. Tente novamente em dez minutos.")


def limit(kind, maximum):
    with psycopg.connect() as conn:
        expire_counters(conn)
        count = increment(conn, digest(kind + ":" + client_address()))
    if count > maximum:
        limited()


def check_login_budget(username):
    address = client_address()
    pair = digest("login-pair:" + address + ":" + username)
    source = digest("login-source:" + address)
    # Serialize checks for this client; a failed-login transaction is recorded
    # before releasing the lock, even though the HTTP request returns 401.
    query("SELECT pg_advisory_xact_lock(%s)", (int(source[:15], 16),))
    if query("""SELECT 1 FROM limites WHERE janela=floor(extract(epoch FROM now())/600)
        AND ((chave=%s AND quantidade>=15) OR (chave=%s AND quantidade>=60))""",
        (pair,source)).fetchone():
        limited()
    return pair,source


def staff(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*a, **kw):
            g.user = query(
                """SELECT a.id,a.nome,a.perfil FROM administradores a JOIN sessoes s ON s.funcionario=a.id
                WHERE s.token=%s AND s.expira>now() AND a.ativo FOR SHARE OF a""",
                (digest(request.cookies.get(COOKIE, "")),),
            ).fetchone()
            if not g.user:
                abort(401)
            if roles and g.user["perfil"] not in roles:
                abort(403)
            return fn(*a, **kw)

        return wrapped

    return decorator


def event(action, sid=None, note=None):
    return query(
        "INSERT INTO eventos(solicitacao,autor,acao,nota) VALUES (%s,%s,%s,%s) RETURNING id",
        (sid, g.get("user", {}).get("id"), action, note),
    ).fetchone()["id"]


@app.get("/")
def public_home():
    return home(equipe=False, canonical=app.config["PUBLIC_SITE_URL"],
                google_site_verification=app.config["GOOGLE_SITE_VERIFICATION"])


@app.get("/equipe")
def staff_home():
    return home(equipe=True)


def home(equipe, **metadata):
    return render_template("home.html", equipe=equipe,
                           whatsapp_consent_version=CONSENT_VERSION,
                           whatsapp_consent_text=CONSENT_TEXT,
                           assets=STATIC_ASSET_VERSIONS,
                           whatsapp_auto_mode=automatic_notifications_enabled(),
                           **metadata)


@app.get("/robots.txt")
def robots():
    canonical = app.config["PUBLIC_SITE_URL"]
    # Deixa rastreadores lerem o noindex sem divulgar rotas internas.
    content = "User-agent: *\nAllow: /\n"
    if canonical:
        content += f"Sitemap: {canonical}sitemap.xml\n"
    return Response(content, mimetype="text/plain")


@app.get("/sitemap.xml")
def sitemap():
    canonical = app.config["PUBLIC_SITE_URL"]
    if not canonical:
        abort(404)
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{escape(canonical)}</loc></url>\n"
        "</urlset>\n"
    )
    return Response(content, mimetype="application/xml")


@app.get("/api/ready")
def ready():
    query("SELECT 1 FROM sessoes LIMIT 0")
    return {"ok": True}


@app.post("/api/login")
def login():
    username = value("usuario", 64).lower()
    pair, source = check_login_budget(username)
    row = query(
        "SELECT * FROM administradores WHERE lower(usuario)=%s AND ativo",
        (username,),
    ).fetchone()
    password = request.json.get("senha")
    if not isinstance(password, str) or not 1 <= len(password) <= 512:
        abort(400, "Senha inválida.")
    hashed = row["senha_hash"] if row else DUMMY
    valid = (
        (
            len(password.encode()) <= 72
            and bcrypt.checkpw(password.encode(), hashed.encode())
        )
        if hashed.startswith("$2")
        else check_password_hash(hashed, password)
    )
    if not row or not valid:
        with psycopg.connect() as conn:
            expire_counters(conn)
            increment(conn, pair)
            increment(conn, source)
        abort(401, "Credenciais inválidas.")
    token = secrets.token_urlsafe(32)
    query("DELETE FROM sessoes WHERE expira<=now()")
    query(
        "INSERT INTO sessoes VALUES (%s,%s,now()+interval '8 hours')",
        (digest(token), row["id"]),
    )
    push.revoke_browser(db(), keep_account=row["id"])
    response = jsonify(ok=True)
    response.set_cookie(
        COOKIE, token, httponly=True, secure=not LOCAL, samesite="Strict", max_age=28800
    )
    return response


@app.post("/api/logout")
def logout():
    query(
        "DELETE FROM sessoes WHERE token=%s", (digest(request.cookies.get(COOKIE, "")),)
    )
    response = jsonify(ok=True)
    response.delete_cookie(COOKIE, secure=not LOCAL)
    push.revoke_browser(db(), response)
    return response


@app.get("/api/me")
@staff()
def me():
    return g.user


@app.post("/api/solicitar")
def submit():
    limit("envio", 30)
    data = {
        k: value(k, 80 if k == "matricula" else 200)
        for k in ("origem", "aluno", "responsavel", "matricula", "telefone")
    }
    if (
        data["origem"] not in ("Aluno", "Responsável")
        or not re.fullmatch(r"[0-9 ()+-]+", data["telefone"])
        or not 10 <= len(re.sub(r"\D", "", data["telefone"])) <= 15
    ):
        abort(400, "Tipo ou telefone inválido.")
    try:
        data["telefone"] = normalize_phone(data["telefone"])
    except ValueError as error:
        abort(400, str(error))
    if data["origem"] == "Responsável":
        cpf = value("cpf", 14)
        if not re.fullmatch(
            r"(?:[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})", cpf
        ):
            abort(400, "Formato de CPF inválido.")
        data.update(cpf=cpf, parentesco=value("parentesco", 80))
    dt, tm = value("data", 10), value("hora", 5)
    try:
        if (
            date.fromisoformat(dt).isoformat() != dt
            or time.fromisoformat(tm).strftime("%H:%M") != tm
        ):
            raise ValueError
    except ValueError:
        abort(400, "Data ou hora inválida.")
    movement = request.json.get("tipo", "Saída")
    if movement not in ("Entrada", "Saída"):
        abort(400, "Escolha entrada ou saída.")
    submission_hash = None
    if "idempotencia" in request.json:
        key = value("idempotencia", 36).lower()
        if not re.fullmatch(r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}", key):
            abort(400, "Identificador de envio inválido.")
        submission_hash = digest(key)
    protocol = secrets.token_hex(8).upper()
    tracking_key = secrets.token_urlsafe(32)
    # A restrição única serializa reenvios concorrentes antes de criar eventos.
    created = query(
        """INSERT INTO solicitacoes(tipo,status,etapa,declarado,protocolo,justificativa,
            data_solicitada,horario_solicitado,envio_hash,consulta_hash)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (envio_hash) WHERE envio_hash IS NOT NULL DO NOTHING RETURNING id""",
        (movement, "PENDENTE", None if movement == "Entrada" else "aguardando",
         Jsonb(data), protocol, value("justificativa", 2000), dt, tm,
         submission_hash, digest(tracking_key)),
    ).fetchone()
    if not created:
        abort(409, "Este envio já foi registrado. Consulte a coordenação antes de enviar outro pedido.")
    sid = created["id"]
    try:
        subscribe(db(), sid, request.json)
    except ValueError as error:
        abort(400, str(error))
    event_id = event(movement+" · envio por " + data["origem"], sid)
    enqueue(db(), sid, event_id, "cadastro")
    push.enqueue(db(), sid, event_id, "cadastro")
    return {"ok": True, "protocolo": protocol, "consulta": tracking_key}, 201


@app.post("/api/acompanhar")
def track_request():
    limit("acompanhamento", 60)
    # A chave privada é emitida uma única vez e nunca faz parte da URL.
    key = request.json.get("consulta")
    row = None
    if isinstance(key, str) and re.fullmatch(r"[a-zA-Z0-9_-]{43}", key):
        row = query(
            """SELECT tipo,status,etapa FROM solicitacoes
            WHERE consulta_hash=%s AND excluida_em IS NULL""",
            (digest(key),),
        ).fetchone()
    if row is None:
        abort(404, "Solicitação indisponível. Confira a chave no comprovante.")
    return row


def page():
    try:
        return max(1, min(100000000, int(request.args.get("pagina", 1))))
    except ValueError:
        abort(400)


def listing(sql, args):
    rows = query(sql + " LIMIT 26 OFFSET %s", (*args, (page() - 1) * 25)).fetchall()
    return {"itens": rows[:25], "mais": len(rows) > 25}


def restricted():
    return g.user["perfil"] in ("recepção", "portaria")


@app.get("/api/pedidos")
@staff()
def requests_list():
    term = "%" + request.args.get("q", "")[:200] + "%"
    status = request.args.get("status", "")
    stage = request.args.get("etapa", "")
    movement = request.args.get("tipo", "")
    role = g.user["perfil"]
    try:
        start = date.fromisoformat(request.args["data"]) if request.args.get("data") else None
        end = date.fromisoformat(request.args["ate"]) if request.args.get("ate") else start
    except ValueError:
        abort(400, "Data de pesquisa inválida.")
    if start and end and start > end:
        abort(400, "A data final deve ser igual ou posterior à data inicial.")
    order = "ASC" if request.args.get("ordem") == "antigos" else "DESC"
    if restricted() and (request.args.get("indicador") or request.args.get("dias")):
        abort(403)
    report_filter, report_args = reports.list_filter()
    if stage:
        if stage not in reports.STAGES:
            abort(400, "Etapa inválida.")
        report_filter += " AND " + reports.approved(stage)
    return listing(
        """SELECT id,tipo,protocolo,declarado->>'aluno' AS aluno,status,etapa,
            data_solicitada::text, horario_solicitado::text
        FROM solicitacoes
        WHERE excluida_em IS NULL
        AND (protocolo ILIKE %s OR declarado->>'aluno' ILIKE %s OR declarado->>'matricula' ILIKE %s)
        AND (%s='' OR status=%s) AND (%s='' OR tipo=%s)
        AND (%s::date IS NULL OR data_solicitada>=%s::date)
        AND (%s::date IS NULL OR data_solicitada<=%s::date)
        AND (%s OR CASE %s
          WHEN 'recepção' THEN status='APROVADA' AND (
            (lower(tipo)='entrada' AND etapa='aguardando recepção')
            OR (lower(tipo) IN ('saida','saída') AND etapa='aguardando'))
          WHEN 'portaria' THEN status='APROVADA' AND etapa='recepção confirmada'
          ELSE status IN ('PENDENTE','RECEBIDA') AND lower(tipo) IN ('entrada','saida','saída')
        END)
        AND (%s OR (status='APROVADA' AND (
          lower(tipo) IN ('saida','saída')
          OR (%s='recepção' AND lower(tipo)='entrada'
              AND etapa IN ('aguardando recepção','entrada concluída'))
        )))""" + report_filter + " ORDER BY id " + order,
        (term, term, term, status, status, movement, movement,
         start, start, end, end, request.args.get("fila") != "1", role,
         not restricted(), role, *report_args),
    )


def instant(v):
    return v.astimezone(ZoneInfo("America/Fortaleza")).strftime("%d/%m/%Y %H:%M:%S")


@app.get("/api/pedidos/<int:sid>")
@staff()
def details(sid):
    row = query(
        """SELECT protocolo,declarado,justificativa,data_solicitada::text,horario_solicitado::text,tipo,status,etapa,mensagem
        FROM solicitacoes WHERE id=%s AND excluida_em IS NULL""",
        (sid,),
    ).fetchone()
    if not row:
        abort(404)
    if restricted():
        exit_visible = row["tipo"].lower() in ("saida", "saída")
        entry_visible = (
            g.user["perfil"] == "recepção" and row["tipo"].lower() == "entrada"
            and row["etapa"] in ("aguardando recepção", "entrada concluída")
        )
        if row["status"] != "APROVADA" or not (exit_visible or entry_visible):
            abort(404)
    if restricted():
        row["declarado"] = {k: row["declarado"].get(k) for k in ("aluno", "matricula")}
        del row["justificativa"], row["mensagem"]
    events = listing(
        """SELECT e.acao,a.nome AS autor,e.quando,CASE WHEN %s THEN NULL ELSE nota END AS nota
        FROM eventos e LEFT JOIN administradores a ON a.id=e.autor WHERE solicitacao=%s ORDER BY e.id DESC""",
        (restricted(), sid),
    )
    for item in events["itens"]:
        item["quando"] = instant(item["quando"])
    checks = {}
    if row["tipo"].lower() == "entrada":
        steps = (("recepção", row["etapa"] == "entrada concluída"),)
    else:
        steps = (
            ("recepção", row["etapa"] in ("recepção confirmada", "saída concluída")),
            ("portaria", row["etapa"] == "saída concluída"),
        )
    for step, valid in steps:
        entry = None
        if valid:
            entry = query(
                """SELECT a.nome, e.quando FROM eventos e JOIN administradores a ON a.id=e.autor
                WHERE e.solicitacao=%s AND e.acao=%s ORDER BY e.id DESC LIMIT 1""",
                (sid, step),
            ).fetchone()
            if entry:
                entry["quando"] = instant(entry["quando"])
        checks[step] = entry
    return {**row, "confirmacoes": checks, "historico": events}


@app.post("/api/pedidos/<int:sid>")
@staff()
def act(sid):
    action = value("acao")
    role = g.user["perfil"]
    if (action in ("recepção", "portaria") and role != action) or (
        action not in ("recepção", "portaria")
        and role not in ("coordenação", "superusuário")
    ):
        abort(403)
    row = query(
        "SELECT status,etapa,tipo FROM solicitacoes WHERE id=%s AND excluida_em IS NULL FOR UPDATE",
        (sid,),
    ).fetchone()
    if not row:
        abort(404)
    is_exit = row["tipo"].lower() in ("saida", "saída")
    if not is_exit and row["tipo"].lower() != "entrada":
        abort(409, "Movimentação histórica disponível apenas para consulta.")
    if not is_exit and action in ("portaria", "corrigir portaria"):
        abort(409, "A portaria não participa das solicitações de entrada.")
    status, stage = row["status"], row["etapa"]
    note = value("nota", 2000, False)
    if action in ("aprovar", "reprovar") and status in ("PENDENTE", "RECEBIDA"):
        msg = value("mensagem", 2000, action == "reprovar")
        query(
            """UPDATE solicitacoes SET status=%s,
                etapa=CASE WHEN tipo='Entrada' AND %s='APROVADA'
                    THEN 'aguardando recepção' ELSE etapa END,
                administrador_id=%s,analisado_em=clock_timestamp(),
                mensagem=%s,observacao_coordenacao=%s WHERE id=%s""",
            (
                "APROVADA" if action == "aprovar" else "REPROVADA",
                "APROVADA" if action == "aprovar" else "REPROVADA",
                g.user["id"],
                msg,
                note,
                sid,
            ),
        )
        note = "Mensagem ao solicitante: " + msg + "\nNota interna: " + note
    elif (
        action in ("recepção", "portaria")
        and status == "APROVADA"
        and stage == (
            {"recepção": "aguardando", "portaria": "recepção confirmada"}[action]
            if is_exit else "aguardando recepção"
        )
    ):
        next_stage = (
            ("recepção confirmada" if is_exit else "entrada concluída")
            if action == "recepção" else "saída concluída"
        )
        query(
            "UPDATE solicitacoes SET etapa=%s WHERE id=%s",
            (next_stage, sid),
        )
    elif (
        action in ("corrigir recepção", "corrigir portaria", "reabrir análise")
        and status in ("APROVADA", "REPROVADA")
    ):
        note = value("nota", 2000)
        if (
            action == "corrigir portaria"
            and stage != "saída concluída"
            or action == "corrigir recepção"
            and (stage == "aguardando" if is_exit else stage != "entrada concluída")
        ):
            abort(409)
        query(
            "UPDATE solicitacoes SET etapa=%s WHERE id=%s",
            (
                "recepção confirmada"
                if action == "corrigir portaria"
                else ("aguardando" if is_exit else None)
                    if action == "reabrir análise"
                else ("aguardando" if is_exit else "aguardando recepção"),
                sid,
            ),
        )
        if action == "reabrir análise":
            query(
                "UPDATE solicitacoes SET status='PENDENTE',mensagem=NULL,observacao_coordenacao=NULL,administrador_id=NULL,analisado_em=NULL WHERE id=%s",
                (sid,),
            )
    else:
        abort(409, "Ação incompatível com a situação atual.")
    event_id = event(action, sid, note)
    enqueue(db(), sid, event_id, action)
    push.enqueue(db(), sid, event_id, action)
    return {"ok": True}


@app.post("/api/pedidos/<int:sid>/excluir")
@staff("coordenação", "superusuário")
def delete_request(sid):
    row = query("SELECT excluida_em FROM solicitacoes WHERE id=%s FOR NO KEY UPDATE", (sid,)).fetchone()
    if not row:
        abort(404, "Solicitação não encontrada.")
    if row["excluida_em"] is None:
        query("UPDATE solicitacoes SET excluida_em=clock_timestamp() WHERE id=%s", (sid,))
        revoke(db(), sid)
        query("DELETE FROM push_avisos WHERE solicitacao=%s", (sid,))
        query("DELETE FROM push_pedidos WHERE solicitacao=%s", (sid,))
        query("DELETE FROM push_equipe_avisos WHERE solicitacao=%s", (sid,))
        event("Solicitação excluída", sid)
    return {"ok": True}


@app.get("/api/contas")
@staff("superusuário")
def accounts():
    term = "%" + request.args.get("q", "")[:200] + "%"
    return listing(
        "SELECT id,nome,usuario,ativo,perfil FROM administradores WHERE nome ILIKE %s OR usuario ILIKE %s ORDER BY lower(nome),id", (term,term)
    )


@app.get("/api/historico")
@staff()
def request_history():
    term = "%" + request.args.get("q", "")[:200] + "%"
    rows = listing("""SELECT s.protocolo,s.tipo,s.declarado->>'aluno' AS aluno,
        e.acao,e.quando,a.nome AS autor FROM eventos e
        JOIN solicitacoes s ON s.id=e.solicitacao
        LEFT JOIN administradores a ON a.id=e.autor
        WHERE (%s OR (s.excluida_em IS NULL AND s.status='APROVADA' AND (
            lower(s.tipo) IN ('saida','saída')
            OR (%s='recepção' AND lower(s.tipo)='entrada'
                AND s.etapa IN ('aguardando recepção','entrada concluída'))
        )))
        AND (s.protocolo ILIKE %s OR s.declarado->>'aluno' ILIKE %s OR s.declarado->>'matricula' ILIKE %s)
        ORDER BY e.id DESC""", (not restricted(),g.user["perfil"],term,term,term))
    for row in rows["itens"]:
        row["quando"] = instant(row["quando"])
    return rows


@app.get("/api/auditoria")
@staff("superusuário")
def audit():
    term = "%" + request.args.get("q", "")[:200] + "%"
    rows = listing(
        """SELECT e.acao,e.nota,e.quando,a.nome FROM eventos e LEFT JOIN administradores a ON a.id=e.autor WHERE solicitacao IS NULL AND (e.acao ILIKE %s OR a.nome ILIKE %s OR e.nota ILIKE %s) ORDER BY e.id DESC""",
        (term, term, term),
    )
    for row in rows["itens"]:
        row["quando"] = instant(row["quando"])
    return rows


@app.post("/api/contas")
@staff("superusuário")
def account():
    # Serialize edits, including simultaneous demotions of different administrators.
    if not query("SELECT pg_try_advisory_xact_lock(538001) AS ok").fetchone()["ok"]:
        abort(409, "Outra edição em andamento.")
    role = value("perfil")
    usuario = value("usuario", 64).lower()
    name = value("nome")
    uid = request.json.get("id")
    active = request.json.get("ativo", True)
    password = request.json.get("senha", "")
    if not isinstance(password, str) or len(password) > 512:
        abort(400, "Senha inválida.")
    if (
        role not in ROLES
        or not re.fullmatch(r"[a-z0-9._-]{1,64}", usuario)
        or type(active) != bool
        or (password or not uid)
        and len(password) < 8
    ):
        abort(400, "Dados da conta inválidos (senha mínima de 8 caracteres).")
    hashed = generate_password_hash(password) if password else None
    if uid is None:
        uid = query(
            "INSERT INTO administradores(nome,usuario,perfil,ativo,senha_hash) VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (name, usuario, role, active, hashed),
        ).fetchone()["id"]
        action = "Criação"
    else:
        if type(uid) != int:
            abort(400)
        old = query(
            "SELECT perfil,ativo FROM administradores WHERE id=%s FOR UPDATE", (uid,)
        ).fetchone()
        if not old:
            abort(404)
        if (
            old["ativo"]
            and old["perfil"] == "superusuário"
            and (not active or role != "superusuário")
            and not query(
                "SELECT 1 FROM administradores WHERE perfil='superusuário' AND ativo AND id<>%s",
                (uid,),
            ).fetchone()
        ):
            abort(409, "É necessário manter um superusuário ativo.")
        query(
            "UPDATE administradores SET nome=%s,usuario=%s,perfil=%s,ativo=%s,senha_hash=coalesce(%s,senha_hash) WHERE id=%s",
            (name, usuario, role, active, hashed, uid),
        )
        query("DELETE FROM sessoes WHERE funcionario=%s", (uid,))
        push.revoke_account(db(), uid, clear_inbox=(old["perfil"] != role or not active))
        action = "Alteração"
    event(
        action + " de conta",
        note=f"Funcionário {uid} · {role} · " + ("ativo" if active else "inativo"),
    )
    return {"ok": True}


register_notifications(app, query, staff)

register_webhook(app, db)


register_message_editor(app, db, staff, event)


push.register(app, db, staff, limit, event)
reports.register(app, query, staff)
