#!/usr/bin/env bash
# Runs the crash test against a real Kafka. Uses the one on port 9092, or starts one with Docker.
set -uo pipefail
cd "$(dirname "$0")"
PY=backend/.venv/bin/python
[ -x "$PY" ] || { echo "The backend isn't set up here. Run: cd backend && python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt"; exit 1; }
up() { "$PY" -c 'import socket; socket.create_connection(("localhost", 9092), 2)' 2>/dev/null; }

KAFKA_PID=""; DOCKER=0; TMP=$(mktemp -d)
cleanup() {
  [ -n "$KAFKA_PID" ] && { kill "$KAFKA_PID" 2>/dev/null; wait "$KAFKA_PID" 2>/dev/null; }
  [ $DOCKER = 1 ] && docker compose -f "$HERE/docker-compose.yml" down >/dev/null 2>&1
  rm -rf "$TMP"
}
HERE=$(pwd); trap cleanup EXIT

if up; then
  echo "Using the Kafka that is already running."
elif command -v kafka-server-start >/dev/null && command -v kafka-storage >/dev/null; then
  echo "Starting a temporary Kafka..."
  cat > "$TMP/kafka.properties" <<EOF
process.roles=broker,controller
node.id=1
controller.quorum.voters=1@127.0.0.1:9093
listeners=PLAINTEXT://127.0.0.1:9092,CONTROLLER://127.0.0.1:9093
advertised.listeners=PLAINTEXT://127.0.0.1:9092
controller.listener.names=CONTROLLER
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
log.dirs=$TMP/data
offsets.topic.replication.factor=1
transaction.state.log.replication.factor=1
transaction.state.log.min.isr=1
EOF
  export LOG_DIR="$TMP/logs"
  { kafka-storage format -t "$(kafka-storage random-uuid 2>/dev/null | tail -1)" -c "$TMP/kafka.properties" &&
    exec kafka-server-start "$TMP/kafka.properties"; } > "$TMP/kafka.log" 2>&1 &
  KAFKA_PID=$!
elif docker info >/dev/null 2>&1; then
  echo "Starting Kafka with Docker (the first time downloads it)..."
  DOCKER=1; docker compose up -d || exit 1
else
  echo "Kafka is missing. Run: brew install kafka"; exit 1
fi

echo "Waiting for Kafka to answer..."
cd backend; PY=.venv/bin/python
"$PY" - <<'PYTHON' || { echo "Kafka didn't answer within a minute. Its last lines:"; tail -15 "$TMP/kafka.log" 2>/dev/null; exit 1; }
import asyncio, logging, sys
from aiokafka.admin import AIOKafkaAdminClient
logging.disable(logging.CRITICAL)
async def main():
    for _ in range(60):
        a = AIOKafkaAdminClient(bootstrap_servers="localhost:9092")
        try:
            await a.start()
            print("Kafka is ready.")
            return 0
        except Exception:
            await asyncio.sleep(1)
        finally:
            await a.close()
    return 1
sys.exit(asyncio.run(main()))
PYTHON

# Its own empty database, never the live one, whatever .env says
DATABASE_URL="sqlite:///$TMP/crash.db" KAFKA_SERVERS=localhost:9092 KAFKA_USERNAME= "$PY" crash.py "${1:-2000}" 2>&1 | grep -v "^Topic\|^Unable"
RESULT=${PIPESTATUS[0]}
[ "$RESULT" = 0 ] && echo "PASSED: nothing was lost and every group is right." || echo "FAILED"
exit "$RESULT"
