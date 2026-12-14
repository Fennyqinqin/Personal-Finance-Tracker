/* =====================================================================
   Migration: debts / loans

   You only need this if you created the tables with finance_app_mssql.sql BEFORE the Debts page existed.
   (If you let the app create the tables, the two new tables appear automatically, but the account-type
   check below is NOT updated by the app, so run step 1 anyway if you used the SQL script at any time.)

   Safe to run more than once.
   ===================================================================== */
USE FinanceApp;
GO

/* 1. allow the account type 'loan' (keeps 'credit_card' too) */
IF EXISTS (SELECT 1 FROM sys.check_constraints
           WHERE name = 'CK_accounts_type' AND parent_object_id = OBJECT_ID('dbo.accounts'))
    ALTER TABLE dbo.accounts DROP CONSTRAINT CK_accounts_type;
GO
ALTER TABLE dbo.accounts
    ADD CONSTRAINT CK_accounts_type CHECK (type IN ('cash','bank','savings','ewallet','receivable','credit_card','loan'));
GO

/* 2. the two new tables */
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
