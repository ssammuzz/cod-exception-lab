-- Details and messages have no reference to orders: they can arrive before the first event, and
-- rejecting them would lose them.
CREATE TABLE details (
    order_id       text PRIMARY KEY,
    product        text NOT NULL,
    variant        text NOT NULL,
    quantity       integer NOT NULL CHECK (quantity > 0),
    address        text NOT NULL,
    delivery_date  date NOT NULL,
    -- When the store changed them, not when they arrived.
    updated_at     timestamptz NOT NULL
);

CREATE TABLE messages (
    source       text NOT NULL,
    message_id   text NOT NULL,
    order_id     text NOT NULL,
    author       text NOT NULL,
    sent_at      timestamptz NOT NULL,
    text         text NOT NULL,
    received_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source, message_id)
);

CREATE INDEX messages_by_order ON messages (order_id, sent_at);

CREATE TABLE reviews (
    review_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id       text NOT NULL REFERENCES orders,
    -- What the review looked at. If the order changes, so does this.
    fingerprint    text NOT NULL,
    needs_review   boolean NOT NULL,
    reasons        text[] NOT NULL,
    summary        text NOT NULL,
    model_use      text NOT NULL,
    model          text NOT NULL,
    input_tokens   integer NOT NULL,
    output_tokens  integer NOT NULL,
    seconds        real NOT NULL,
    errors         text[] NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX reviews_by_order ON reviews (order_id, review_id);
CREATE INDEX reviews_by_time ON reviews (created_at);
-- Two people who ask at once get the same review. A failed one can be repeated.
CREATE UNIQUE INDEX one_review_for_each_state ON reviews (order_id, fingerprint)
    WHERE model_use NOT IN ('failed', 'over_limit');

CREATE TABLE decisions (
    decision_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    review_id    bigint NOT NULL REFERENCES reviews,
    decision     text NOT NULL,
    note         text NOT NULL,
    decided_by   text NOT NULL,
    decided_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
    entry_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at        timestamptz NOT NULL DEFAULT now(),
    actor     text NOT NULL,
    action    text NOT NULL,
    order_id  text NOT NULL,
    result    text NOT NULL
);

-- What happened cannot be rewritten, not even by a mistake in the code.
CREATE FUNCTION refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% only accepts new rows', TG_TABLE_NAME;
END $$;

CREATE TRIGGER events_are_final BEFORE UPDATE OR DELETE ON events
    FOR EACH ROW EXECUTE FUNCTION refuse_change();
CREATE TRIGGER messages_are_final BEFORE UPDATE OR DELETE ON messages
    FOR EACH ROW EXECUTE FUNCTION refuse_change();
CREATE TRIGGER decisions_are_final BEFORE UPDATE OR DELETE ON decisions
    FOR EACH ROW EXECUTE FUNCTION refuse_change();
CREATE TRIGGER audit_is_final BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION refuse_change();
