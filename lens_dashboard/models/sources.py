"""Source names and field capabilities for the dashboard editor."""
import re

from .catalog import DEFAULT_DATES, ledger_labels

DATES = ("date", "datetime")
NUMBERS = ("integer", "float", "monetary")
DIMENSIONS = DATES + ("selection", "char", "boolean", "many2one", "many2many", "text")
# Settings, sessions, credentials and the dashboard definitions are not data sources.
PRIVATE_MODELS = {
    "account.root", "account.code.mapping",  # virtual helpers that reject standalone searches
    "ir.config_parameter", "ir.mail_server", "ir.attachment", "ir.default", "ir.logging",
    "ir.profile", "fetchmail.server", "payment.token", "iap.account", "mail.ice.server",
    "res.device", "res.device.log", "mail.push.device", "bus.bus", "bus.presence",
}
PRIVATE_PREFIXES = ("_", "lens.", "auth_", "res.users.apikeys", "res.users.settings")
PRIVATE_FIELD = re.compile(r"(^|_)(password|passwd|secret|token|api_key|apikey|private_key|totp|access_key)(_|$)")
PULSE_MODELS = {
    "enterprise.store", "enterprise.product.family", "enterprise.department", "time.period",
    "inventory.flow", "inventory.policy.params", "inventory.stock.snapshot", "stockout.observation",
    "sales.daily.aggregate", "sales.time.series", "sales.forecast.window", "store.family.daily.sales",
    "commercial.context", "weather.context", "supply.risk.profile", "supplier.monthly.kpi",
    "source.dataset", "source.field.mapping", "data.quality.flag", "product.supplier.info",
}


def readable_source(env, name):
    if (not isinstance(name, str) or name not in env or name.startswith(PRIVATE_PREFIXES)
            or name in PRIVATE_MODELS):
        return False
    model = env[name]
    if model._abstract or model._transient or not model.has_access("read"):
        return False
    if name == "account.move.line":
        return env.user.has_group("account.group_account_readonly") or env.user.has_group("account.group_account_manager")
    return True


def friendly_names(env):
    # Some extensions replace the built-in description of the model they inherit.
    return {
        "sale.order": env._("Sales Orders"),
        "sale.order.line": env._("Sales Order Lines"),
        "sale.report": env._("Sales Analysis"),
        "purchase.order": env._("Purchase Orders"),
        "purchase.order.line": env._("Purchase Order Lines"),
        "purchase.report": env._("Purchase Analysis"),
        "account.move": env._("Invoices, Bills and Journal Entries"),
        "account.move.line": env._("Journal Items"),
        "account.analytic.line": env._("Analytic Entries"),
        "account.payment": env._("Payments"),
        "account.invoice.report": env._("Invoice Analysis"),
        "product.product": env._("Product Variants"),
        "product.template": env._("Products"),
        "product.category": env._("Product Categories"),
        "res.partner": env._("Contacts, Customers and Vendors"),
        "res.company": env._("Companies"),
        "stock.picking": env._("Transfers and Deliveries"),
        "stock.move": env._("Stock Moves"),
        "stock.move.line": env._("Stock Move Lines"),
        "stock.quant": env._("Stock on Hand"),
        "stock.warehouse": env._("Warehouses"),
        "stock.location": env._("Stock Locations"),
        "enterprise.store": env._("Stores"),
        "enterprise.product.family": env._("Product Families"),
        "enterprise.department": env._("Operating Departments"),
        "time.period": env._("Reporting Periods"),
        "inventory.flow": env._("Inventory Flows"),
        "inventory.policy.params": env._("Replenishment Policies"),
        "inventory.stock.snapshot": env._("Inventory Snapshots"),
        "stockout.observation": env._("Stockouts"),
        "sales.daily.aggregate": env._("Daily Sales Totals"),
        "sales.time.series": env._("Sales History"),
        "sales.forecast.window": env._("Sales Forecast Periods"),
        "store.family.daily.sales": env._("Daily Sales by Store and Product Family"),
        "commercial.context": env._("Commercial Events and Promotions"),
        "weather.context": env._("Weather History"),
        "supply.risk.profile": env._("Supply Risk Profiles"),
        "supplier.monthly.kpi": env._("Monthly Supplier KPIs"),
        "source.dataset": env._("Source Datasets"),
        "source.field.mapping": env._("Field Mappings"),
        "data.quality.flag": env._("Data Quality Issues"),
        "product.supplier.info": env._("Product Supplier Details"),
    }


def catalog(env):
    names = [name for name in env.registry if readable_source(env, name)]
    pinned = set(env["lens.source"].search([]).mapped("model"))
    labels = {}
    if env["ir.model"].has_access("read"):
        labels = {m.model: m.name for m in env["ir.model"].search_fetch(
            [("model", "in", names)], ["model", "name"],
        )}
    labels.update(friendly_names(env))
    sections = {
        "sale": env._("Sales"), "purchase": env._("Purchases"), "stock": env._("Inventory"),
        "product": env._("Products"), "account": env._("Accounting"), "hr": env._("Employees"),
        "pos": env._("Point of Sale"), "res": env._("Contacts and Settings"),
        "mrp": env._("Manufacturing"), "project": env._("Projects"), "ir": env._("Technical"),
        "mail": env._("Messaging"), "crm": "CRM",
    }
    result = {}
    for name in names:
        model = env[name]
        label = labels.get(name) or model._description or name
        label = re.sub(r"^Enterprise Pulse[: ]+| Extension$", "", label).strip()
        prefix = name.split(".", 1)[0]
        section = "Enterprise Pulse" if name in PULSE_MODELS else sections.get(prefix)
        result[name] = {
            "label": label, "table": model._table, "pinned": name in pinned,
            "section": section or (model._original_module or prefix).replace("_", " ").title(),
        }
    return result


def uses_company_currency(model, field):
    # Analysis views already convert their amounts. Contacts and users get the
    # currency from their company or the current one for shared records.
    return model._name in ("sale.report", "purchase.report") or (
        model._name in ("res.partner", "res.users") and field.get_currency_field(model) == "currency_id"
    )


def metadata(model):
    name = model._name
    measures = {"__count": model.env._("Record count")}
    groups, dates, fields = {}, {}, {}
    if name == "account.move.line":
        measures.update(ledger_labels(model.env))
    attributes = ["string", "type", "relation", "store", "searchable", "groupable"]
    for key, info in model.fields_get(attributes=attributes).items():
        if key not in model._fields or PRIVATE_FIELD.search(key):
            continue
        field = model._fields[key]
        fields[key] = info
        label = info["string"]
        if field.type in DATES and info.get("searchable"):
            dates[key] = label
        if field.company_dependent or not info.get("groupable"):
            continue
        if field.type == "monetary" and not uses_company_currency(model, field):
            currency = model._fields.get(field.get_currency_field(model))
            if currency and model._has_field_access(currency, "read") and currency._description_searchable:
                measures[key] = label
        elif field.type in NUMBERS and key != "id":
            measures[key] = label
        if field.type in DIMENSIONS + NUMBERS:
            groups[key] = label
    default = DEFAULT_DATES.get(name)
    if default is None:
        default = next((f for f in ("date", "date_order", "create_date") if f in dates), "")
    return {
        "fields": fields, "measures": measures, "groups": groups, "dates": dates,
        "distinct": {k: v for k, v in groups.items() if fields[k]["type"] != "many2many"},
        "date": default if default in dates else "",
    }
