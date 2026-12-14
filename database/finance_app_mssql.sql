/* =====================================================================
   Personal Finance App - SQL Server (T-SQL) schema
   Run in SSMS or sqlcmd. Creates the database, tables, indexes,
   seed data and helper views.
   ===================================================================== */

IF DB_ID(N'FinanceApp') IS NULL
    CREATE DATABASE FinanceApp;
GO
USE FinanceApp;
GO

/* ---------------------------------------------------------------------
   1. CORE
   --------------------------------------------------------------------- */

CREATE TABLE dbo.users (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    name           NVARCHAR(100) NOT NULL,
    email          NVARCHAR(150) NOT NULL,
    password_hash  NVARCHAR(255) NOT NULL,
    base_currency  CHAR(3)       NOT NULL DEFAULT 'IDR',
    created_at     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT UQ_users_email UNIQUE (email)
);

CREATE TABLE dbo.accounts (
    id               INT IDENTITY(1,1) PRIMARY KEY,
    user_id          INT           NOT NULL,
    name             NVARCHAR(100) NOT NULL,
    type             VARCHAR(20)   NOT NULL,          -- cash/bank/savings/ewallet
    currency_code    CHAR(3)       NOT NULL DEFAULT 'IDR',
    opening_balance  DECIMAL(18,2) NOT NULL DEFAULT 0,
    is_active        BIT           NOT NULL DEFAULT 1,
    created_at       DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at       DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_accounts_user FOREIGN KEY (user_id) REFERENCES dbo.users(id),
    CONSTRAINT CK_accounts_type CHECK (type IN ('cash','bank','savings','ewallet','receivable','credit_card','loan')),
    CONSTRAINT UQ_accounts_user_name UNIQUE (user_id, name)
);

/* Income AND expense categories, subcategory through parent_id */
CREATE TABLE dbo.categories (
    id          INT IDENTITY(1,1) PRIMARY KEY,
    user_id     INT           NOT NULL,
    kind        VARCHAR(10)   NOT NULL,               -- income / expense
    parent_id   INT           NULL,                   -- NULL = main category
    name        NVARCHAR(100) NOT NULL,
    group_tag   VARCHAR(10)   NULL,                   -- need / want / saving
    color       VARCHAR(10)   NULL,
    is_active   BIT           NOT NULL DEFAULT 1,
    created_at  DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at  DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_categories_user   FOREIGN KEY (user_id)   REFERENCES dbo.users(id),
    CONSTRAINT FK_categories_parent FOREIGN KEY (parent_id) REFERENCES dbo.categories(id),
    CONSTRAINT CK_categories_kind   CHECK (kind IN ('income','expense')),
    CONSTRAINT CK_categories_group  CHECK (group_tag IS NULL OR group_tag IN ('need','want','saving')),
    CONSTRAINT UQ_categories_name   UNIQUE (user_id, kind, parent_id, name)
);
CREATE INDEX IX_categories_parent ON dbo.categories(parent_id);

/* ---------------------------------------------------------------------
   2. FIXED / RECURRING (monthly, yearly)
   --------------------------------------------------------------------- */

CREATE TABLE dbo.recurring_rules (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    user_id        INT           NOT NULL,
    name           NVARCHAR(100) NOT NULL,
    kind           VARCHAR(10)   NOT NULL,            -- income / expense / transfer
    category_id    INT           NULL,                -- empty for a transfer
    account_id     INT           NOT NULL,
    to_account_id  INT           NULL,                -- transfer only: where the money goes
    amount         DECIMAL(18,2) NOT NULL,
    frequency      VARCHAR(10)   NOT NULL,            -- monthly / yearly
    day_of_month   TINYINT       NOT NULL DEFAULT 1,
    month_of_year  TINYINT       NULL,                -- yearly only
    start_date     DATE          NOT NULL,
    end_date       DATE          NULL,
    next_due_date  DATE          NOT NULL,
    auto_post      BIT           NOT NULL DEFAULT 0,  -- 1 = system posts it, 0 = reminder only
    is_active      BIT           NOT NULL DEFAULT 1,
    created_at     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_rec_user     FOREIGN KEY (user_id)     REFERENCES dbo.users(id),
    CONSTRAINT FK_rec_category FOREIGN KEY (category_id) REFERENCES dbo.categories(id),
    CONSTRAINT FK_rec_account  FOREIGN KEY (account_id)  REFERENCES dbo.accounts(id),
    CONSTRAINT FK_rec_toaccount FOREIGN KEY (to_account_id) REFERENCES dbo.accounts(id),
    CONSTRAINT CK_rec_kind     CHECK (kind IN ('income','expense','transfer')),
    CONSTRAINT CK_rec_freq     CHECK (frequency IN ('monthly','yearly')),
    CONSTRAINT CK_rec_day      CHECK (day_of_month BETWEEN 1 AND 31),
    CONSTRAINT CK_rec_month    CHECK (month_of_year IS NULL OR month_of_year BETWEEN 1 AND 12)
);
CREATE INDEX IX_rec_due ON dbo.recurring_rules(user_id, is_active, next_due_date);

