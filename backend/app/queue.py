"""Publication des tâches asynchrones dans RabbitMQ (consommées par le worker)."""

import json

import pika

from app.config import get_settings


def publish(task: str, **payload) -> None:
    """Publie un message persistant ``{"task": ..., ...}`` dans la file des tâches.

    Une connexion courte par message suffit au volume de l'application et évite
    de partager une connexion pika (non thread-safe) entre les workers uvicorn.
    """
    s = get_settings()
    conn = pika.BlockingConnection(pika.URLParameters(s.amqp_url))
    try:
        channel = conn.channel()
        # Déclaration identique à celle du worker (file durable + file d'erreurs)
        channel.queue_declare(
            queue=s.amqp_queue,
            durable=True,
            arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": f"{s.amqp_queue}.dlq"},
        )
        channel.basic_publish(
            exchange="",
            routing_key=s.amqp_queue,
            body=json.dumps({"task": task, **payload}).encode(),
            properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
        )
    finally:
        conn.close()


def ping() -> None:
    conn = pika.BlockingConnection(pika.URLParameters(get_settings().amqp_url))
    conn.close()
