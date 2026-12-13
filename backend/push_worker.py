"""Worker separado: python -m backend.push_worker [--once]."""
import argparse
import json
import os
import time

import psycopg
from psycopg.rows import dict_row
import requests
from pywebpush import webpush, WebPushException
from backend.push import enabled, endpoint_allowed


class NoRedirectSession(requests.Session):
    def request(self, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


def deliver(row):
    if not endpoint_allowed(row["endpoint"]):
        return 410
    with NoRedirectSession() as session:
        session.trust_env = False
        try:
            response = webpush(
                subscription_info={"endpoint": row["endpoint"], "keys": {
                    "p256dh": row["p256dh"], "auth": row["auth"]}},
                data=json.dumps({"tag": "sisgece-" + str(row["id"]), "unread": row["unread"]}),
                vapid_private_key=os.environ["SISGECE_VAPID_PRIVATE_KEY"],
                vapid_claims={"sub": os.environ["SISGECE_VAPID_SUBJECT"]},
                ttl=3600, timeout=8, requests_session=session)
            return response.status_code
        except WebPushException as error:
            return error.response.status_code if error.response is not None else 503
        except (requests.RequestException, ValueError):
            return 503


def maintain(conn):
    conn.execute("""DELETE FROM push_dispositivos d WHERE expira_em<=now()
        OR NOT EXISTS (SELECT 1 FROM administradores a
            WHERE a.id=d.funcionario AND a.ativo AND a.perfil=d.perfil)""")
    conn.execute("DELETE FROM push_equipe_avisos WHERE criado_em<now()-interval '30 days'")
    conn.execute("DELETE FROM push_avisos WHERE criado_em<now()-interval '30 days'")
    conn.execute("""UPDATE push_avisos SET estado='failed'
        WHERE estado='pending' AND criado_em<now()-interval '1 day'""")


def process_one(conn):
    # Lock device first; prevents concurrent revocation or other sends for it.
    row = conn.execute("""SELECT a.id,a.dispositivo,a.tentativas,d.endpoint,d.p256dh,d.auth,
        (SELECT count(*) FROM push_equipe_avisos u WHERE u.funcionario=d.funcionario
         AND u.perfil=d.perfil AND NOT u.lido AND u.criado_em>now()-interval '30 days') AS unread
        FROM push_avisos a JOIN push_dispositivos d ON d.id=a.dispositivo
        JOIN administradores f ON f.id=d.funcionario AND f.ativo AND f.perfil=d.perfil
        WHERE a.estado='pending' AND a.proxima_tentativa<=now() AND d.expira_em>now()
        AND a.criado_em>=now()-interval '1 day'
        ORDER BY a.id LIMIT 1 FOR UPDATE OF d,a SKIP LOCKED""").fetchone()
    if not row:
        return False
    code = deliver(row)
    print(f"push_worker notice={row['id']} http_status={code} attempt={row['tentativas'] + 1}", flush=True)
    if code in (404, 410):
        conn.execute("DELETE FROM push_dispositivos WHERE id=%s", (row["dispositivo"],))
    else:
        attempt = row["tentativas"] + 1
        state = ("sent" if 200 <= code < 300 else
                 "pending" if attempt < 5 and (code == 429 or code >= 500) else "failed")
        conn.execute("""UPDATE push_avisos SET estado=%s,tentativas=%s,
            proxima_tentativa=now()+make_interval(secs=>%s) WHERE id=%s""",
            (state, attempt, 60 * 2 ** attempt, row["id"]))
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if not enabled():
        raise SystemExit("Web Push desabilitado ou configuração VAPID incompleta.")
    next_cleanup = 0
    while True:
        try:
            with psycopg.connect(row_factory=dict_row, connect_timeout=4) as conn:
                if time.monotonic() >= next_cleanup:
                    maintain(conn)
                    conn.commit()
                    next_cleanup = time.monotonic() + 900
                worked = process_one(conn)
        except psycopg.Error:
            print("push_worker database_unavailable", flush=True)
            if args.once:
                raise SystemExit(1) from None
            worked = False
        if args.once:
            return
        if not worked:
            time.sleep(5)


if __name__ == "__main__":
    main()
