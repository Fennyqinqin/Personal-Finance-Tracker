"""Excel / CSV import and export.

Import columns (header names are matched loosely, English or Indonesian):
    date | type | category | subcategory | account | to_account | amount | note
"""
import hashlib
import io
import numbers
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from ..models import Account, AssetTransaction, Category, Transaction, db
from ..utils import CENT, ApiError, D, parse_amount_text, parse_date
from . import asset_service, fx_service
from .balance_service import account_balances

COLUMNS = ["date", "type", "category", "subcategory", "account", "to_account", "amount", "note"]
MAX_ROWS = 20000

ALIASES = {
    "date": {"date", "tanggal", "tgl", "transaction date"},
    "type": {"type", "tipe", "jenis", "kind"},
    "category": {"category", "kategori"},
    "subcategory": {"subcategory", "sub category", "subkategori", "sub kategori"},
    "account": {"account", "akun", "rekening", "wallet", "dompet"},
    "to_account": {"to account", "ke akun", "ke rekening", "tujuan", "destination"},
    "amount": {"amount", "jumlah", "nominal", "nilai", "value"},
    "note": {"note", "notes", "catatan", "keterangan", "memo", "description", "deskripsi"},
}
TYPE_ALIASES = {
    "income": "income", "in": "income", "pemasukan": "income", "masuk": "income", "debit": "income",
    "expense": "expense", "out": "expense", "pengeluaran": "expense", "keluar": "expense", "credit": "expense",
    "transfer": "transfer", "pindah": "transfer", "mutasi": "transfer",
}


# ---------------------------------------------------------------- reading
def _norm_header(h):
    return re.sub(r"[\s_\-]+", " ", str(h).strip().lower())


def _clean(v):
    """NaN / empty cell -> None, strings trimmed."""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def read_table(file_storage):
    name = (file_storage.filename or "").lower()
    try:
        if name.endswith(".csv"):
            df = pd.read_csv(file_storage.stream, dtype=object, sep=None, engine="python")
        else:
            sheets = pd.read_excel(file_storage.stream, sheet_name=None, dtype=object)
            if not sheets:
                raise ApiError("The file has no sheets")
            key = next((k for k in sheets if str(k).strip().lower() == "transactions"), next(iter(sheets)))
            df = sheets[key]
    except ApiError:
        raise
    except Exception as exc:  # unreadable / wrong format
        raise ApiError(f"Could not read the file ({exc}). Use an .xlsx or .csv file.")

    rename = {}
    for col in df.columns:
        n = _norm_header(col)
        for target, names in ALIASES.items():
            if n in names and target not in rename.values():
                rename[col] = target
                break
    df = df.rename(columns=rename)
    missing = [c for c in ("date", "amount", "account") if c not in df.columns]
    if missing:
        raise ApiError("Missing column(s): " + ", ".join(missing) + ". Download the template to see the format.")
    if len(df) > MAX_ROWS:
        raise ApiError(f"The file has {len(df)} rows. The limit is {MAX_ROWS} per import.")
    return df


