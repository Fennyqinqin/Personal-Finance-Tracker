/* =====================================================================
   Migration: debt types (cash loan / asset bought on credit)
   Safe to run more than once. Requires the loans table (migration_loans.sql).
   ===================================================================== */
USE FinanceApp;
GO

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
