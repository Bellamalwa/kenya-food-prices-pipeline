"""Consume price events from Kafka and write them to Postgres.

Delivery guarantee: at-least-once. Kafka offsets are committed only
after the Postgres transaction commits. Duplicates are possible on
crash/restart; the INSERT ... ON CONFLICT clause makes replays
idempotent.

Environment variables:
    POSTGRES_HOST     default: localhost
    POSTGRES_PORT     default: 5432
    POSTGRES_DB       required
    POSTGRES_USER     required
    POSTGRES_PASSWORD required
    KAFKA_BROKER      default: localhost:9092
    SINK_BATCH_SIZE     rows to buffer before flushing; default: 50
    SINK_BATCH_TIMEOUT  seconds before a partial buffer is flushed; default: 5
"""
import json
import os
import signal
import sys
import time

import psycopg2
from kafka import KafkaConsumer
from kafka.serializer import Deserializer
from dotenv import load_dotenv

load_dotenv()

TOPIC = "food-prices"
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "localhost:9092")
SINK_BATCH_SIZE = int(os.getenv("SINK_BATCH_SIZE", "50"))
SINK_BATCH_TIMEOUT_SECONDS = int(os.getenv("SINK_BATCH_TIMEOUT", "5"))

DSN = (
    f"host={os.getenv('POSTGRES_HOST', 'localhost')} "
    f"port={os.getenv('POSTGRES_PORT', '5432')} "
    f"dbname={os.getenv('POSTGRES_DB')} "
    f"user={os.getenv('POSTGRES_USER')} "
    f"password={os.getenv('POSTGRES_PASSWORD')}"
)

INSERT_SQL = """
INSERT INTO streamed_prices (commodity, price, event_time)
VALUES (%s, %s, %s)
ON CONFLICT (commodity, event_time) DO NOTHING;
"""


class JSONDeserializer(Deserializer):
    def deserialize(self, topic, data):
        return json.loads(data.decode("utf-8"))


def connect_db():
    conn = psycopg2.connect(DSN)
    conn.autocommit = False
    return conn


def main() -> None:
    consumer = KafkaConsumer(
        TOPIC,
        bootstrap_servers=[KAFKA_BROKER],
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        group_id="price-sink",
        value_deserializer=JSONDeserializer(),
    )

    print(f"Sinking '{TOPIC}' to Postgres. Ctrl+C to stop.")
    conn = connect_db()
    cur = conn.cursor()

    buffer = []
    last_flush = time.time()
    inserted = 0

    def flush():
        nonlocal buffer, last_flush, inserted
        if not buffer:
            return
        try:
            cur.executemany(INSERT_SQL, buffer)
            conn.commit()
            inserted += len(buffer)
            print(f"Flushed {len(buffer)} rows (total {inserted}).")
            buffer = []
            last_flush = time.time()
        except Exception:
            conn.rollback()
            raise

    def shutdown(sig, frame):
        print("\nShutting down: flushing buffer and closing.")
        flush()
        cur.close()
        conn.close()
        consumer.close()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        for message in consumer:
            event = message.value
            buffer.append(
                (event["commodity"], event["price"], event["timestamp"])
            )
            if len(buffer) >= SINK_BATCH_SIZE or (
                time.time() - last_flush
            ) >= SINK_BATCH_TIMEOUT_SECONDS:
                flush()
                consumer.commit()
            
    finally:
        flush()
        consumer.commit()
        cur.close()
        conn.close()
        consumer.close()


if __name__ == "__main__":
    main()