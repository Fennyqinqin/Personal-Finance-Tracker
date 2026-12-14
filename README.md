# Personal Finance Tracker

A personal finance website to track **income, expenses, budgets, fixed bills and investment assets**.
Python (Flask) API + React + Tailwind CSS front end. Data is stored in **SQL Server** (or a local SQLite file for a quick try).

> The backend is a plain REST API, so a mobile app (Capacitor or React Native) can use it later without changing the logic.

## What it does

| You asked for | Where |
|---|---|
| Budget % from salary, only a **suggestion** you can apply or edit | **Budget** page |
| Assets bought from a **savings account** (buy, sell, price, dividend, profit/loss) | **Assets** page |
| Expense **categories and subcategories** | **Categories** page |
| **Income** categories | **Categories** page (Income tab) |
| **Charts** for income and expenses | **Dashboard** |
| **Fixed** monthly / yearly expenses, income and **fixed transfers** (lending, saving) | **Recurring** page |
| **Excel import / export** | **Import / Export** page |
| **Credit cards**: limit, amount used, estimated payment this month | **Credit cards** page + Dashboard |
| **Split bill**: turn a card purchase into monthly installments | **Credit cards** → *Split a purchase* |
| **Card limit** is enforced (warning before going over) | Add a transaction on a card |
| **Debts**: debt account, borrow, repay (principal + interest) | **Debts** page + Dashboard |
| **Dashboard for any date range** | Dashboard → date pickers and presets |
| **Asset return summary**: total deposit, profit, dividends, return % | **Assets** → *Return summary* |
| **Other currencies**: accounts in USD/SGD/…, exchange rates, foreign transactions | **Currencies** page, **Accounts**, transaction form |
| Filter transactions by **several** types, accounts and categories | **Transactions** filters |

Extras: multiple accounts with transfers, net worth and net worth trend, needs/wants split, budget alerts (80% and over 100%),
upcoming bills, duplicate-safe Excel import (English or Indonesian column names).

## Quick start (Windows, PowerShell)

You need **Python 3.10+** and **Node.js 18+**. For SQL Server you also need the *ODBC Driver 17 or 18 for SQL Server*.

