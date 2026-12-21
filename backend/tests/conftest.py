import os
import tempfile

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")
os.environ.update(GROQ_API_KEY="", KAFKA_SERVERS="", LOOKUPS="1")

import pytest  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app import db  # noqa: E402


@pytest.fixture(autouse=True)
def fresh():
    db.create()
    with db.transaction() as c:
        for table in reversed(db.meta.sorted_tables):
            c.execute(delete(table))
