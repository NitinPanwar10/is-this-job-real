"""Moves reports through Kafka and links them. Run on its own with: python -m app.worker

A report and its outbox row are saved together. The relay sends outbox rows to Kafka, and a consumer links each report.
Either side can crash at any moment: a message may then arrive twice, and linking the same report twice changes nothing."""
import asyncio
import json
import logging
import ssl

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.errors import KafkaError
from sqlalchemy import delete, select, update

from . import db, linking
from .settings import KAFKA_CA, KAFKA_PASSWORD, KAFKA_SERVERS, KAFKA_USERNAME

log = logging.getLogger("worker")
TOPIC = "reports"
FAILED = "reports-failed"
nudge = asyncio.Event()  # set when this process just saved a report, so it doesn't have to wait


def _connection() -> dict:
    options = {"bootstrap_servers": KAFKA_SERVERS}
    if KAFKA_USERNAME:
        secure = ssl.create_default_context(cadata=KAFKA_CA.replace("\\n", "\n") or None)
        options |= {"security_protocol": "SASL_SSL", "sasl_mechanism": "SCRAM-SHA-256", "sasl_plain_username": KAFKA_USERNAME, "sasl_plain_password": KAFKA_PASSWORD, "ssl_context": secure}
    return options


def _waiting(n: int) -> list:
    with db.transaction() as c:
        return c.execute(select(db.outbox.c.id, db.outbox.c.report_id).where(db.outbox.c.sent.is_(False)).order_by(db.outbox.c.id).limit(n)).all()


def _mark_sent(ids: list[int]) -> None:
    with db.transaction() as c:
        c.execute(update(db.outbox).where(db.outbox.c.id.in_(ids)).values(sent=True))
        c.execute(delete(db.outbox).where(db.outbox.c.sent.is_(True), db.outbox.c.id < min(ids) - 1000))


async def relay(every: float) -> None:
    async with AIOKafkaProducer(**_connection(), acks="all") as producer:
        while True:
            rows = await asyncio.to_thread(_waiting, 200)
            if rows:
                await asyncio.gather(*[await producer.send(TOPIC, json.dumps({"report": r.report_id}).encode(), key=r.report_id.encode()) for r in rows])
                await asyncio.to_thread(_mark_sent, [r.id for r in rows])
                continue
            nudge.clear()
            try:
                await asyncio.wait_for(nudge.wait(), every)
            except TimeoutError:
                pass


async def _handle(body: bytes, producer) -> None:
    for attempt in range(3):
        try:
            await asyncio.to_thread(linking.link, json.loads(body)["report"])
            return
        except (ValueError, KeyError, TypeError):
            break  # it will never work, so don't retry
        except Exception:
            log.exception("Linking failed, attempt %s", attempt + 1)
            await asyncio.sleep(0.5 * 2**attempt)
    await producer.send_and_wait(FAILED, body)  # set it aside, so one bad message can't block the rest


async def consume() -> None:
    async with AIOKafkaConsumer(TOPIC, **_connection(), group_id="linker", enable_auto_commit=False, auto_offset_reset="earliest") as consumer, AIOKafkaProducer(**_connection()) as producer:
        async for message in consumer:
            await _handle(message.value, producer)
            await consumer.commit()  # only after the work is saved


async def run(every: float = 0.3) -> None:
    async def forever(job):
        while True:
            try:
                await job()
            except (KafkaError, OSError) as e:
                log.warning("Kafka isn't reachable (%s). Trying again.", type(e).__name__)
                await asyncio.sleep(2)

    await asyncio.gather(forever(lambda: relay(every)), forever(consume))


def without_kafka() -> None:
    """The same steps in one process, for a computer or a free host without Kafka."""
    while rows := _waiting(200):
        for r in rows:
            linking.link(r.report_id)
        _mark_sent([r.id for r in rows])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not KAFKA_SERVERS:
        raise SystemExit("Set KAFKA_SERVERS first. Without it, the website links reports by itself.")
    db.create()
    print("Waiting for reports", flush=True)
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