### 1. Backend

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python smoke_test.py        # optional: checks everything on a throw-away database
python run.py
```

Check it: http://127.0.0.1:5000/api/health should show `{"status":"ok"}`.

With no changes to `.env` the app uses a local SQLite file (`backend/instance/finance.db`), so you can try everything right away.

### 2. Use SQL Server

1. In SSMS create an empty database: `CREATE DATABASE FinanceApp;`
2. Edit `backend/.env`:
   ```
   DB_SERVER=your-server-name-or-ip\INSTANCE
   DB_NAME=FinanceApp
   DB_USER=your_user
   DB_PASSWORD=your_password
   DB_DRIVER=ODBC Driver 17 for SQL Server
   ```
   Windows login instead of user/password: remove `DB_USER` / `DB_PASSWORD` and add `DB_TRUSTED=1`.
3. Run `python run.py` again. The tables are **created automatically** on first start, and starter categories, accounts and budget percentages are added.

**Already created the tables with the SQL script before the credit card feature?** Run `database/migration_credit_cards.sql` once in SSMS
(it allows the new account type and adds two tables). If the app created your tables, you do not need it: the new tables appear on the next start.

`database/finance_app_mssql.sql` is optional. It is the same schema written by hand (plus extra tables for later features: debts, goals, tags, attachments) and is handy if you prefer to create tables yourself. If you run it, it creates the database too.

`.env` is ignored by Git, so your server address and password are never published. Only `.env.example` (empty values) is committed.

### 3. Website

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

**One-command mode:** run `npm run build` once. After that `python run.py` also serves the website at http://127.0.0.1:5000, so you only need the backend running.

## First steps in the app

1. **Accounts**: check *Cash*, *Main Bank*, *Savings*. Rename them and set the opening balance (the balance before your first recorded transaction).
2. **Categories**: starter categories are included. Change them to match your life.
3. **Import / Export**: download the template, paste your old data, **Preview**, then **Import**.
4. **Recurring**: add rent, internet, insurance, yearly taxes. Tick *Post automatically* for items that should be recorded for you.
5. **Budget**: enter your salary, adjust the percentages, press **Apply suggestions**, then edit any amount you like.
6. **Assets**: add an asset, then **Buy** from your savings account. Use **Price** now and then to update the market price.

## Credit cards and split bills

1. **Credit cards → + Add credit card.** Enter the limit, the **statement day** (the day the bank closes your bill),
   the **due day**, the minimum-payment % and what you already owe (a positive number).
2. Record card purchases as normal **expenses** paid from the card account. Category budgets keep working.
3. Pay the card with **Pay** (a transfer from your bank to the card). The payment lowers what you owe.

What the page shows for each card:

| Number | How it is worked out |
|---|---|
| **Used / Available** | what you owe today (the card balance) vs. the limit |
| **Estimated payment this month** | the statement that is due this month, minus the payments you already made after it closed |
| **Minimum payment** | your minimum % of that amount |
| **Next statement (estimate)** | what is recorded so far for the next statement, including the installments it will carry |

**Split a purchase** (installments): pick a card expense, choose the amount, months and interest per month plus an optional
one-time fee, or type the monthly amount your bank quoted. The preview shows every month. After you confirm:

- the purchase leaves the statement as one amount, and only one installment is added to each following statement;
- the interest and fees are recorded once as an expense (category *Credit Card Fees*) so your balance stays correct;
- the purchase is locked while the plan exists. Delete the plan to edit or delete the purchase.

Simplifications to know about: interest is flat per month, the first installment goes on the first statement that closes on or
after the split date, and the numbers are estimates (your bank's statement is the real one).

## Recurring transfers (lending money every month)

Example: you give your sister the same amount every month.

1. **Accounts → + Add account**, type **Money I lent (receivable)**, name it *Loan to Sister*. Its balance is what she owes you and counts in your net worth.
2. **Recurring → + Add recurring item**, type **Transfer**, from your bank to *Loan to Sister*, amount, day of month, tick *Post automatically*.
3. When she pays you back, add a **Transfer** from *Loan to Sister* to your bank.

A transfer is not an expense, so your expense charts and budgets are not affected. The same works for a fixed monthly saving.
Auto-post items are recorded when you open the app on or after the due date.

## Cash advance and installments on a credit card

Borrowing cash from the card and paying it back over 3 months:

1. **Transactions → Transfer** from the credit card account to your bank account (the cash advance).
2. **Credit cards → Split purchase / cash advance**, choose that transfer, 3 months, the interest % or admin fee, or the monthly amount your bank quoted.

Only the interest and fees are an expense (category *Credit Card Fees*). The borrowed money itself is not.

## Debts (loans)

Each debt is its own **account** (type *Loan*) with a negative balance, so net worth subtracts it automatically.

1. **Debts → + Add debt.**
   - *I just borrowed it*: enter the amount and pick the account the money arrived in. That account goes up, the debt goes up.
   - *I already owe it*: enter the amount borrowed and **still owed now**. No cash is recorded.
2. **Pay** each month: enter the **principal** (lowers the debt) and the **interest/fees** (recorded as an expense, category *Loan Interest*).
3. **Borrow more** adds to the same debt. **Payments** shows the history (you can delete a wrong one).

Loan payments are locked on the Transactions page; change them on the Debts page.

**Credit card limit:** set on *Credit cards → Edit*. When a purchase would pass the limit, the form shows the available limit and asks you to confirm before saving.

**Already created tables with the SQL script?** The simplest way is `database/upgrade_existing_database.sql` (everything in one file, safe to run again). Or run the separate migrations one by one: `migration_credit_cards.sql`, `migration_loans.sql`, `migration_currencies.sql`, `migration_recurring_transfers.sql`. Set `AUTO_MIGRATE=0` in `.env` if you do not want the app to change tables itself.

## Cash outlook on the dashboard

The whole dashboard follows the date filter: the outlook shows the month of the end date and the month after it; credit cards and debts are shown as of the end date; the charts end at the end date.

The **Cash outlook** card shows how much of this month's income is left, or by how much you will be over. It takes the salary (or the income actually received, if higher), subtracts what you already spent in cash, what you already paid to cards/debts/people you lent to, and what is **still to pay this month**: fixed expenses, credit card bills (amount due), debt installments and planned lending transfers. Card purchases are counted when the bill is paid, not when you swipe, so nothing is counted twice. The card also has an **Estimate for next month**: your recurring expenses and lending transfers, next month's card bills (estimated from installments and what is already recorded) and debt installments, compared with the expected salary. It is separate from this month's figure and does not include everyday spending.

### Debt types (cash loan or asset bought on credit)

When you add a debt, choose its type:
- **Cash loan → account**: the money is paid into one of your accounts (or choose *I already owe it* for an old debt).
- **Bought an asset → asset**: pick the asset (create it first on the Assets page). Enter quantity, price per unit and an optional down payment. The purchase is recorded on that asset, the debt equals the price minus the down payment, and the debt card shows which asset it belongs to. Then pay installments as usual.

Existing databases: run `database/migration_debt_types.sql` (or the updated `upgrade_existing_database.sql`). With `AUTO_MIGRATE=1` the two new columns are added automatically.

## Everyday spending forecast, goals, automatic prices, yearly summary

- **Everyday spending forecast** (Cash outlook): the average cash you spent per day over the last 90 days on everyday things, times the days left in the month (and the days of next month). It leaves out card purchases (they come back as the card bill), recurring items (listed one by one) and debt interest/card fees. It adds a "Left (with forecast)" line to both months and to the bank & cash block.
- **Savings goals** (menu "Savings goals"): target amount and optional date. Saved so far = amount added by hand + the balance of a linked account + the value of a linked asset. It shows the monthly amount to save and "On track / Behind plan" against a straight line from the day the goal started. Active goals appear on the Dashboard. Existing databases: run `database/migration_goals.sql` (the app also creates the table by itself).
- **Automatic rates and prices**: button "Update rates automatically" on Currencies and "Update prices" on Assets. Rates come from open.er-api.com (back-up: frankfurter.dev); prices from Yahoo Finance (shares: type `AAPL`, Indonesian shares `BBCA`, the app adds `.JK`) and CoinGecko (crypto: `BTC` or `bitcoin`). Gold, property and most mutual funds have no free source: enter them by hand. It needs internet on the computer running the backend, and it only fills assets that have a symbol. To do it daily without opening the site, schedule `python update_market.py` in Windows Task Scheduler.
- **Yearly summary** (menu): month by month income, expenses and savings rate, categories compared with last year, dividends, loan interest/fees, net worth change, and **Export to Excel**.

## Other currencies

- Your **base currency** is IDR. Totals, budgets and charts are always shown in it.
- **Accounts → Add account**: pick a currency (e.g. USD). Its balance is shown in USD, with the IDR value beside it.
- **Currencies** page: type the rate yourself (*1 USD = 16,000 IDR*) and add a new one whenever it changes.
- A transaction on a USD account is entered in USD. The form fills in the rate (you can change it) and shows the IDR value. The IDR value is **saved with the transaction**, so old months do not change when the rate changes.
- **Transfer between currencies** (IDR bank → USD account): enter the amount that leaves and the amount that arrives (suggested from your rates; type what the bank really gave you).
- Net worth converts foreign balances with the latest rate. Credit cards and debts use IDR accounts only.
- **Stocks in another currency:** when you add the asset, set its currency (e.g. USD). Buy, sell and dividends must use an account in that same currency (move money there first with a transfer). Prices and profit are shown in USD; the totals and net worth convert to IDR with the latest rate. Return % is the return in the asset's own currency (currency gain or loss is not included).
- A foreign transaction without any saved rate is refused with a message. Add the rate first.
- Excel import: rows on a foreign account are converted with the rate of that day, so add rates before importing.

Existing database? The app adds the two new columns by itself on start. `database/migration_currencies.sql` does the same by hand if you prefer.

## Hide and unhide

Nothing is really deleted. **Accounts, Credit cards, Debts, Assets and Categories** have a **Show hidden** check box at the top
(it appears when something is hidden). Tick it, then press **Unhide** on the item. Hidden items keep their history and are left out of totals.
On **Recurring**, stopped items are listed under *Stopped*; press **Resume** to switch one back on.
A hidden category's budget percentage is cleared; set it again on the Budget page after unhiding.

## How the important rules work

- **Account balance** = opening balance + income − expenses ± transfers ± asset trades. It is always calculated, never stored.
- **Buying an asset** lowers the savings account but is *not* an expense, so your expense charts stay honest. Net worth stays the same.
- **Budget**: `suggested = salary × percent`. The suggestion never changes your real budget until you apply it. Spending of a subcategory counts toward its main category.
- **Fixed items** never back-post the past: the first due date is the start date or later. 31st-of-the-month items use the last day of short months.
- **Import** skips rows it already imported (same file twice is safe). Deleting a transaction lets you import that row again.
- Money is stored as `DECIMAL(18,2)`; deleting is soft (history is kept).

## Project structure

```
backend/
  app/
    models.py        database tables
    routes/          one file per page (API endpoints)
    services/        the logic: balances, budgets, recurring, assets, reports, excel
    seed.py          first-start data
  config.py          reads backend/.env
  run.py             start the API
  smoke_test.py      end-to-end self test
