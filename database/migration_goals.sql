/* =====================================================================
   Migration: savings goals. Safe to run more than once.
   ===================================================================== */
USE FinanceApp;
GO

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
