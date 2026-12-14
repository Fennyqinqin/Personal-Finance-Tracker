/* =====================================================================
   Migration: foreign currency accounts and transactions

   Only needed if you created the tables with finance_app_mssql.sql BEFORE this feature.
   (The app also adds the two columns by itself on start, and creates exchange_rates if missing,
   so running this is optional. It is safe to run more than once.)
   ===================================================================== */
USE FinanceApp;
GO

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
