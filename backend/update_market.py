"""Update exchange rates and asset prices without opening the website.

    python update_market.py

Schedule it every day with Windows Task Scheduler (Action: Start a program, Program: the python.exe inside
your venv, Arguments: update_market.py, Start in: this backend folder). It logs in nothing: it talks to the
database directly, so it also works when the website needs a login."""
from app import create_app
from app.services import market_service

app = create_app()
with app.app_context():
    uid = app.config["USER_ID"]
    rates = market_service.update_rates(uid)
    for r in rates["updated"]:
        print(f"rate  {r['currency']}: {r['rate']} {rates['base']}  ({r['source']})")
    for r in rates["failed"]:
        print(f"rate  {r['currency']}: FAILED - {r['reason']}")
    prices = market_service.update_prices(uid)
    for r in prices["updated"]:
        print(f"price {r['asset']}: {r['price']} {r['currency']}  ({r['source']})")
    for r in prices["failed"]:
        print(f"price {r['asset']}: FAILED - {r['reason']}")
