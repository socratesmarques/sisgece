"""Read-only backlog probe. Never consume the queue or contact providers."""
import argparse
import os

import psycopg

PUSH = """
SELECT EXISTS (
    SELECT FROM push_avisos WHERE estado='pending'
    AND proxima_tentativa < now() - interval '10 minutes'
)
"""
WHATSAPP = """
SELECT EXISTS (
    SELECT FROM notificacoes WHERE provedor=%s AND (
        (estado='pending' AND proxima_tentativa < now() - interval '10 minutes')
        OR (estado='processing' AND reserva_ate < now() - interval '10 minutes')
    )
)
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("channel", choices=["push", "whatsapp"])
    channel = parser.parse_args().channel
    try:
        with psycopg.connect(connect_timeout=3) as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL statement_timeout = '3s'")
            if channel == "push":
                delayed = conn.execute(PUSH).fetchone()[0]
            else:
                provider = os.getenv("NOTIFICATIONS_PROVIDER", "mock")
                delayed = conn.execute(WHATSAPP, (provider,)).fetchone()[0]
    except psycopg.Error:
        print(channel, "database_unavailable")
        return 1
    print(channel, "queue_delayed" if delayed else "queue_ok")
    return int(delayed)


if __name__ == "__main__":
    raise SystemExit(main())