/* ---------------------------------------------------------------------
   3. ASSETS (bought from savings account)
   --------------------------------------------------------------------- */

CREATE TABLE dbo.asset_types (
    id    INT IDENTITY(1,1) PRIMARY KEY,
    name  NVARCHAR(50) NOT NULL,
    CONSTRAINT UQ_asset_types_name UNIQUE (name)
);

CREATE TABLE dbo.assets (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    user_id        INT           NOT NULL,
    asset_type_id  INT           NOT NULL,
    name           NVARCHAR(100) NOT NULL,
    symbol         NVARCHAR(20)  NULL,
    unit           NVARCHAR(20)  NOT NULL DEFAULT 'unit',   -- gram / lot / unit
    currency_code  CHAR(3)       NOT NULL DEFAULT 'IDR',
    note           NVARCHAR(255) NULL,
    is_active      BIT           NOT NULL DEFAULT 1,
    created_at     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_assets_user FOREIGN KEY (user_id)       REFERENCES dbo.users(id),
    CONSTRAINT FK_assets_type FOREIGN KEY (asset_type_id) REFERENCES dbo.asset_types(id)
);

CREATE TABLE dbo.asset_transactions (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    asset_id        INT            NOT NULL,
    type            VARCHAR(10)    NOT NULL,           -- buy / sell / dividend
    quantity        DECIMAL(18,6)  NOT NULL DEFAULT 0,
    price_per_unit  DECIMAL(18,2)  NOT NULL,
    fee             DECIMAL(18,2)  NOT NULL DEFAULT 0,
    trx_date        DATE           NOT NULL,
    account_id      INT            NOT NULL,           -- the savings account used
    note            NVARCHAR(255)  NULL,
    created_at      DATETIME2      NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_atrx_asset   FOREIGN KEY (asset_id)   REFERENCES dbo.assets(id),
    CONSTRAINT FK_atrx_account FOREIGN KEY (account_id) REFERENCES dbo.accounts(id),
    CONSTRAINT CK_atrx_type    CHECK (type IN ('buy','sell','dividend'))
);
CREATE INDEX IX_atrx_asset ON dbo.asset_transactions(asset_id, trx_date);

/* Market price snapshots for profit/loss and net worth */
CREATE TABLE dbo.asset_valuations (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    asset_id        INT           NOT NULL,
    val_date        DATE          NOT NULL,
    price_per_unit  DECIMAL(18,2) NOT NULL,
    CONSTRAINT FK_aval_asset FOREIGN KEY (asset_id) REFERENCES dbo.assets(id),
    CONSTRAINT UQ_aval UNIQUE (asset_id, val_date)
);

/* ---------------------------------------------------------------------
   4. TRANSACTIONS
   type: income / expense / transfer / asset_buy / asset_sell
   - asset_buy and asset_sell reduce/increase the account but are NOT
     counted as expense/income in reports (net worth is unchanged).
   --------------------------------------------------------------------- */

