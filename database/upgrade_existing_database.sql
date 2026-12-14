/* =====================================================================
   UPGRADE SCRIPT for an EXISTING SQL Server database (all changes in one file)

   Use it when you created the tables with an OLDER finance_app_mssql.sql and want to
   upgrade by query. Safe to run more than once: every step checks first.

   Adds, in this order:
     A. credit cards   (credit_cards, card_installments)
     B. debts / loans  (loans, loan_payments)
     C. foreign currency (transactions.to_amount, transactions.amount_base, exchange_rates)
     D. account types: 'receivable', 'credit_card' and 'loan' allowed
     E. recurring transfers (recurring_rules.to_account_id, kind 'transfer')

   If you start from an empty database, do NOT use this: run finance_app_mssql.sql instead.
   Back up first:  BACKUP DATABASE FinanceApp TO DISK = 'C:\\Backup\\FinanceApp.bak';
   ===================================================================== */
USE FinanceApp;
GO

/* ---------------- D. account types (done first because later steps rely on it) ---------------- */
IF EXISTS (SELECT 1 FROM sys.check_constraints
           WHERE name = 'CK_accounts_type' AND parent_object_id = OBJECT_ID('dbo.accounts'))
    ALTER TABLE dbo.accounts DROP CONSTRAINT CK_accounts_type;
GO
ALTER TABLE dbo.accounts
    ADD CONSTRAINT CK_accounts_type CHECK (type IN ('cash','bank','savings','ewallet','receivable','credit_card','loan'));
GO

/* ---------------- A. credit cards ---------------- */
IF OBJECT_ID('dbo.credit_cards') IS NULL
CREATE TABLE dbo.credit_cards (
    id                   INT IDENTITY(1,1) PRIMARY KEY,
    user_id              INT           NOT NULL,
    account_id           INT           NOT NULL,
    credit_limit         DECIMAL(18,2) NOT NULL,
    statement_day        SMALLINT      NOT NULL DEFAULT 25,
    due_day              SMALLINT      NOT NULL DEFAULT 10,
    min_payment_percent  DECIMAL(5,2)  NOT NULL DEFAULT 10,
    created_at           DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_cc_user    FOREIGN KEY (user_id)    REFERENCES dbo.users(id),
    CONSTRAINT FK_cc_account FOREIGN KEY (account_id) REFERENCES dbo.accounts(id),
    CONSTRAINT UQ_cc_account UNIQUE (account_id),
    CONSTRAINT CK_cc_days    CHECK (statement_day BETWEEN 1 AND 31 AND due_day BETWEEN 1 AND 31)
);
GO

/* 3. split bills (installments) */
IF OBJECT_ID('dbo.card_installments') IS NULL
CREATE TABLE dbo.card_installments (
    id                  INT IDENTITY(1,1) PRIMARY KEY,
    user_id             INT           NOT NULL,
    card_id             INT           NOT NULL,
    transaction_id      BIGINT        NOT NULL,
    fee_transaction_id  BIGINT        NULL,
    description         NVARCHAR(255) NULL,
    principal           DECIMAL(18,2) NOT NULL,
    interest_percent    DECIMAL(6,3)  NOT NULL DEFAULT 0,
    admin_fee           DECIMAL(18,2) NOT NULL DEFAULT 0,
    fee_total           DECIMAL(18,2) NOT NULL DEFAULT 0,
    months              SMALLINT      NOT NULL,
    start_date          DATE          NOT NULL,
    created_at          DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_ci_user   FOREIGN KEY (user_id)            REFERENCES dbo.users(id),
    CONSTRAINT FK_ci_card   FOREIGN KEY (card_id)            REFERENCES dbo.credit_cards(id),
    CONSTRAINT FK_ci_trx    FOREIGN KEY (transaction_id)     REFERENCES dbo.transactions(id),
    CONSTRAINT FK_ci_fee    FOREIGN KEY (fee_transaction_id) REFERENCES dbo.transactions(id),
    CONSTRAINT CK_ci_months CHECK (months BETWEEN 2 AND 60)
);
GO

/* ---------------- B. debts / loans ---------------- */
IF OBJECT_ID('dbo.loans') IS NULL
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
    created_at       DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_loans_user    FOREIGN KEY (user_id)    REFERENCES dbo.users(id),
    CONSTRAINT FK_loans_account FOREIGN KEY (account_id) REFERENCES dbo.accounts(id),
    CONSTRAINT UQ_loans_account UNIQUE (account_id),
    CONSTRAINT CK_loans_due_day CHECK (due_day BETWEEN 1 AND 31)
); 
GO

/* One repayment: principal lowers the debt, interest is an expense */
IF OBJECT_ID('dbo.loan_payments') IS NULL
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
GO

/* ---------------- C. foreign currency ---------------- */
IF COL_LENGTH('dbo.transactions', 'to_amount') IS NULL
    ALTER TABLE dbo.transactions ADD to_amount DECIMAL(18,2) NULL;      -- cross-currency transfer: amount that arrives
GO
IF COL_LENGTH('dbo.transactions', 'amount_base') IS NULL
    ALTER TABLE dbo.transactions ADD amount_base DECIMAL(18,2) NULL;    -- income/expense in the base currency
GO

IF OBJECT_ID('dbo.exchange_rates') IS NULL
CREATE TABLE dbo.exchange_rates (
    id             INT IDENTITY(1,1) PRIMARY KEY,
    currency_code  CHAR(3)        NOT NULL,
    rate_date      DATE           NOT NULL,
    rate_to_base   DECIMAL(18,6)  NOT NULL,
    CONSTRAINT UQ_fx UNIQUE (currency_code, rate_date)
);
GO

/* ---------------- E. recurring transfers ---------------- */
IF COL_LENGTH('dbo.recurring_rules', 'to_account_id') IS NULL
    ALTER TABLE dbo.recurring_rules ADD to_account_id INT NULL;     -- transfer only: where the money goes
GO
IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = 'FK_rec_toaccount')
    ALTER TABLE dbo.recurring_rules ADD CONSTRAINT FK_rec_toaccount FOREIGN KEY (to_account_id) REFERENCES dbo.accounts(id);
GO
IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_rec_kind' AND parent_object_id = OBJECT_ID('dbo.recurring_rules'))
    ALTER TABLE dbo.recurring_rules DROP CONSTRAINT CK_rec_kind;
GO
ALTER TABLE dbo.recurring_rules ADD CONSTRAINT CK_rec_kind CHECK (kind IN ('income','expense','transfer'));
GO

/* ---------------- F. debt types ---------------- */
/* Debt types: 'cash' (money paid into an account) or 'asset' (an asset bought on credit, linked to that asset) */
IF COL_LENGTH('dbo.loans', 'debt_type') IS NULL
    ALTER TABLE dbo.loans ADD debt_type VARCHAR(10) NOT NULL CONSTRAINT DF_loans_type DEFAULT 'cash';
GO
IF COL_LENGTH('dbo.loans', 'asset_id') IS NULL
    ALTER TABLE dbo.loans ADD asset_id INT NULL;
GO
IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = 'FK_loans_asset')
    ALTER TABLE dbo.loans ADD CONSTRAINT FK_loans_asset FOREIGN KEY (asset_id) REFERENCES dbo.assets(id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_loans_type')
    ALTER TABLE dbo.loans ADD CONSTRAINT CK_loans_type CHECK (debt_type IN ('cash','asset'));
GO

/* ---------------- G. savings goals ---------------- */
IF OBJECT_ID('dbo.goals', 'U') IS NULL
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

PRINT 'Upgrade finished.';
GO
