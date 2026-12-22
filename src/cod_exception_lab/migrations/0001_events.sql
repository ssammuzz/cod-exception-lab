CREATE TABLE IF NOT EXISTS orders (
    order_id    text PRIMARY KEY,
    status      text NOT NULL,
    -- When the event that set the status happened, not when it arrived.
    updated_at  timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    source            text NOT NULL,
    event_id          text NOT NULL,
    order_id          text NOT NULL REFERENCES orders,
    status            text NOT NULL,
    occurred_at       timestamptz NOT NULL,
    agreed_amount     bigint NOT NULL CHECK (agreed_amount >= 0),
    agreed_currency   text NOT NULL,
    charged_amount    bigint NOT NULL CHECK (charged_amount >= 0),
    charged_currency  text NOT NULL,
    stock             integer NOT NULL CHECK (stock >= 0),
    review            text[] NOT NULL,
    received_at       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source, event_id)
);

CREATE INDEX IF NOT EXISTS events_by_order ON events (order_id, occurred_at);