CREATE TABLE dbo.transactions (
    id                 BIGINT IDENTITY(1,1) PRIMARY KEY,
    user_id            INT           NOT NULL,
    account_id         INT           NOT NULL,
    to_account_id      INT           NULL,            -- transfer only
    type               VARCHAR(12)   NOT NULL,
    category_id        INT           NULL,            -- NULL for transfer/asset trades
    amount             DECIMAL(18,2) NOT NULL,
    trx_date           DATE          NOT NULL,
    note               NVARCHAR(255) NULL,
    recurring_rule_id  INT           NULL,
    asset_trx_id       INT           NULL,
    to_amount          DECIMAL(18,2) NULL,            -- cross-currency transfer: amount that ARRIVES
    amount_base        DECIMAL(18,2) NULL,            -- income/expense in the base currency (NULL = same as amount)
    import_hash        CHAR(64)      NULL,            -- duplicate check for Excel import
    is_deleted         BIT           NOT NULL DEFAULT 0,
    created_at         DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at         DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_trx_user      FOREIGN KEY (user_id)           REFERENCES dbo.users(id),
    CONSTRAINT FK_trx_account   FOREIGN KEY (account_id)        REFERENCES dbo.accounts(id),
    CONSTRAINT FK_trx_toaccount FOREIGN KEY (to_account_id)     REFERENCES dbo.accounts(id),
    CONSTRAINT FK_trx_category  FOREIGN KEY (category_id)       REFERENCES dbo.categories(id),
    CONSTRAINT FK_trx_recurring FOREIGN KEY (recurring_rule_id) REFERENCES dbo.recurring_rules(id),
    CONSTRAINT FK_trx_assettrx  FOREIGN KEY (asset_trx_id)      REFERENCES dbo.asset_transactions(id),
    CONSTRAINT CK_trx_type      CHECK (type IN ('income','expense','transfer','asset_buy','asset_sell')),
    CONSTRAINT CK_trx_amount    CHECK (amount > 0),
    CONSTRAINT CK_trx_transfer  CHECK (
        (type = 'transfer' AND to_account_id IS NOT NULL AND to_account_id <> account_id)
        OR (type <> 'transfer' AND to_account_id IS NULL))
);
CREATE INDEX IX_trx_user_date  ON dbo.transactions(user_id, trx_date) INCLUDE (type, category_id, amount, account_id);
CREATE INDEX IX_trx_category   ON dbo.transactions(category_id, trx_date);
CREATE INDEX IX_trx_account    ON dbo.transactions(account_id);
/* the same imported row cannot be inserted twice */
CREATE UNIQUE INDEX UX_trx_import_hash ON dbo.transactions(user_id, import_hash)
    WHERE import_hash IS NOT NULL;

/* ---------------------------------------------------------------------
   5. SALARY + BUDGET (suggestion vs applied amount)
   --------------------------------------------------------------------- */

CREATE TABLE dbo.salary_settings (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    user_id         INT           NOT NULL,
    amount          DECIMAL(18,2) NOT NULL,
    effective_from  DATE          NOT NULL,
    CONSTRAINT FK_salary_user FOREIGN KEY (user_id) REFERENCES dbo.users(id)
);

/* The SUGGESTION: percent of salary per category */
CREATE TABLE dbo.budget_templates (
    id           INT IDENTITY(1,1) PRIMARY KEY,
    user_id      INT          NOT NULL,
    category_id  INT          NOT NULL,
    percent      DECIMAL(5,2) NOT NULL,
    CONSTRAINT FK_bt_user     FOREIGN KEY (user_id)     REFERENCES dbo.users(id),
    CONSTRAINT FK_bt_category FOREIGN KEY (category_id) REFERENCES dbo.categories(id),
    CONSTRAINT CK_bt_percent  CHECK (percent >= 0 AND percent <= 100),
    CONSTRAINT UQ_bt UNIQUE (user_id, category_id)
);

/* The monthly budget. amount NULL = suggestion not applied yet */
CREATE TABLE dbo.budgets (
    id                INT IDENTITY(1,1) PRIMARY KEY,
    user_id           INT           NOT NULL,
    [year]            SMALLINT      NOT NULL,
    [month]           TINYINT       NOT NULL,
    category_id       INT           NOT NULL,
    suggested_amount  DECIMAL(18,2) NOT NULL DEFAULT 0,
    amount            DECIMAL(18,2) NULL,
    created_at        DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at        DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_budgets_user     FOREIGN KEY (user_id)     REFERENCES dbo.users(id),
    CONSTRAINT FK_budgets_category FOREIGN KEY (category_id) REFERENCES dbo.categories(id),
    CONSTRAINT CK_budgets_month    CHECK ([month] BETWEEN 1 AND 12),
    CONSTRAINT UQ_budgets UNIQUE (user_id, [year], [month], category_id)
);

/* Budget alert levels (suggestion #5) */
CREATE TABLE dbo.budget_settings (
    user_id       INT          NOT NULL PRIMARY KEY,
    warn_percent  TINYINT      NOT NULL DEFAULT 80,
    over_percent  TINYINT      NOT NULL DEFAULT 100,
    CONSTRAINT FK_bs_user FOREIGN KEY (user_id) REFERENCES dbo.users(id)
);

