import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[1] / ".env")


def _database() -> str:
    url = os.getenv("DATABASE_URL") or f"sqlite:///{Path(__file__).parents[1] / 'jobs.db'}"
    return url.replace("postgres://", "postgresql://", 1).replace("postgresql://", "postgresql+psycopg://", 1)


DATABASE_URL = _database()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
ONLINE = bool(os.getenv("RENDER"))  # Render sets this by itself
SECRET = os.getenv("SECRET", "" if ONLINE else "only-for-your-own-computer").encode()
if not SECRET:
    raise RuntimeError("Set SECRET to a long random value before going online.")

KAFKA_SERVERS = os.getenv("KAFKA_SERVERS", "")  # empty: do the same work without Kafka
KAFKA_USERNAME = os.getenv("KAFKA_USERNAME", "")
KAFKA_PASSWORD = os.getenv("KAFKA_PASSWORD", "")
KAFKA_CA = os.getenv("KAFKA_CA", "")  # the text of the certificate file
WORKER_INSIDE = os.getenv("WORKER_INSIDE", "") == "1"  # run the Kafka worker inside the website's process
LOOKUPS = os.getenv("LOOKUPS", "1") == "1"
# With a fixed name, a restarted worker takes its old place at once. Without one, Kafka first waits 10 seconds for the dead worker.
WORKER_NAME = os.environ.get("WORKER_NAME") or None
