"""Consume price events from Kafka and print them (debug monitor)."""
import json
from collections import Counter

from kafka import KafkaConsumer
from kafka.serializer import Deserializer

TOPIC = "food-prices"


class JSONDeserializer(Deserializer):
    def deserialize(self, topic, data):
        return json.loads(data.decode("utf-8"))


def main() -> None:
    consumer = KafkaConsumer(
        TOPIC,
        bootstrap_servers=["localhost:9092"],
        auto_offset_reset="earliest",
        group_id="price-monitor",
        value_deserializer=JSONDeserializer(),
    )

    print(f"Consuming from topic '{TOPIC}'. Press Ctrl+C to stop.")

    counts = Counter()
    try:
        for message in consumer:
            event = message.value
            counts[event["commodity"]] += 1
            print(
                f"Received: {event['commodity']} at KES {event['price']} "
                f"({event['timestamp']})"
            )
    except KeyboardInterrupt:
        print("\nStopping consumer.")
    finally:
        consumer.close()
        print(f"Total received: {sum(counts.values())}")
        for commodity, n in counts.most_common():
            print(f"  {commodity}: {n}")


if __name__ == "__main__":
    main()