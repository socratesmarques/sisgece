"""Coortes pela data de cadastro em Fortaleza, sempre na situação atual."""
import csv
from datetime import datetime, timedelta
from io import StringIO
from zoneinfo import ZoneInfo

from flask import Response, abort, request


EXIT = "lower(tipo) IN ('saida','saída')"
ENTRY = "lower(tipo)='entrada'"
STAGES = {
    "aguardando": EXIT,
    "aguardando recepção": ENTRY,
    "recepção confirmada": EXIT,
    "entrada concluída": ENTRY,
    "saída concluída": EXIT,
}


def approved(*steps):
    return "status='APROVADA' AND (" + " OR ".join(
        f"({STAGES[step]} AND etapa='{step}')" for step in steps
    ) + ")"


METRICS = {
    "recebidas": "TRUE",
    "pendentes": f"status IN ('PENDENTE','RECEBIDA') AND ({ENTRY} OR {EXIT})",
    "aprovadas": "status='APROVADA'",
    "reprovadas": "status='REPROVADA'",
    "concluidas": approved("entrada concluída", "saída concluída"),
    "recepcao": approved("aguardando", "aguardando recepção"),
    "portaria": approved("recepção confirmada"),
}


def scope():
    period = request.args.get("dias", "")
    if period not in ("", "1", "7", "30", "90"):
        abort(400, "Período inválido.")
    if not period:
        return "", ()
    today = datetime.now(ZoneInfo("America/Fortaleza")).replace(hour=0, minute=0, second=0, microsecond=0)
    return " AND criado_em >= %s AND criado_em < %s", (
        today - timedelta(days=int(period) - 1), today + timedelta(days=1),
    )


def list_filter():
    period, args = scope()
    metric = request.args.get("indicador") or "recebidas"
    if metric not in METRICS:
        abort(400, "Indicador inválido.")
    return period + " AND (" + METRICS[metric] + ")", args


def register(app, query, staff):
    counts = ", ".join(f"count(*) FILTER (WHERE {condition}) AS {name}"
                       for name, condition in METRICS.items())

    @app.get("/api/indicadores")
    @staff("coordenação", "superusuário")
    def dashboard():
        period, args = scope()
        summary = query(f"""SELECT {counts},
            round(avg(extract(epoch FROM analisado_em - criado_em)/60)
                FILTER (WHERE status IN ('APROVADA','REPROVADA') AND analisado_em>=criado_em),1)
                ::float AS media_min,
            round(max(extract(epoch FROM now() - criado_em)/60)
                FILTER (WHERE {METRICS['pendentes']}),1)::float AS espera_max_min
            FROM solicitacoes WHERE excluida_em IS NULL""" + period, args).fetchone()
        if request.args.get("formato") != "csv":
            return summary
        output = StringIO()
        writer = csv.writer(output, delimiter=";")
        writer.writerow(["gerado_em", "dias", *summary])
        writer.writerow([datetime.now(ZoneInfo("America/Fortaleza")).isoformat(),
                         request.args.get("dias") or "todos", *summary.values()])
        return Response(output.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=sisgese-indicadores.csv"})
