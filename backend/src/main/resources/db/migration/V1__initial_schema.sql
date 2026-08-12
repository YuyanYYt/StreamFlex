CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(32) PRIMARY KEY,
    nickname VARCHAR(80) NOT NULL,
    email VARCHAR(190) NOT NULL,
    password_hash VARCHAR(100) NOT NULL,
    avatar_url TEXT,
    phone VARCHAR(32),
    vip_active BOOLEAN NOT NULL DEFAULT FALSE,
    vip_expire_at DATE,
    admin BOOLEAN NOT NULL DEFAULT FALSE,
    disabled BOOLEAN NOT NULL DEFAULT FALSE,
    version BIGINT NOT NULL DEFAULT 0,
    CONSTRAINT uk_users_email UNIQUE (email)
);

CREATE TABLE IF NOT EXISTS user_favorites (
    user_id VARCHAR(32) NOT NULL,
    media_id VARCHAR(64) NOT NULL,
    CONSTRAINT uk_user_favorites_user_media UNIQUE (user_id, media_id)
);

CREATE TABLE IF NOT EXISTS watch_history (
    user_id VARCHAR(32) NOT NULL,
    media_id VARCHAR(64) NOT NULL,
    progress_seconds DOUBLE PRECISION NOT NULL,
    duration_seconds DOUBLE PRECISION NOT NULL,
    progress_percent DOUBLE PRECISION NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT uk_watch_history_user_media UNIQUE (user_id, media_id)
);

CREATE TABLE IF NOT EXISTS media_items (
    id VARCHAR(64) PRIMARY KEY,
    type VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL,
    subtitle VARCHAR(300) NOT NULL,
    genres_json TEXT,
    release_year INTEGER NOT NULL,
    region VARCHAR(80),
    rating DOUBLE PRECISION NOT NULL,
    duration_text VARCHAR(32),
    quality VARCHAR(40),
    vip_only BOOLEAN NOT NULL DEFAULT FALSE,
    poster_url VARCHAR(1000),
    video_url VARCHAR(1000),
    description_text TEXT,
    tags_json TEXT,
    rank_score DOUBLE PRECISION NOT NULL,
    base_view_count BIGINT NOT NULL,
    published_at VARCHAR(40),
    release_date VARCHAR(20),
    badge VARCHAR(80),
    creator_name VARCHAR(120),
    creator_followers VARCHAR(80),
    status VARCHAR(20) NOT NULL,
    created_at VARCHAR(40),
    updated_at VARCHAR(40)
);

CREATE TABLE IF NOT EXISTS comments (
    id VARCHAR(64) PRIMARY KEY,
    media_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(32) NOT NULL,
    nickname VARCHAR(80) NOT NULL,
    content VARCHAR(2000) NOT NULL,
    base_like_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    status VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS comment_likes (
    id VARCHAR(180) PRIMARY KEY,
    comment_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(32) NOT NULL,
    CONSTRAINT uk_comment_like_comment_user UNIQUE (comment_id, user_id)
);

CREATE TABLE IF NOT EXISTS vip_plans (
    id VARCHAR(40) PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    amount_cents BIGINT NOT NULL,
    currency VARCHAR(8) NOT NULL,
    duration_days INTEGER NOT NULL,
    available_stock INTEGER NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    version BIGINT NOT NULL DEFAULT 0,
    CONSTRAINT ck_vip_plan_stock_nonnegative CHECK (available_stock >= 0)
);

CREATE TABLE IF NOT EXISTS payment_orders (
    id VARCHAR(40) PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    plan_id VARCHAR(40) NOT NULL,
    idempotency_key VARCHAR(100) NOT NULL,
    amount_cents BIGINT NOT NULL,
    currency VARCHAR(8) NOT NULL,
    status VARCHAR(20) NOT NULL,
    provider VARCHAR(32) NOT NULL,
    provider_trade_no VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    paid_at TIMESTAMP WITH TIME ZONE,
    version BIGINT NOT NULL DEFAULT 0,
    CONSTRAINT uk_payment_order_user_idempotency UNIQUE (user_id, idempotency_key),
    CONSTRAINT uk_payment_order_provider_trade UNIQUE (provider_trade_no)
);

CREATE TABLE IF NOT EXISTS payment_events (
    event_id VARCHAR(100) PRIMARY KEY,
    order_id VARCHAR(40) NOT NULL,
    received_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS media_analyses (
    media_id VARCHAR(64) PRIMARY KEY,
    status VARCHAR(20) NOT NULL,
    summary TEXT,
    plot TEXT,
    genres_json TEXT,
    tags_json TEXT,
    characters_json TEXT,
    safety_notes_json TEXT,
    model VARCHAR(100),
    sampling_mode VARCHAR(32),
    sampled_frames INTEGER NOT NULL DEFAULT 0,
    error_message VARCHAR(1000),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    version BIGINT NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_comments_media_created ON comments (media_id, created_at);
CREATE INDEX IF NOT EXISTS idx_payment_orders_status_expires ON payment_orders (status, expires_at);
CREATE INDEX IF NOT EXISTS idx_payment_orders_user_created ON payment_orders (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_watch_history_user_updated ON watch_history (user_id, updated_at);
