-- Streaming sink target for the Kafka pipeline (see kafka/sink_consumer.py).
-- Separate from food_prices because streaming events are a different
-- provenance: they arrive continuously and must be idempotent on replay.

CREATE TABLE IF NOT EXISTS streamed_prices (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    commodity   TEXT           NOT NULL,
    price       NUMERIC(12, 2) NOT NULL,
    event_time  TIMESTAMPTZ    NOT NULL,
    ingested_at TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CONSTRAINT uq_streamed_commodity_time UNIQUE (commodity, event_time)
);

CREATE INDEX IF NOT EXISTS idx_streamed_commodity
    ON streamed_prices (commodity, event_time);