/* ---------------------------------------------------------------------
   6. DEBTS / INSTALLMENTS (suggestion #3)
   --------------------------------------------------------------------- */

CREATE TABLE dbo.debts (
    id                 INT IDENTITY(1,1) PRIMARY KEY,
    user_id            INT           NOT NULL,
    name               NVARCHAR(100) NOT NULL,
    type               VARCHAR(15)   NOT NULL,         -- loan/credit_card/installment
    principal          DECIMAL(18,2) NOT NULL,
    interest_rate      DECIMAL(6,3)  NULL,             -- % per year
    monthly_payment    DECIMAL(18,2) NULL,
    tenor_months       SMALLINT      NULL,
    start_date         DATE          NOT NULL,
    end_date           DATE          NULL,
    recurring_rule_id  INT           NULL,             -- link to the fixed monthly installment
    is_active          BIT           NOT NULL DEFAULT 1,
    created_at         DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_debts_user FOREIGN KEY (user_id)           REFERENCES dbo.users(id),
    CONSTRAINT FK_debts_rec  FOREIGN KEY (recurring_rule_id) REFERENCES dbo.recurring_rules(id),
    CONSTRAINT CK_debts_type CHECK (type IN ('loan','credit_card','installment'))
);

CREATE TABLE dbo.debt_payments (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    debt_id         INT           NOT NULL,
    pay_date        DATE          NOT NULL,
    amount          DECIMAL(18,2) NOT NULL,
    principal_part  DECIMAL(18,2) NULL,
    interest_part   DECIMAL(18,2) NULL,
    transaction_id  BIGINT        NULL,
    CONSTRAINT FK_dp_debt FOREIGN KEY (debt_id)        REFERENCES dbo.debts(id),
    CONSTRAINT FK_dp_trx  FOREIGN KEY (transaction_id) REFERENCES dbo.transactions(id)
);

/* ---------------------------------------------------------------------
   6b. CREDIT CARDS (used by the app)
   A card is an account with type = 'credit_card'. Its balance is NEGATIVE while you owe the bank.
   --------------------------------------------------------------------- */

CREATE TABLE dbo.credit_cards (
    id                   INT IDENTITY(1,1) PRIMARY KEY,
    user_id              INT           NOT NULL,
    account_id           INT           NOT NULL,
    credit_limit         DECIMAL(18,2) NOT NULL,
    statement_day        SMALLINT      NOT NULL DEFAULT 25,   -- bank closes the statement
    due_day              SMALLINT      NOT NULL DEFAULT 10,   -- payment must be made by this day
    min_payment_percent  DECIMAL(5,2)  NOT NULL DEFAULT 10,
    created_at           DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_cc_user    FOREIGN KEY (user_id)    REFERENCES dbo.users(id),
    CONSTRAINT FK_cc_account FOREIGN KEY (account_id) REFERENCES dbo.accounts(id),
    CONSTRAINT UQ_cc_account UNIQUE (account_id),
    CONSTRAINT CK_cc_days    CHECK (statement_day BETWEEN 1 AND 31 AND due_day BETWEEN 1 AND 31)
);

/* A card purchase split into monthly installments (split bill) */
CREATE TABLE dbo.card_installments (
    id                  INT IDENTITY(1,1) PRIMARY KEY,
    user_id             INT           NOT NULL,
    card_id             INT           NOT NULL,
    transaction_id      BIGINT        NOT NULL,            -- the purchase that was split
    fee_transaction_id  BIGINT        NULL,                -- expense created for interest + fees
    description         NVARCHAR(255) NULL,
    principal           DECIMAL(18,2) NOT NULL,            -- amount that was split
    interest_percent    DECIMAL(6,3)  NOT NULL DEFAULT 0,  -- flat, per month
    admin_fee           DECIMAL(18,2) NOT NULL DEFAULT 0,
    fee_total           DECIMAL(18,2) NOT NULL DEFAULT 0,  -- all interest + fees of the plan
    months              SMALLINT      NOT NULL,
    start_date          DATE          NOT NULL,            -- day it was converted
    created_at          DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_ci_user   FOREIGN KEY (user_id)            REFERENCES dbo.users(id),
    CONSTRAINT FK_ci_card   FOREIGN KEY (card_id)            REFERENCES dbo.credit_cards(id),
    CONSTRAINT FK_ci_trx    FOREIGN KEY (transaction_id)     REFERENCES dbo.transactions(id),
    CONSTRAINT FK_ci_fee    FOREIGN KEY (fee_transaction_id) REFERENCES dbo.transactions(id),
    CONSTRAINT CK_ci_months CHECK (months BETWEEN 2 AND 60)
);