# ---------------------------------------------------------------- import
def import_transactions(user_id, file_storage, dry_run=True, create_missing=True):
    """Validate every row. dry_run=True previews and saves nothing."""
    df = read_table(file_storage)

    accounts = {a.name.strip().lower(): a for a in Account.query.filter_by(user_id=user_id).all()}
    cats = {(c.kind, c.parent_id, c.name.strip().lower()): c for c in Category.query.filter_by(user_id=user_id).all()}
    existing_hashes = {
        h for (h,) in db.session.query(Transaction.import_hash)
        .filter(Transaction.user_id == user_id, Transaction.import_hash.isnot(None)).all()
    }
    seen = Counter()
    created_accounts, created_categories = [], []

    def get_account(name):
        key = str(name).strip().lower()
        acc = accounts.get(key)
        if acc is None:
            if not create_missing:
                raise ApiError(f"Account '{name}' does not exist")
            acc = Account(user_id=user_id, name=str(name).strip()[:100], type="bank", opening_balance=0,
                          currency_code=fx_service.base_currency(user_id))
            db.session.add(acc)
            db.session.flush()
            accounts[key] = acc
            created_accounts.append(acc.name)
        elif not acc.is_active:
            acc.is_active = True
        return acc

    def get_category(kind, main, sub):
        main = (str(main).strip() if main else "Uncategorized")[:100]
        m = cats.get((kind, None, main.lower()))
        if m is None:
            m = Category(user_id=user_id, kind=kind, name=main)
            db.session.add(m)
            db.session.flush()
            cats[(kind, None, main.lower())] = m
            created_categories.append(main)
        elif not m.is_active:
            m.is_active = True
        if not sub:
            return m
        sub = str(sub).strip()[:100]
        s = cats.get((kind, m.id, sub.lower()))
        if s is None:
            s = Category(user_id=user_id, kind=kind, parent_id=m.id, name=sub, group_tag=m.group_tag)
            db.session.add(s)
            db.session.flush()
            cats[(kind, m.id, sub.lower())] = s
            created_categories.append(f"{main} > {sub}")
        elif not s.is_active:
            s.is_active = True
        return s

    imported = duplicates = 0
    errors, sample = [], []

    for i, (_, row) in enumerate(df.iterrows()):
        excel_row = i + 2  # row 1 is the header
        values = {c: _clean(row.get(c)) for c in COLUMNS}
        if all(v is None for v in values.values()):
            continue
        try:
            trx_date = parse_date(values["date"])

            raw_amount = values["amount"]
            if raw_amount is None:
                raise ApiError("amount is empty")
            if isinstance(raw_amount, numbers.Number) and not isinstance(raw_amount, bool):
                signed = D(raw_amount)
            else:
                signed = parse_amount_text(raw_amount)
            amount = abs(signed).quantize(CENT, rounding=ROUND_HALF_UP)
            if amount <= 0:
                raise ApiError("amount must be greater than 0")

            if values["type"] is not None:
                ttype = TYPE_ALIASES.get(str(values["type"]).strip().lower())
                if ttype is None:
                    raise ApiError(f"Unknown type '{values['type']}' (use income, expense or transfer)")
            else:
                ttype = "expense" if signed < 0 else "income"  # signed amounts from other apps

            if values["account"] is None:
                raise ApiError("account is empty")

            to_name = None
            cat_main = cat_sub = None
            if ttype == "transfer":
                if values["to_account"] is None:
                    raise ApiError("to_account is required for a transfer")
                to_name = str(values["to_account"]).strip()
                if to_name.lower() == str(values["account"]).strip().lower():
                    raise ApiError("account and to_account must be different")
            else:
                cat_main, cat_sub = values["category"], values["subcategory"]

            note = str(values["note"]).strip()[:255] if values["note"] is not None else None

            base = "|".join([
                str(user_id), trx_date.isoformat(), ttype, str(values["account"]).strip().lower(),
                (to_name or "").lower(), str(cat_main or "").strip().lower(), str(cat_sub or "").strip().lower(),
                str(amount), (note or "").lower(),
            ])
            seen[base] += 1  # two identical rows in one file are both real; the counter keeps them apart
            digest = hashlib.sha256(f"{base}#{seen[base]}".encode("utf-8")).hexdigest()
            if digest in existing_hashes:
                duplicates += 1
                continue

            account = get_account(values["account"])
            to_account = get_account(to_name) if to_name else None
            category = get_category(ttype, cat_main, cat_sub) if ttype != "transfer" else None

            vals = fx_service.fill_amounts(user_id, {
                "type": ttype, "account_id": account.id, "to_account_id": to_account.id if to_account else None,
                "amount": amount, "trx_date": trx_date,
            })  # foreign accounts: converts with the rate of that day (add rates on the Currencies page first)
            db.session.add(Transaction(
                user_id=user_id, account_id=account.id, to_account_id=to_account.id if to_account else None,
                type=ttype, category_id=category.id if category else None, amount=amount,
                trx_date=trx_date, note=note, import_hash=digest,
                to_amount=vals["to_amount"], amount_base=vals["amount_base"],
            ))
            existing_hashes.add(digest)
            imported += 1
            if len(sample) < 10:
                sample.append({
                    "row": excel_row, "date": trx_date.isoformat(), "type": ttype, "account": account.name,
                    "to_account": to_account.name if to_account else None,
                    "category": (f"{cat_main} > {cat_sub}" if cat_sub else cat_main) if category else None,
                    "amount": amount, "note": note,
                })
        except ApiError as exc:
            errors.append({"row": excel_row, "error": exc.message})

    if dry_run:
        db.session.rollback()  # nothing is kept, including auto-created accounts/categories
    else:
        db.session.commit()

    return {
        "dry_run": dry_run,
        "total_rows": int(len(df)),
        "imported": imported,
        "duplicates": duplicates,
        "errors": errors[:200],
        "error_count": len(errors),
        "created_accounts": sorted(set(created_accounts)),
        "created_categories": sorted(set(created_categories)),
        "sample": sample,
    }


# ---------------------------------------------------------------- export
def _style_sheet(writer, sheet_name, df):
    ws = writer.sheets[sheet_name]
    ws.freeze_panes = "A2"
    for idx, col in enumerate(df.columns, start=1):
        longest = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)])
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = min(max(longest + 2, 10), 45)


def _writer(buf):
    return pd.ExcelWriter(buf, engine="openpyxl", date_format="YYYY-MM-DD", datetime_format="YYYY-MM-DD")


