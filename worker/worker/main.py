"""Worker asynchrone : consomme la file RabbitMQ ``pcb.tasks`` et exécute les tâches."""

import json
import logging
import time

import pika
from prometheus_client import Counter, Histogram, start_http_server
from sqlalchemy import create_engine

from worker import common, tasks

log = logging.getLogger("worker")

TASKS = Counter("pcb_worker_tasks_total", "Tâches traitées", ["task", "result"])
DURATION = Histogram(
    "pcb_worker_task_duration_seconds", "Durée de traitement", ["task"], buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10)
)

HANDLERS_NAMES = ("thumbnail", "report")
for _task in HANDLERS_NAMES:  # séries initialisées à 0 (visibles par increase() dès le 1er échec)
    TASKS.labels(_task, "success")
    TASKS.labels(_task, "error")

HANDLERS = {
    "thumbnail": lambda engine, m: tasks.thumbnail(engine, m["inspection_id"], m["image_key"]),
    "report": lambda engine, m: tasks.report(engine, m["report_id"], m["lot_id"]),
}


def handle(engine, channel, method, body: bytes) -> None:
    try:
        message = json.loads(body)
        task = message["task"]
        handler = HANDLERS[task]
    except (ValueError, KeyError):
        log.error("message invalide rejeté", extra={"fields": {"body": body[:200]}})
        channel.basic_nack(method.delivery_tag, requeue=False)
        return

    start = time.perf_counter()
    try:
        handler(engine, message)
    except Exception:
        TASKS.labels(task, "error").inc()
        log.exception("échec de la tâche", extra={"fields": {"task": task}})
        # Pas de remise en file : évite une boucle infinie sur un message défectueux ;
        # le message part dans la file d'erreurs (dead-letter) pour analyse.
        channel.basic_nack(method.delivery_tag, requeue=False)
        return
    elapsed = time.perf_counter() - start
    DURATION.labels(task).observe(elapsed)
    TASKS.labels(task, "success").inc()
    log.info("tâche terminée", extra={"fields": {"task": task, "duration_ms": round(elapsed * 1000, 1)}})
    channel.basic_ack(method.delivery_tag)


def declare(channel, queue: str) -> None:
    channel.queue_declare(queue=f"{queue}.dlq", durable=True)
    channel.queue_declare(
        queue=queue,
        durable=True,
        arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": f"{queue}.dlq"},
    )


def main() -> None:
    common.setup_logging()
    start_http_server(int(common.env("METRICS_PORT", "9100")))
    engine = create_engine(common.env("DATABASE_URL"), pool_pre_ping=True, pool_size=2)
    queue = common.env("AMQP_QUEUE", "pcb.tasks")
    params = pika.URLParameters(common.env("AMQP_URL"))
    params.heartbeat = 30

    while True:  # reconnexion automatique (redémarrage de RabbitMQ, coupure réseau...)
        try:
            conn = pika.BlockingConnection(params)
            channel = conn.channel()
            declare(channel, queue)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue, lambda ch, m, _p, body: handle(engine, ch, m, body))
            log.info("worker prêt", extra={"fields": {"queue": queue}})
            channel.start_consuming()
        except pika.exceptions.AMQPConnectionError:
            log.warning("connexion RabbitMQ perdue, nouvelle tentative dans 5 s")
            time.sleep(5)


if __name__ == "__main__":
    main()
