/* =====================================================================
   Migration: credit cards (limit, usage, estimated payment, installments)

   You only need this if you created the tables with finance_app_mssql.sql BEFORE the credit card
   feature existed. (If you let the app create the tables, the two new tables are created
   automatically and nothing else is needed.)

   Safe to run more than once.
   ===================================================================== */
USE FinanceApp;
GO

/* 1. allow the account type 'credit_card' */
IF EXISTS (SELECT 1 FROM sys.check_constraints
           WHERE name = 'CK_accounts_type' AND parent_object_id = OBJECT_ID('dbo.accounts'))
    ALTER TABLE dbo.accounts DROP CONSTRAINT CK_accounts_type;
GO
ALTER TABLE dbo.accounts
    ADD CONSTRAINT CK_accounts_type CHECK (type IN ('cash','bank','savings','ewallet','receivable','credit_card','loan'));
GO

/* 2. card settings */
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
