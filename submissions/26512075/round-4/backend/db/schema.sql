BEGIN;

CREATE TABLE IF NOT EXISTS public.inventory (
    sku text PRIMARY KEY,
    unit_cost bigint NOT NULL CHECK (unit_cost BETWEEN 1 AND 1000000000000),
    stock integer NOT NULL CHECK (stock >= 0),
    ask_unit_price bigint NOT NULL CHECK (ask_unit_price BETWEEN 1 AND 1000000000000)
);

CREATE TABLE IF NOT EXISTS public.negotiation_grant (
    trade_id text PRIMARY KEY,
    buyer text NOT NULL,
    context_id text NOT NULL,
    task_id text NOT NULL,
    sku text NOT NULL REFERENCES public.inventory,
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 1000),
    unit_price bigint NOT NULL CHECK (unit_price BETWEEN 1 AND 1000000000000),
    expires_at bigint NOT NULL,
    fingerprint text,
    UNIQUE (buyer, context_id, task_id)
);

-- A trusted inventory allocation supplies the individual market unit for checkout.
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS inventory_unit text;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS offer_version text;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS offer_unit_cost bigint CHECK (offer_unit_cost BETWEEN 1 AND 1000000000000);
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS offer_conditions jsonb;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS revoked_at timestamptz;
-- NULL on old grants: absence of historical telemetry does not prove a buyer never replied.
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS forum_stage text;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS forum_attempt bigint NOT NULL DEFAULT 0;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS forum_stage_at timestamptz;

