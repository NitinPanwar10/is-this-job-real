"""Kills the Kafka workers without warning while reports pour in, then checks that every report was linked correctly.

It needs a running Kafka and uses its own throwaway database unless DATABASE_URL is set:
  python crash.py            2,000 reports
  python crash.py 10000
"""
import os
import random
import signal
import subprocess
import sys
import tempfile
import threading
import time

os.environ.setdefault("KAFKA_SERVERS", "localhost:9092")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/crash.db")
os.environ["GROQ_API_KEY"] = ""

from sqlalchemy import func, insert, select  # noqa: E402

from app import db, linking  # noqa: E402

COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
SCAMMERS = COUNT // 20
WORKERS = 2
db.create()
with db.transaction() as c:
    if c.execute(select(func.count()).select_from(db.reports)).scalar():
        sys.exit("This database already has reports. Use an empty one.")
    people = [c.execute(insert(db.users).values(name=f"p{i}", password="x")).inserted_primary_key[0] for i in range(50)]


def start():
    return subprocess.Popen([sys.executable, "-m", "app.worker"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


workers = [start() for _ in range(WORKERS)]
done = threading.Event()
kills = 0


def chaos():
    global kills
    while not done.wait(random.uniform(1.5, 4)):
        i = random.randrange(WORKERS)
        workers[i].send_signal(signal.SIGKILL)
        workers[i].wait()
        kills += 1
        workers[i] = start()


count = lambda *where: select(func.count()).select_from(db.reports).where(*where)
try:
    threading.Thread(target=chaos, daemon=True).start()
    began = time.time()
    truth = {}
    for i in range(COUNT):
        who = random.randrange(SCAMMERS)
        # Each scammer has one phone number and one address, and every message shows only one or both of them
        both = random.random() < 0.5
        phone, mail = f"352 555 {who:04d}", f"desk{who}@hire-{who}.com"
        shown = f"{phone} and {mail}" if both else random.choice([phone, mail])
        report, _ = linking.save_report(f"Job number {i}, contact {shown}", "", "other", people[i % 50])
        truth[report] = (who, both, shown)
    saved = time.time() - began
    stop = time.time() + 180
    while time.time() < stop:
        with db.transaction() as c:
            left = c.execute(count(db.reports.c.campaign.is_(None))).scalar()
        if not left:
            break
        time.sleep(0.3)
    total = time.time() - began
finally:
    done.set()
    time.sleep(0.1)
    for w in workers:
        w.kill()

with db.transaction() as c:
    rows = c.execute(select(db.reports.c.id, db.reports.c.campaign)).all()
groups = {}
for r in rows:
    groups.setdefault(r.campaign, set()).add(truth[r.id][0])
mixed = sum(len(g) > 1 for g in groups.values())
# A scammer should be one group as soon as any message showed both the number and the address
joined = {who for who, both, _ in truth.values() if both}
expected = sum(1 if who in joined else len({s for w, _, s in truth.values() if w == who}) for who in {w for w, _, _ in truth.values()})
print(f"{COUNT:,} reports, workers killed {kills} times")
print(f"Not linked: {sum(r.campaign is None for r in rows)}. Groups: {len(groups)}, expected {expected}. Groups mixing two scammers: {mixed}")
print(f"Reports saved at {COUNT / saved:,.0f} per second, all linked after {total:.1f} s")
sys.exit(0 if len(rows) == COUNT and len(groups) == expected and not mixed and None not in groups else 1)