def export_workbook(user_id):
    """Transactions + accounts + categories + asset trades in one .xlsx."""
    cats = {c.id: c for c in Category.query.filter_by(user_id=user_id).all()}
    accs = {a.id: a for a in Account.query.filter_by(user_id=user_id).all()}

    trx_rows = []
    trxs = (
        Transaction.query.filter(
            Transaction.user_id == user_id,
            Transaction.is_deleted == False,  # noqa: E712
            Transaction.type.in_(("income", "expense", "transfer")),
        )
        .order_by(Transaction.trx_date, Transaction.id)
        .all()
    )
    for t in trxs:
        cat = cats.get(t.category_id)
        main = cats.get(cat.parent_id) if (cat and cat.parent_id) else cat
        trx_rows.append({
            "date": t.trx_date, "type": t.type,
            "category": main.name if main else None,
            "subcategory": cat.name if (cat and cat.parent_id) else None,
            "account": accs[t.account_id].name if t.account_id in accs else None,
            "to_account": accs[t.to_account_id].name if t.to_account_id in accs else None,
            "amount": float(t.amount), "note": t.note,
        })

    balances = account_balances(user_id)
    acc_rows = [{
        "name": a.name, "type": a.type, "currency": a.currency_code, "opening_balance": float(a.opening_balance),
        "balance": float(balances.get(a.id, 0)), "active": a.is_active,
    } for a in accs.values()]

    cat_rows = []
    for c in sorted(cats.values(), key=lambda c: (c.kind, c.name)):
        if c.parent_id is None:
            cat_rows.append({"kind": c.kind, "category": c.name, "subcategory": None, "group": c.group_tag})
            for s in sorted((x for x in cats.values() if x.parent_id == c.id), key=lambda x: x.name):
                cat_rows.append({"kind": c.kind, "category": c.name, "subcategory": s.name, "group": s.group_tag})

    assets = {a["id"]: a for a in asset_service.positions(user_id)}
    atx_rows = []
    for t in AssetTransaction.query.order_by(AssetTransaction.trx_date, AssetTransaction.id).all():
        if t.asset_id in assets:
            atx_rows.append({
                "date": t.trx_date, "asset": assets[t.asset_id]["name"], "type": t.type,
                "quantity": float(t.quantity), "price_per_unit": float(t.price_per_unit), "fee": float(t.fee),
                "account": accs[t.account_id].name if t.account_id in accs else None, "note": t.note,
            })

    sheets = [
        ("Transactions", pd.DataFrame(trx_rows, columns=COLUMNS)),
        ("Accounts", pd.DataFrame(acc_rows, columns=["name", "type", "currency", "opening_balance", "balance", "active"])),
        ("Categories", pd.DataFrame(cat_rows, columns=["kind", "category", "subcategory", "group"])),
        ("Asset trades", pd.DataFrame(
            atx_rows, columns=["date", "asset", "type", "quantity", "price_per_unit", "fee", "account", "note"])),
    ]
    buf = io.BytesIO()
    with _writer(buf) as writer:
        for name, df in sheets:
            df.to_excel(writer, sheet_name=name, index=False)
            _style_sheet(writer, name, df)
    buf.seek(0)
    return buf


def template_workbook():
    """Empty 'Transactions' sheet to fill in, plus instructions and examples."""
    examples = pd.DataFrame([
        {"date": "2026-12-01", "type": "income", "category": "Salary", "subcategory": None,
         "account": "Main Bank", "to_account": None, "amount": 10000000, "note": "December salary"},
        {"date": "2026-12-02", "type": "expense", "category": "Food", "subcategory": "Groceries",
         "account": "Cash", "to_account": None, "amount": 150000, "note": "Weekly groceries"},
        {"date": "2026-12-03", "type": "transfer", "category": None, "subcategory": None,
         "account": "Main Bank", "to_account": "Savings", "amount": 2000000, "note": "Monthly saving"},
    ], columns=COLUMNS)
    help_rows = pd.DataFrame({"How to fill the 'Transactions' sheet": [
        "date: YYYY-MM-DD, or day-first like 31/12/2026",
        "type: income, expense or transfer (Indonesian words pemasukan / pengeluaran also work). "
        "If you leave type empty, a negative amount becomes an expense and a positive amount an income.",
        "category / subcategory: created automatically if they do not exist yet. Empty = 'Uncategorized'.",
        "account: created automatically (as a bank account) if it does not exist yet; fix its opening balance afterwards.",
        "to_account: only for transfers.",
        "amount: 1500000, 1.500.000 or Rp 1.500.000 are all fine. The sign is ignored when type is filled.",
        "Importing the same file twice is safe: rows that were already imported are skipped.",
        "Delete the 'Examples' and 'How to fill' sheets or leave them: only the 'Transactions' sheet is read.",
    ]})
    buf = io.BytesIO()
    with _writer(buf) as writer:
        empty = pd.DataFrame(columns=COLUMNS)
        empty.to_excel(writer, sheet_name="Transactions", index=False)
        _style_sheet(writer, "Transactions", empty)
        examples.to_excel(writer, sheet_name="Examples", index=False)
        _style_sheet(writer, "Examples", examples)
        help_rows.to_excel(writer, sheet_name="How to fill", index=False)
        writer.sheets["How to fill"].column_dimensions["A"].width = 120
    buf.seek(0)
    return buf