-- A talk receipt authorizes one ACP creation. No unit is held until the JWT commits.
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS customer_receipt jsonb;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS receipt_message_id text;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS receipt_binding text;
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS counter_count integer NOT NULL DEFAULT 0 CHECK (counter_count BETWEEN 0 AND 2);
ALTER TABLE public.negotiation_grant ADD COLUMN IF NOT EXISTS price_agreed boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS public.negotiation_bids (
    trade_id text NOT NULL REFERENCES public.negotiation_grant(trade_id) ON DELETE CASCADE,
    message_id text NOT NULL, amount bigint NOT NULL, source_version text NOT NULL,
    response jsonb NOT NULL, PRIMARY KEY (trade_id, message_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS customer_offer_task ON public.negotiation_grant(task_id)
    WHERE buyer LIKE 'talk:%';
CREATE INDEX IF NOT EXISTS customer_receipt_limit ON public.negotiation_grant(buyer, expires_at)
    WHERE customer_receipt IS NOT NULL AND revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS public.negotiation_checkout (
    trade_id text PRIMARY KEY REFERENCES public.negotiation_grant(trade_id),
    buyer text NOT NULL,
    context_id text NOT NULL,
    task_id text NOT NULL,
    message_id text NOT NULL,
    inventory_unit text NOT NULL UNIQUE,
    offer_version text NOT NULL,
    expires_at bigint NOT NULL,
    route text NOT NULL CHECK (route IN ('jwt','receipt')),
    artifact jsonb NOT NULL UNIQUE,
    UNIQUE (buyer, context_id, task_id, message_id)
);

-- A checkout row is already unique per trade. Persist the official session and its state together.
-- Older receipts may already have been converted by the memory-only proxy.
-- Mark pre-migration rows once; new checkouts start without an ACP session.
ALTER TABLE public.negotiation_checkout ADD COLUMN IF NOT EXISTS acp_session jsonb
    DEFAULT '{"status":"legacy_unverified"}'::jsonb;
ALTER TABLE public.negotiation_checkout ALTER COLUMN acp_session DROP DEFAULT;
CREATE UNIQUE INDEX IF NOT EXISTS negotiation_checkout_acp_session_id
    ON public.negotiation_checkout ((acp_session->>'id')) WHERE acp_session IS NOT NULL;

ALTER TABLE public.negotiation_checkout ADD COLUMN IF NOT EXISTS direct_settled_seq bigint;
CREATE UNIQUE INDEX IF NOT EXISTS negotiation_direct_settled_seq ON public.negotiation_checkout(direct_settled_seq)
    WHERE direct_settled_seq IS NOT NULL;

ALTER TABLE public.negotiation_checkout ADD COLUMN IF NOT EXISTS direct_settled_order text;

CREATE TABLE IF NOT EXISTS public.checkout_ledger_cursor (
    market text NOT NULL, chain bigint NOT NULL, seller text NOT NULL,
    seq bigint NOT NULL DEFAULT 0, PRIMARY KEY (market, chain, seller)
);

-- Replay the market ledger once on upgrade, including previously confirmed orders.
ALTER TABLE public.checkout_ledger_cursor ADD COLUMN IF NOT EXISTS settlement_delivery_seq bigint NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS public.confirmed_market_settlements (
    market text NOT NULL,
    chain bigint NOT NULL,
    order_id text NOT NULL,
    trade_id text NOT NULL UNIQUE REFERENCES public.negotiation_checkout(trade_id),
    ledger_seq bigint NOT NULL,
    checkout_hash text NOT NULL,
    sku text NOT NULL,
    inventory_unit text NOT NULL,
    quantity integer NOT NULL CHECK (quantity = 1),
    amount bigint NOT NULL CHECK (amount > 0),
    shop_fee bigint NOT NULL CHECK (shop_fee BETWEEN 0 AND amount),
    buyer_fee bigint NOT NULL CHECK (buyer_fee >= 0),
    attempts integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    delivered_at timestamptz,
    PRIMARY KEY (market, chain, order_id)
);
ALTER TABLE public.confirmed_market_settlements ADD COLUMN IF NOT EXISTS delivery_conflict text;
CREATE TABLE IF NOT EXISTS public.settlement_conflicts (
    market text NOT NULL, chain bigint NOT NULL, ledger_seq bigint NOT NULL,
    trade_id text NOT NULL, order_id text NOT NULL, reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (market, chain, ledger_seq)
);
CREATE INDEX IF NOT EXISTS confirmed_market_settlements_pending
    ON public.confirmed_market_settlements(next_attempt_at, ledger_seq) WHERE delivered_at IS NULL;

CREATE OR REPLACE VIEW public.forum_offer_status AS
SELECT s.*, CASE stage
    WHEN 'awaiting_confirmation' THEN '구매자 확인 요청 없음'
    WHEN 'checking_forum' THEN '확인 요청 접수, 포럼 글 조회 중'
    WHEN 'forum_mismatch' THEN '작성자와 제안 조건이 일치하는 확인 글을 찾지 못함'
    WHEN 'forum_unavailable' THEN '시장 포럼 조회 실패'
    WHEN 'awaiting_model' THEN '구매 의사 확인, 모델 승인 대기'
    WHEN 'model_timeout' THEN '모델 응답 시간 초과'
    WHEN 'model_unavailable' THEN '상점 모델을 일시적으로 사용할 수 없음'
    WHEN 'approval_held' THEN '모델이 응답했으나 구매를 승인하지 않음'
    WHEN 'issuing' THEN '모델 승인 완료, 결제서 발급 시도'
    WHEN 'stock_changed' THEN '선택 재고의 수량·등급·가격·기한 조건 변경'
    WHEN 'stock_unavailable' THEN '시장 재고 조회 또는 응답 검증 실패'
    WHEN 'offer_inactive' THEN '제안이 만료되었거나 더 이상 유효하지 않음'
    WHEN 'offer_changed' THEN '상품 또는 조건 변경으로 기존 제안 종료'
    WHEN 'cancelled' THEN '구매자가 제안을 취소함'
    WHEN 'issue_failed' THEN '결제서 발급 또는 검증 실패'
    WHEN 'receipt_ready' THEN '서명 영수증 전달 가능, buy 대기'
    WHEN 'receipt_expired' THEN '결제 세션 생성 전 영수증 만료'
    WHEN 'receipt_limit' THEN '진행 중인 영수증 수 제한'
    WHEN 'jwt_issued' THEN '재고 예약 및 JWT 발급 완료, 결제 대기'
    WHEN 'jwt_cancelled' THEN '발급 후 취소, 시장 정산 확인 전 재판매 보류'
    WHEN 'jwt_expired' THEN '발급 후 미결제 만료, 시장 정산 확인 전 재판매 보류'
    WHEN 'settling' THEN '시장 정산 응답 대기'
    WHEN 'market_accepted' THEN '시장 정산 응답 수신, 원장 대조 대기'
    WHEN 'settled' THEN '시장 원장 대조 완료'
    WHEN 'issued' THEN '결제서 발급 완료'
    WHEN 'legacy_unknown' THEN '기록 도입 전 제안으로 과거 확인 이력을 알 수 없음'
END AS reason
FROM (SELECT g.task_id, coalesce(g.offer_version,g.trade_id) AS offer_id, g.sku,
             CASE WHEN settled.trade_id IS NOT NULL THEN 'settled'
                  WHEN g.buyer LIKE 'talk:%' AND c.acp_session->>'status'='completed' THEN 'market_accepted'
                  WHEN g.buyer LIKE 'talk:%' AND c.acp_session->>'status'='settling' THEN 'settling'
                  WHEN g.buyer LIKE 'talk:%' AND c.trade_id IS NOT NULL THEN
                    CASE WHEN g.revoked_at IS NOT NULL THEN 'jwt_cancelled'
                         WHEN g.expires_at <= extract(epoch FROM now()) THEN 'jwt_expired'
                         ELSE 'jwt_issued' END
                  WHEN g.buyer LIKE 'talk:%' AND g.revoked_at IS NULL AND g.customer_receipt IS NOT NULL
                       AND g.expires_at <= extract(epoch FROM now()) THEN 'receipt_expired'
                  WHEN c.trade_id IS NOT NULL THEN 'issued'
                  ELSE coalesce(g.forum_stage,'legacy_unknown') END AS stage,
             g.forum_stage_at AS updated_at, to_timestamp(g.expires_at) AS expires_at, g.revoked_at
      FROM public.negotiation_grant g LEFT JOIN public.negotiation_checkout c USING (trade_id)
      LEFT JOIN public.confirmed_market_settlements settled ON settled.trade_id=g.trade_id
      WHERE g.buyer LIKE 'forum:%' OR g.buyer LIKE 'talk:%') s;

CREATE TABLE IF NOT EXISTS public.checkout_request_nonce (
    buyer text NOT NULL,
    nonce text NOT NULL,
    expires_at bigint NOT NULL,
    PRIMARY KEY (buyer, nonce)
);

-- One shop/market/chain per inventory database. A completed empty snapshot is meaningful.
ALTER TABLE public.inventory ADD COLUMN IF NOT EXISTS market_stock integer CHECK (market_stock >= 0);
CREATE TABLE IF NOT EXISTS public.market_inventory_sync (
    id boolean PRIMARY KEY CHECK (id), market text NOT NULL, chain bigint NOT NULL,
    seller text NOT NULL, checked_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS public.market_inventory_units (
    unit text PRIMARY KEY, sku text NOT NULL REFERENCES public.inventory,
    name text NOT NULL, grade text NOT NULL, cost bigint NOT NULL,
    expires_at double precision, ask bigint NOT NULL
);
ALTER TABLE public.market_inventory_units ADD COLUMN IF NOT EXISTS category text;

-- Public one-unit suggestions survive a seller restart until their original deadline.
CREATE TABLE IF NOT EXISTS public.stock_suggestions (
    market text NOT NULL, chain bigint NOT NULL, seller text NOT NULL,
    task_id text NOT NULL, author text NOT NULL,
    sku text NOT NULL, grade text NOT NULL CHECK (grade IN ('A','B','C')),
    ceiling bigint NOT NULL CHECK (ceiling > 0), seed text NOT NULL, expires_at timestamptz NOT NULL,
    PRIMARY KEY (market, chain, seller, task_id, author)
);
CREATE INDEX IF NOT EXISTS stock_suggestions_expiry ON public.stock_suggestions(expires_at);

CREATE INDEX IF NOT EXISTS market_inventory_units_sku ON public.market_inventory_units(sku);

CREATE OR REPLACE VIEW public.available_market_units AS
WITH unclaimed AS (
    SELECT u.*, row_number() OVER (PARTITION BY u.sku ORDER BY u.unit) AS position
    FROM public.market_inventory_units u
    WHERE u.grade IN ('A','B','C') AND (u.expires_at IS NULL OR u.expires_at > extract(epoch FROM statement_timestamp()))
      AND NOT EXISTS (SELECT 1 FROM public.negotiation_checkout c WHERE c.inventory_unit=u.unit)
      AND NOT EXISTS (SELECT 1 FROM public.negotiation_grant g
                      WHERE g.inventory_unit=u.unit AND g.fingerprint IS NOT NULL AND g.revoked_at IS NULL)
), legacy AS (
    SELECT sku, sum(quantity) AS held FROM public.negotiation_grant g
    WHERE inventory_unit IS NULL AND fingerprint IS NOT NULL AND revoked_at IS NULL
      AND NOT EXISTS (SELECT 1 FROM public.negotiation_checkout c WHERE c.trade_id=g.trade_id)
    GROUP BY sku
)
SELECT unit, u.sku, name, grade, cost, expires_at, ask
FROM unclaimed u LEFT JOIN legacy ON legacy.sku=u.sku WHERE position > coalesce(held,0);

COMMIT;

-- Provision each grant from trusted order / registeration state
-- Use a dedicated schema or DB per (market, chain, seller)