database/finance_app_mssql.sql
frontend/src/
  pages/             Dashboard, Transactions, Budget, Fixed expenses, Assets, Accounts, Credit cards, Debts, Categories, Import/Export
  components/        shared UI
  lib/               api.js (all backend calls), format.js, hooks.js
```

## Login

The website asks for a password. The first start uses the password in `INITIAL_PASSWORD` (`.env`), or `change-me` if you left it empty; a yellow banner reminds you until you change it on the **Account** page (also where you change your name/email). Signing in lasts `TOKEN_DAYS` days (default 30) and a new password signs every old sign-in out. After 5 wrong attempts the login waits 60 seconds. `SECRET_KEY` signs the logins; leave it empty and one is created in `backend/instance/secret.key` (never commit it; `instance/` is git-ignored). `AUTH_REQUIRED=0` turns the login off, only for a PC nobody else can reach. Keep `HOST=127.0.0.1` unless you also put the site behind HTTPS, because a password sent over plain Wi-Fi can be read.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Data source name not found` / driver error | Install *ODBC Driver 17 for SQL Server* or set `DB_DRIVER=ODBC Driver 18 for SQL Server`. |
| `Cannot open database "FinanceApp"` | Create the empty database in SSMS first. |
| Login failed for user | Check `DB_USER` / `DB_PASSWORD`; enable SQL Server authentication and TCP/IP in SQL Server Configuration Manager. |
| Website shows network errors | The backend must be running on port 5000. |
| `git` not found in PowerShell | Restart VS Code, or install Git from git-scm.com. |

## Roadmap

- [x] Accounts, categories, transactions
- [x] Budget suggestion
- [x] Fixed expenses
- [x] Assets
- [x] Charts
- [x] Excel import / export
- [x] Credit cards and split bills (installments)
- [x] Login
- [x] Debts / loans
- [x] Savings goals, automatic rates and prices, yearly summary
- [ ] Receipt photos
- [ ] Mobile app

## License

MIT