/* ---------------------------------------------------------------------
   6c. LOANS / DEBTS (used by the app)
   A debt is an account with type = 'loan'. Its balance is NEGATIVE while you owe money.
   --------------------------------------------------------------------- */

CREATE TABLE dbo.loans (
    id               INT IDENTITY(1,1) PRIMARY KEY,
    user_id          INT           NOT NULL,
    account_id       INT           NOT NULL,                -- the debt account (type 'loan')
    lender           NVARCHAR(100) NULL,
    original_amount  DECIMAL(18,2) NOT NULL,                -- total borrowed
    interest_percent DECIMAL(6,3)  NOT NULL DEFAULT 0,      -- per year, information only
    monthly_payment  DECIMAL(18,2) NOT NULL DEFAULT 0,
    due_day          SMALLINT      NOT NULL DEFAULT 1,
    start_date       DATE          NOT NULL,
    term_months      SMALLINT      NULL,
    note             NVARCHAR(255) NULL,
    debt_type        VARCHAR(10)   NOT NULL DEFAULT 'cash',  -- cash = money in an account / asset = bought an asset on credit
    asset_id         INT           NULL,                     -- asset debts: the asset that was bought
    created_at       DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_loans_user    FOREIGN KEY (user_id)    REFERENCES dbo.users(id),
    CONSTRAINT FK_loans_account FOREIGN KEY (account_id) REFERENCES dbo.accounts(id),
    CONSTRAINT UQ_loans_account UNIQUE (account_id),
    CONSTRAINT FK_loans_asset   FOREIGN KEY (asset_id)   REFERENCES dbo.assets(id),
    CONSTRAINT CK_loans_type    CHECK (debt_type IN ('cash','asset')),
    CONSTRAINT CK_loans_due_day CHECK (due_day BETWEEN 1 AND 31)
);

/* One repayment: principal lowers the debt, interest is an expense */
CREATE TABLE dbo.loan_payments (
    id                INT IDENTITY(1,1) PRIMARY KEY,
    user_id           INT           NOT NULL,
    loan_id           INT           NOT NULL,
    pay_date          DATE          NOT NULL,
    principal         DECIMAL(18,2) NOT NULL DEFAULT 0,
    interest          DECIMAL(18,2) NOT NULL DEFAULT 0,
    principal_trx_id  BIGINT        NULL,
    interest_trx_id   BIGINT        NULL,
    created_at        DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_lp_user  FOREIGN KEY (user_id)          REFERENCES dbo.users(id),
    CONSTRAINT FK_lp_loan  FOREIGN KEY (loan_id)          REFERENCES dbo.loans(id),
    CONSTRAINT FK_lp_ptrx  FOREIGN KEY (principal_trx_id) REFERENCES dbo.transactions(id),
    CONSTRAINT FK_lp_itrx  FOREIGN KEY (interest_trx_id)  REFERENCES dbo.transactions(id)
);

/* ---------------------------------------------------------------------
   7. SAVINGS GOALS (suggestion #4)
   --------------------------------------------------------------------- */

CREATE TABLE dbo.savings_goals (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    user_id        INT           NOT NULL,
    name           NVARCHAR(100) NOT NULL,
    target_amount  DECIMAL(18,2) NOT NULL,
    target_date    DATE          NULL,
    status         VARCHAR(10)   NOT NULL DEFAULT 'active',   -- active/done/cancelled
    created_at     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_goals_user   FOREIGN KEY (user_id) REFERENCES dbo.users(id),
    CONSTRAINT CK_goals_status CHECK (status IN ('active','done','cancelled'))
);

CREATE TABLE dbo.goal_contributions (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    goal_id         INT           NOT NULL,
    amount          DECIMAL(18,2) NOT NULL,
    contrib_date    DATE          NOT NULL,
    transaction_id  BIGINT        NULL,
    CONSTRAINT FK_gc_goal FOREIGN KEY (goal_id)        REFERENCES dbo.savings_goals(id),
    CONSTRAINT FK_gc_trx  FOREIGN KEY (transaction_id) REFERENCES dbo.transactions(id)
);

