"""Moves reports through Kafka and links them. Run on its own with: python -m app.worker

A report and its outbox row are saved together. The relay sends outbox rows to Kafka, and a consumer links each report.
Either side can crash at any moment: a message may then arrive twice, and linking the same report twice changes nothing."""
import asyncio
import json
import logging
import ssl
import time

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import KafkaError, TopicAlreadyExistsError
from sqlalchemy import delete, insert, select, update

from . import db, linking
from .settings import KAFKA_CA, KAFKA_PASSWORD, KAFKA_SERVERS, KAFKA_USERNAME, WORKER_NAME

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


def _requeue(after: float = 20, until: float = 3600) -> int:
    """A safety check that trusts only the database: a report that still isn't linked goes back in the queue."""
    waiting = select(db.outbox.c.report_id).where(db.outbox.c.sent.is_(False))
    now = time.time()
    with db.transaction() as c:
        ids = c.execute(select(db.reports.c.id).where(db.reports.c.campaign.is_(None), db.reports.c.created < now - after,
                                                      db.reports.c.created > now - until, db.reports.c.id.not_in(waiting)).limit(500)).scalars().all()
        if ids:
            c.execute(insert(db.outbox), [{"report_id": i, "sent": False} for i in ids])
    return len(ids)


async def relay(every: float) -> None:
    checked = time.monotonic()
    async with AIOKafkaProducer(**_connection(), acks="all") as producer:
        while True:
            rows = await asyncio.to_thread(_waiting, 200)
            if rows:
                await asyncio.gather(*[await producer.send(TOPIC, json.dumps({"report": r.report_id}).encode(), key=r.report_id.encode()) for r in rows])
                await asyncio.to_thread(_mark_sent, [r.id for r in rows])
                continue
            if time.monotonic() - checked > 30:
                checked = time.monotonic()
                if n := await asyncio.to_thread(_requeue):
                    log.warning("%s reports weren't linked in time and were queued again", n)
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
    async with AIOKafkaConsumer(TOPIC, **_connection(), group_id="linker", group_instance_id=WORKER_NAME, enable_auto_commit=False, auto_offset_reset="earliest") as consumer, AIOKafkaProducer(**_connection()) as producer:
        async for message in consumer:
            await _handle(message.value, producer)
            await consumer.commit()  # only after the work is saved


async def make_topics() -> None:
    """Some Kafka servers don't create topics by themselves. Four partitions let up to four workers share the work."""
    admin = AIOKafkaAdminClient(**_connection())
    try:
        await admin.start()
        for name, parts in ((TOPIC, 4), (FAILED, 1)):
            try:
                await admin.create_topics([NewTopic(name, num_partitions=parts, replication_factor=-1 if KAFKA_USERNAME else 1)])
            except TopicAlreadyExistsError:
                pass
    finally:
        await admin.close()


async def run(every: float = 0.3) -> None:
    async def forever(job):
        while True:
            try:
                await job()
            except (KafkaError, OSError) as e:
                log.warning("Kafka isn't reachable (%s). Trying again.", type(e).__name__)
                await asyncio.sleep(2)

    while True:
        try:
            await make_topics()
            break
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
