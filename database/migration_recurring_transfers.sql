/* =====================================================================
   Migration: recurring transfers (fixed monthly lending, saving, loan payments) + 'receivable' accounts

   Safe to run more than once.
   ===================================================================== */
USE FinanceApp;
GO

/* 1. new account type 'receivable' = money you lent to someone (an asset) */
IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = 'CK_accounts_type' AND parent_object_id = OBJECT_ID('dbo.accounts'))
    ALTER TABLE dbo.accounts DROP CONSTRAINT CK_accounts_type;
GO
ALTER TABLE dbo.accounts
    ADD CONSTRAINT CK_accounts_type CHECK (type IN ('cash','bank','savings','ewallet','receivable','credit_card','loan'));
GO

/* 2. recurring items can be transfers */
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