/* ---------------------------------------------------------------------
   8. TAGS, ATTACHMENTS, SNAPSHOTS, IMPORT LOG, EXCHANGE RATES
   --------------------------------------------------------------------- */

CREATE TABLE dbo.tags (
    id       INT IDENTITY(1,1) PRIMARY KEY,
    user_id  INT           NOT NULL,
    name     NVARCHAR(50)  NOT NULL,
    CONSTRAINT FK_tags_user FOREIGN KEY (user_id) REFERENCES dbo.users(id),
    CONSTRAINT UQ_tags UNIQUE (user_id, name)
);

CREATE TABLE dbo.transaction_tags (
    transaction_id  BIGINT NOT NULL,
    tag_id          INT    NOT NULL,
    CONSTRAINT PK_transaction_tags PRIMARY KEY (transaction_id, tag_id),
    CONSTRAINT FK_tt_trx FOREIGN KEY (transaction_id) REFERENCES dbo.transactions(id) ON DELETE CASCADE,
    CONSTRAINT FK_tt_tag FOREIGN KEY (tag_id)         REFERENCES dbo.tags(id)
);

/* Receipt photos: store the file on disk/cloud, keep only the path here */
CREATE TABLE dbo.attachments (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    transaction_id  BIGINT        NOT NULL,
    file_name       NVARCHAR(200) NOT NULL,
    file_path       NVARCHAR(400) NOT NULL,
    mime_type       VARCHAR(100)  NULL,
    created_at      DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_att_trx FOREIGN KEY (transaction_id) REFERENCES dbo.transactions(id) ON DELETE CASCADE
);

/* Monthly snapshot for the net worth trend chart */
CREATE TABLE dbo.net_worth_snapshots (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    user_id         INT           NOT NULL,
    snapshot_date   DATE          NOT NULL,
    total_accounts  DECIMAL(18,2) NOT NULL DEFAULT 0,
    total_assets    DECIMAL(18,2) NOT NULL DEFAULT 0,
    total_debts     DECIMAL(18,2) NOT NULL DEFAULT 0,
    net_worth       AS (total_accounts + total_assets - total_debts) PERSISTED,
    CONSTRAINT FK_nw_user FOREIGN KEY (user_id) REFERENCES dbo.users(id),
    CONSTRAINT UQ_nw UNIQUE (user_id, snapshot_date)
);

CREATE TABLE dbo.import_logs (
    id           INT IDENTITY(1,1) PRIMARY KEY,
    user_id      INT           NOT NULL,
    file_name    NVARCHAR(200) NOT NULL,
    rows_ok      INT           NOT NULL DEFAULT 0,
    rows_error   INT           NOT NULL DEFAULT 0,
    error_detail NVARCHAR(MAX) NULL,
    created_at   DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_il_user FOREIGN KEY (user_id) REFERENCES dbo.users(id)
);

/* Exchange rates you type in (Currencies page). rate_to_base = base currency units per 1 unit */
CREATE TABLE dbo.exchange_rates (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    currency_code  CHAR(3)        NOT NULL,
    rate_date      DATE           NOT NULL,
    rate_to_base   DECIMAL(18,6)  NOT NULL,
    CONSTRAINT UQ_fx UNIQUE (currency_code, rate_date)
);
GO

/* ---------------------------------------------------------------------
   9. SEED DATA
   --------------------------------------------------------------------- */
INSERT INTO dbo.asset_types (name) VALUES
    (N'Gold'), (N'Stock'), (N'Mutual Fund'), (N'Bond'), (N'Crypto'),
    (N'Deposit'), (N'Property'), (N'Vehicle'), (N'Other');
GO

/* ---------------------------------------------------------------------
   10. VIEWS
   --------------------------------------------------------------------- */

/* Account balance: computed, never stored */
CREATE VIEW dbo.v_account_balance AS
SELECT a.id AS account_id,
       a.user_id,
       a.name,
       a.type,
       a.opening_balance + ISNULL(m.movement, 0) AS balance
