"""Optional business sources, saved chart defaults and ledger calculations."""

# Optional integrations are discovered in the registry, never imported.
DEFAULT_DATES = {
    "account.move.line": "date", "account.move": "invoice_date",
    "account.payment": "date", "account.analytic.line": "date",
    "sale.report": "date", "sale.order": "date_order", "sale.order.line": "create_date",
    "purchase.report": "date_order", "purchase.order": "date_order",
    "purchase.order.line": "date_planned", "crm.lead": "create_date",
    "stock.picking": "date_done", "stock.move": "date", "stock.quant": "",
    "pos.order": "date_order", "pos.order.line": "create_date",
    "project.task": "create_date", "project.project": "create_date",
    "mrp.production": "date_start", "hr.expense": "date",
    "product.template": "create_date", "res.partner": "create_date",
    "store.family.daily.sales": "date", "inventory.stock.snapshot": "snapshot_date",
    "sales.daily.aggregate": "date", "supplier.monthly.kpi": "period_start",
    "time.period": "period_start", "sales.forecast.window": "forecast_origin",
    "inventory.flow": "flow_date", "stockout.observation": "observed_at",
    "commercial.context": "context_date", "weather.context": "weather_date",
    "supply.risk.profile": "risk_profile_date",
}
INCOME = ["income", "income_other"]
EXPENSE = ["expense", "expense_direct_cost", "expense_depreciation"]
# Account types, balance sign, cumulative through the end of the chosen period.
LEDGER = {
    "@income": (INCOME, -1, False),
    "@expenses": (EXPENSE, 1, False),
    "@profit": (INCOME + EXPENSE, -1, False),
    "@cashflow": (["asset_cash"], 1, False),
    "@cash": (["asset_cash"], 1, True),
    "@payable": (["liability_payable"], -1, True),
    "@receivable": (["asset_receivable"], 1, True),
}


def ledger_labels(env):
    return {
        "@income": env._("Income"), "@expenses": env._("Expenses"), "@profit": env._("Net profit"),
        "@cashflow": env._("Net cash movement"), "@cash": env._("Bank and cash balance"),
        "@payable": env._("Vendor payables"), "@receivable": env._("Customer receivables"),
    }


def presets(env):
    def tile(title, measure, group="", kind="kpi", color=0, width=None, model="account.move.line",
             date="date", domain=None):
        return dict(title=title, model=model, measure=measure, group=group, date=date,
                    kind=kind, color=color, width=width or (4 if kind == "kpi" else 6),
                    height=1 if kind == "kpi" else 2, period="board", interval="month",
                    agg="sum", limit=10, domain=domain or [])

    def sale(title, group="", kind="kpi", color=0, width=None):
        return tile(title, "price_subtotal", group, kind, color, width,
                    "sale.report", "date", [["state", "=", "sale"]])

    def pulse(title, measure, group="", kind="kpi", color=0, width=None):
        return tile(title, measure, group, kind, color, width, "sales.daily.aggregate")

    labels = ledger_labels(env)
    return {
        "income": tile(labels["@income"], "@income", color=0),
        "expenses": tile(labels["@expenses"], "@expenses", color=2),
        "profit": tile(labels["@profit"], "@profit", color=1),
        "trend": tile(env._("Profit and loss by month"), "@profit", "date", "line", 1, 8),
        "expense_mix": tile(env._("Expenses by account"), "@expenses", "account_id", "horizontal", 2, 4),
        "cashflow": tile(env._("Cash movement by partner"), "@cashflow", "partner_id", "bar", 0, 4),
        "cash": tile(labels["@cash"], "@cash", "account_id", "horizontal", 1, 4),
        "payable": tile(labels["@payable"], "@payable", "partner_id", "horizontal", 3, 4),
        "receivable": tile(labels["@receivable"], "@receivable", "partner_id", "horizontal", 0),
        "sales": sale(env._("Untaxed sales")),
        "orders": tile(env._("Confirmed orders"), "__count", model="sale.order", date="date_order",
                       color=1, domain=[["state", "=", "sale"]]),
        "units": tile(env._("Units sold"), "product_uom_qty", model="sale.report", color=2,
                      domain=[["state", "=", "sale"]]),
        "sales_trend": sale(env._("Monthly sales"), "date", "line", 0, 8),
        "sales_team": sale(env._("Sales by team"), "team_id", "doughnut", 1, 4),
        "customers": sale(env._("Top customers"), "partner_id", "horizontal", 3),
        "products": sale(env._("Top products"), "product_id", "bar", 1),
        "purchases": tile(env._("Purchases by vendor"), "untaxed_total", "partner_id", "horizontal",
                          2, model="purchase.report", date="date_order",
                          domain=[["state", "in", ["purchase", "done"]]]),
        "contacts": tile(env._("Contacts by country"), "__count", "country_id", "bar",
                         model="res.partner", date="create_date"),
        "inventory": tile(env._("Stock by product"), "quantity", "product_id", "horizontal",
                          1, model="stock.quant", date="", domain=[["location_id.usage", "=", "internal"]]),
        "stores": tile(env._("Daily sales by store"), "sales", "store_id", "bar",
                       model="store.family.daily.sales"),
        "ep_sales": pulse(env._("Sales amount"), "sales_amount"),
        "ep_units": pulse(env._("Units sold"), "units_sold", color=1),
        "ep_profit": pulse(env._("Sales profit"), "profit_amount", color=2),
        "ep_trend": pulse(env._("Monthly sales"), "sales_amount", "date", "area", 0, 8),
        "ep_locations": pulse(env._("Sales by location"), "sales_amount", "location_id", "doughnut", 1, 4),
        "ep_products": pulse(env._("Top products"), "sales_amount", "product_id", "horizontal", 3),
    }


def templates(env, sources):
    charts = presets(env)
    result = []
    for name, keys in [
        (env._("Finance"), "income expenses profit trend expense_mix cashflow cash payable"),
        (env._("Sales"), "sales orders units sales_trend sales_team customers products"),
        ("Enterprise Pulse", "ep_sales ep_units ep_profit ep_trend ep_locations stores ep_products"),
    ]:
        items = [charts[key] for key in keys.split()]
        if all(item["model"] in sources and all(
            field in env[item["model"]]._fields and env[item["model"]]._has_field_access(env[item["model"]]._fields[field], "read")
            for field in (item["measure"], item["group"], item["date"])
            if field and field != "__count" and field not in LEDGER
        ) for item in items):
            result.append({"name": name, "tiles": items})
    return result
