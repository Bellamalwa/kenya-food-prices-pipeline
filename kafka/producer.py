"""Emit realistic Kenyan food price events to Kafka.

Environment variables:
    BATCH_SIZE   number of events to send before exiting; 0 = run forever
                 (default: 0)
    KAFKA_BROKER broker address (default: localhost:9092)
"""
import json
import os
import random
import time
from datetime import datetime, timezone

from kafka import KafkaProducer
from kafka.errors import KafkaError
from kafka.serializer import Serializer

TOPIC = "food-prices"
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "0"))
KAFKA_BROKER = os.getenv("KAFKA_BROKER", "localhost:9092")
SEND_INTERVAL_SECONDS = 0.5

# Price ranges in KES, grounded in clean_food_prices
# (min / avg / max from the batch pipeline's WFP data).
PRICE_RANGES = {
    "maize": (25.0, 120.0),
    "rice": (73.33, 220.0),
    "sugar": (80.0, 250.0),
}


def build_event() -> dict:
    commodity = random.choice(list(PRICE_RANGES.keys()))
    low, high = PRICE_RANGES[commodity]
    return {
        "commodity": commodity,
        "price": round(random.uniform(low, high), 2),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def validate(event: dict) -> None:
    if event["commodity"] not in PRICE_RANGES:
        raise ValueError(f"unknown commodity: {event['commodity']}")
    if not (event["price"] > 0):
        raise ValueError(f"non-positive price: {event['price']}")
    if not event["timestamp"]:
        raise ValueError("missing timestamp")

class JSONSerializer(Serializer):
    def serialize(self, topic, value):
        return json.dumps(value).encode("utf-8")
    
def main() -> None:
    producer = KafkaProducer(
        bootstrap_servers=[KAFKA_BROKER],
        value_serializer=JSONSerializer(),
        acks="all",  # wait for full replication ack before considering a send done
    )

    label = "forever" if BATCH_SIZE == 0 else str(BATCH_SIZE)
    print(f"Producing {label} event(s) to '{TOPIC}' at {KAFKA_BROKER}.")

    sent = 0
    try:
        while BATCH_SIZE == 0 or sent < BATCH_SIZE:
            event = build_event()
            validate(event)

            future = producer.send(TOPIC, event)
            try:
                future.get(timeout=5)  # surface broker errors instead of buffering silently
            except KafkaError as err:
                print(f"Send failed, skipping: {err}")
                continue

            sent += 1
            print(f"Sent {sent}{'/' + str(BATCH_SIZE) if BATCH_SIZE else ''}: {event}")
            time.sleep(SEND_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print("\nInterrupted.")
    finally:
        producer.flush(timeout=10)
        producer.close()
        print(f"Producer closed after {sent} event(s).")


if __name__ == "__main__":
    main()