FROM dbo.accounts a
LEFT JOIN (
    SELECT account_id, SUM(delta) AS movement
    FROM (
        SELECT account_id,
               CASE WHEN type IN ('income','asset_sell') THEN amount
                    ELSE -amount END AS delta          -- expense, asset_buy, transfer out
        FROM dbo.transactions WHERE is_deleted = 0
        UNION ALL
        SELECT to_account_id, amount                   -- transfer in
        FROM dbo.transactions WHERE type = 'transfer' AND is_deleted = 0
    ) x
    GROUP BY account_id
) m ON m.account_id = a.id;
GO

/* Budget vs actual per main category (subcategories roll up) */
CREATE VIEW dbo.v_budget_vs_actual AS
SELECT b.user_id, b.[year], b.[month], b.category_id,
       c.name AS category_name,
       b.suggested_amount,
       b.amount AS budget_amount,
       ISNULL(s.spent, 0) AS spent,
       b.amount - ISNULL(s.spent, 0) AS remaining,
       CASE WHEN b.amount > 0 THEN ISNULL(s.spent, 0) * 100.0 / b.amount END AS used_percent
FROM dbo.budgets b
JOIN dbo.categories c ON c.id = b.category_id
OUTER APPLY (
    SELECT SUM(t.amount) AS spent
    FROM dbo.transactions t
    JOIN dbo.categories tc ON tc.id = t.category_id
    WHERE t.user_id = b.user_id
      AND t.type = 'expense' AND t.is_deleted = 0
      AND (tc.id = b.category_id OR tc.parent_id = b.category_id)
      AND YEAR(t.trx_date) = b.[year] AND MONTH(t.trx_date) = b.[month]
) s;
GO

/* Asset position: quantity, average cost, latest price, profit/loss */
CREATE VIEW dbo.v_asset_position AS
SELECT a.id AS asset_id, a.user_id, a.name, t.name AS asset_type,
       p.qty,
       CASE WHEN p.buy_qty > 0 THEN p.buy_cost / p.buy_qty END AS avg_cost,
       v.price_per_unit AS last_price,
       p.qty * v.price_per_unit AS market_value,
       p.qty * v.price_per_unit - p.qty * CASE WHEN p.buy_qty > 0 THEN p.buy_cost / p.buy_qty ELSE 0 END AS unrealized_pl
FROM dbo.assets a
JOIN dbo.asset_types t ON t.id = a.asset_type_id
CROSS APPLY (
    SELECT SUM(CASE WHEN type='buy'  THEN quantity WHEN type='sell' THEN -quantity ELSE 0 END) AS qty,
           SUM(CASE WHEN type='buy'  THEN quantity ELSE 0 END)                                  AS buy_qty,
           SUM(CASE WHEN type='buy'  THEN quantity * price_per_unit + fee ELSE 0 END)           AS buy_cost
    FROM dbo.asset_transactions WHERE asset_id = a.id
) p
OUTER APPLY (
    SELECT TOP 1 price_per_unit FROM dbo.asset_valuations
    WHERE asset_id = a.id ORDER BY val_date DESC
) v;
GO

CREATE TABLE dbo.goals (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    user_id        INT           NOT NULL,
    name           NVARCHAR(100) NOT NULL,
    target_amount  DECIMAL(18,2) NOT NULL,
    target_date    DATE          NULL,
    account_id     INT           NULL,
    asset_id       INT           NULL,
    saved_manual   DECIMAL(18,2) NOT NULL DEFAULT 0,
    note           NVARCHAR(255) NULL,
    start_date     DATE          NOT NULL,
    is_active      BIT           NOT NULL DEFAULT 1,
    created_at     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_goals_user    FOREIGN KEY (user_id)    REFERENCES dbo.users(id),
    CONSTRAINT FK_goals_account FOREIGN KEY (account_id) REFERENCES dbo.accounts(id),
    CONSTRAINT FK_goals_asset   FOREIGN KEY (asset_id)   REFERENCES dbo.assets(id),
    CONSTRAINT CK_goals_target  CHECK (target_amount > 0)
);
GO

/* Fixed expenses due in the next 30 days ("upcoming bills") */
CREATE VIEW dbo.v_upcoming_bills AS
SELECT r.user_id, r.id AS rule_id, r.name, r.amount, r.next_due_date,
       DATEDIFF(DAY, CAST(GETDATE() AS DATE), r.next_due_date) AS days_left
FROM dbo.recurring_rules r
WHERE r.is_active = 1 AND r.kind = 'expense'
  AND r.next_due_date <= DATEADD(DAY, 30, CAST(GETDATE() AS DATE));
GO
