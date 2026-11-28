File structure

finance-app/
├── backend/
│   ├── app/
│   │   ├── __init__.py        # app factory
│   │   ├── models.py
│   │   ├── routes/
│   │   │   ├── categories.py
│   │   │   ├── transactions.py
│   │   │   ├── budgets.py
│   │   │   ├── assets.py
│   │   │   ├── reports.py
│   │   │   └── excel_io.py
│   │   └── services/
│   │       ├── budget_service.py
│   │       └── recurring_service.py
│   ├── config.py
│   ├── requirements.txt
│   └── run.py
└── frontend/                  # React + Vite + Tailwind


Project roadmap
>> Setup: venv, install packages, "hello" endpoint.
>> Models + DB: write models.py, create tables.
>> Categories CRUD (with subcategory) and Accounts CRUD.
>> Transactions CRUD + filters (date, category, account).
>> Recurring rules (fixed expenses) + generator.
>> Salary + Budget (suggest, apply, edit).
>> Assets (buy/sell, valuation, profit/loss).
>> Reports endpoints.
>> Excel import/export.
>> React UI: layout, forms, tables, charts.
>> Auth (JWT) and mobile preparation.