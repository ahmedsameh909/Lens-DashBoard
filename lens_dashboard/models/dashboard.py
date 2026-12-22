import re
from datetime import date, datetime, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.osv import expression

from .catalog import LEDGER, templates
from .sources import DATES, PRIVATE_FIELD, catalog, metadata, readable_source, uses_company_currency
from .suggest import suggest

KINDS = ("bar", "horizontal", "line", "area", "pie", "doughnut", "table", "kpi")
PERIODS = ("today", "week", "month", "quarter", "year", "all", "3m", "6m", "12m")


class LensSource(models.Model):
    _name = "lens.source"
    _description = "Pinned dashboard source"
    _rec_name = "model_id"

    model_id = fields.Many2one("ir.model", required=True, ondelete="cascade")
    model = fields.Char(string="Technical name", related="model_id.model", store=True)
    _sql_constraints = [
        ("unique_model", "unique(model_id)", "This source is already pinned."),
    ]

    @api.constrains("model_id")
    def _check_source(self):
        for source in self:
            if not readable_source(self.env, source.model_id.model):
                raise ValidationError(_("Select a persistent business model."))


class LensDashboard(models.Model):
    _name = "lens.dashboard"
    _description = "Lens Dashboard"
    _order = "id"

    name = fields.Char(required=True, size=100)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company,
                                 readonly=True, ondelete="cascade")
    tiles = fields.Json()

    @api.constrains("company_id", "name")
    def _check_board(self):
        for board in self:
            if board.company_id != self.env.company:
                raise AccessError(_("Switch to the dashboard company first."))
            if not board.name.strip():
                raise ValidationError(_("Enter a dashboard name."))

    @api.constrains("tiles")
    def _check_tiles(self):
        for board in self:
            if board.tiles is False:  # Odoo JSON fields store an empty list as NULL.
                continue
            if not isinstance(board.tiles, list) or len(board.tiles) > 40:
                raise ValidationError(_("A dashboard can contain up to 40 charts."))
            for chart in board.tiles:
                self._check_shape(chart)

    @api.model
    def _check_shape(self, chart):
        if (not isinstance(chart, dict)
                or any(not isinstance(chart.get(key), str) for key in
                       ("model", "title", "measure", "date", "group", "period", "interval", "kind", "agg"))
                or not 1 <= len(chart["title"].strip()) <= 120
                or chart["kind"] not in KINDS
                or chart["agg"] not in ("sum", "avg", "min", "max", "count_distinct")
                or chart["interval"] not in ("day", "week", "month", "quarter", "year")
                or chart["period"] not in (*PERIODS, "board")
                or not isinstance(chart.get("domain"), list) or len(chart["domain"]) > 100
                or any(type(chart.get(key)) is not int or not low <= chart[key] <= high
                       for key, low, high in (("width", 3, 12), ("height", 1, 5),
                                              ("limit", 1, 100), ("color", 0, 5)))):
            raise ValidationError(_("Invalid chart configuration."))

    @api.model
    @api.readonly
    def get_source_fields(self, name):
        self.check_access("read")
        if not readable_source(self.env, name):
            raise AccessError(_("This data source is unavailable."))
        return metadata(self.env[name])

    @api.model
    @api.readonly
    def get_home(self):
        self.check_access("read")
        sources = catalog(self.env)
        company = self.env.company
        return {
            "company": company.name, "company_id": company.id,
            "sources": sources, "templates": templates(self.env, sources),
            "boards": self.search_read([("company_id", "=", company.id), ("create_uid", "=", self.env.uid)],
                                       ["name", "tiles"]),
        }

    @api.model
    @api.readonly
    def suggest_chart(self, prompt):
        self.check_access("read")
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 300:
            raise ValidationError(_("Describe a chart in 1 to 300 characters."))
        chart = suggest(self.env, prompt)
        source = chart["model"]
        if not readable_source(self.env, source):
            raise AccessError(_("This request needs an installed application and access to its data."))
        return chart

    @api.model
    def _period_dates(self, period, start, end):
        today = fields.Date.context_today(self)
        if period == "all":
            return None, None
        if period == "custom":
            try:
                first, last = date.fromisoformat(start), date.fromisoformat(end)
                if date(1900, 1, 1) <= first <= last <= date(9998, 12, 31):
                    return first, last
            except (TypeError, ValueError):
                pass
            raise ValidationError(_("Select a valid start and end date."))
        if period in ("week", "month", "quarter", "year"):
            return fields.Date.start_of(today, period), today
        if period == "today":
            return today, today
        if period in PERIODS and period.endswith("m"):
            return today.replace(day=1) - relativedelta(months=int(period[:-1]) - 1), today
        raise ValidationError(_("Unknown reporting period."))

    @api.model
    def _filters(self, model, domain):
        # Only literal conditions on readable fields. No eval, arbitrary subqueries or model dispatch.
        for term in domain:
            if term in ("&", "|", "!"):
                continue
            if (not isinstance(term, (tuple, list)) or len(term) != 3
                    or not isinstance(term[0], str) or not re.fullmatch(r"\w+(\.\w+){0,2}", term[0])
                    or term[1] not in ("=", "!=", ">", ">=", "<", "<=", "in", "not in",
                                       "ilike", "not ilike", "like", "not like", "=like", "=ilike")
                    or (term[1] in ("in", "not in")) != isinstance(term[2], list)):
                raise ValidationError(_("Use a simple field comparison in each filter."))
            values = term[2] if isinstance(term[2], list) else [term[2]]
            if len(values) > 500 or any(not isinstance(v, (int, float, str)) for v in values):
                raise ValidationError(_("Invalid filter value."))
            source = model
            path = term[0].split(".")
            for index, name in enumerate(path):
                field = source._fields.get(name)
                if not field or PRIVATE_FIELD.search(name) or not field._description_searchable:
                    raise ValidationError(_("Choose a searchable field."))
                source.check_field_access_rights("read", [name])
                if index < len(path) - 1:
                    if field.type != "many2one":
                        raise ValidationError(_("Only many-to-one paths can be followed."))
                    source = self.env[field.comodel_name]
                    source.check_access("read")
        try:
            return expression.normalize_domain(domain)
        except (ValueError, AssertionError):
            raise ValidationError(_("Invalid filters.")) from None

    @api.model
    def _query(self, model, chart, period, start, end):
        company = self.env.company
        measure = chart["measure"]
        base, notes = [], []
        if "company_id" in model._fields and model._fields["company_id"]._description_searchable:
            base.append(("company_id", "in", [company.id, False]))
        elif model._name == "res.company":
            base.append(("id", "=", company.id))
        sign, cumulative, monetary = 1, False, False
        date_key = chart["date"]
        if measure in LEDGER:
            types, sign, cumulative = LEDGER[measure]
            base += [("parent_state", "=", "posted"), ("account_id.account_type", "in", types)]
            field_spec, monetary, date_key = "balance:sum", True, "date"
            notes.append(_("Posted entries"))
            if cumulative and chart["kind"] != "kpi" and model._fields[chart["group"]].type in DATES:
                raise ValidationError(_("Group balances by account or partner. Use cash movement for a time series."))
        elif measure == "__count":
            field_spec = "__count"
        else:
            field_spec = measure + ":" + chart["agg"]
            field = model._fields[measure]
            monetary = field.type == "monetary" and chart["agg"] != "count_distinct"
            if monetary and not uses_company_currency(model, field):
                currency = field.get_currency_field(model)
                if not currency or currency not in model._fields or not model._fields[currency]._description_searchable:
                    raise ValidationError(_("This measure has no currency field."))
                base.append((currency, "=", company.currency_id.id))
                if currency != "company_currency_id":
                    notes.append(_("%s only", company.currency_id.name))
        first, last = self._period_dates(period, start, end)
        if cumulative:
            first, last = None, last or fields.Date.context_today(self)
            notes.append(_("Balance through %s", last.isoformat()))
        if date_key:
            zone = pytz.timezone(self.env.context.get("tz") or self.env.user.tz or "UTC")

            def boundary(day):
                if model._fields[date_key].type == "date":
                    return day.isoformat()
                local = zone.localize(datetime.combine(day, datetime.min.time()))
                return fields.Datetime.to_string(local.astimezone(pytz.utc).replace(tzinfo=None))

            if first:
                base.append((date_key, ">=", boundary(first)))
            if last:
                base.append((date_key, "<", boundary(last + timedelta(days=1))))
        else:
            notes.append(_("No date filter"))
        domain = expression.AND([base, self._filters(model, chart["domain"])])
        # Odoo generates each missing bucket's label and drill-down domain in the
        # user's timezone. Only fill bounded additive series, never fake averages.
        fill = False
        if (date_key and first and last and chart["kind"] != "kpi" and chart["group"] == date_key
                and chart["interval"] in ("month", "quarter", "year")
                and (field_spec == "__count" or field_spec.endswith(":sum"))):
            months = (last.year - first.year) * 12 + last.month - first.month
            if months >= 365 * {"month": 1, "quarter": 3, "year": 12}[chart["interval"]]:
                raise ValidationError(_("More than 365 periods. Choose a shorter range or a larger interval."))
            if model._fields[date_key].type == "datetime":
                first = datetime.combine(first, datetime.min.time())
                last = datetime.combine(last, datetime.min.time())
            fill = {"fill_from": first, "fill_to": last}
        return domain, field_spec, sign, monetary, notes, fill

    @api.model
    @api.readonly
    def get_chart(self, chart, period="12m", start=False, end=False):
        self._check_shape(chart)
        name = chart["model"]
        self.check_access("read")
        if not readable_source(self.env, name):
            raise AccessError(_("This data source is unavailable."))
        model = self.env[name].with_context(
            allowed_company_ids=[self.env.company.id], fill_temporal=False,
            tz=self.env.context.get("tz") or self.env.user.tz or "UTC",
        )
        model.check_access("read")
        meta = metadata(model)
        measure = chart["measure"]
        group = "" if chart["kind"] == "kpi" else chart["group"]
        measures = meta["distinct"] if chart["agg"] == "count_distinct" else meta["measures"]
        if (measure not in measures or (chart["date"] and chart["date"] not in meta["dates"])
                or (chart["kind"] != "kpi" and group not in meta["groups"])):
            raise ValidationError(_("Check the measure, date and grouping fields."))
        if chart["period"] != "board":
            period = chart["period"]
        domain, spec, sign, monetary, notes, fill = self._query(model, chart, period, start, end)
        dated = group in meta["dates"]
        dimension = group + ":" + chart["interval"] if dated else group
        value_key = spec.split(":")[0]
        # The group label and aggregate must not overwrite each other in read_group.
        if group == value_key:
            value_key = "lens_metric"
            spec = f"{value_key}:{spec.split(':')[1]}({group})"
        limit = 365 if dated else chart["limit"]
        order = None
        if group and not dated:
            order = value_key + (" DESC" if sign == 1 else " ASC") + " NULLS LAST"
        if fill:
            # Odoo 18 returns local, naive group keys. Keep the generated keys
            # naive too, and localize once when formatting each drill-down domain.
            aggregates = {"__count": "__count", value_key: spec}
            raw = model._read_group(domain, [dimension], list(aggregates.values()),
                                    order=dimension, limit=limit + 1)
            rows = [dict(zip([dimension, *aggregates], values)) for values in raw]
            if rows:
                rows = model.with_context(tz=False)._read_group_fill_temporal(
                    rows, [dimension], aggregates, **fill,
                )
                for row in rows:
                    row["__domain"] = domain
                model._read_group_format_result(rows, [dimension])
        else:
            rows = model.read_group(domain, [spec], [dimension] if group else [],
                                    lazy=False, orderby=order, limit=limit + 1)
        if not any(row["__count"] for row in rows):
            rows = []
        choices = {}
        if group and model._fields[group].type == "selection":
            choices = dict(model._fields[group]._description_selection(model.env))
        if len(rows) > limit:
            if dated:
                raise ValidationError(_("More than 365 periods. Choose a shorter range or a larger interval."))
            notes.append(_("Top %s", limit))
        points = []
        for row in rows[:limit]:
            value = row.get(dimension)
            if not group:
                label = measures[measure]
            elif isinstance(value, (list, tuple)):
                label = value[1]
            elif model._fields[group].type == "boolean":
                label = _("Yes") if value else _("No")
            else:
                label = choices.get(value) or (_("Unspecified") if value is False or value is None or value == "" else value)
            points.append({"label": str(label), "value": sign * (row[value_key] or 0),
                           "count": row["__count"], "domain": row["__domain"]})
        currency = self.env.company.currency_id
        return {"points": points, "domain": domain, "notes": notes,
                "currency": currency.name if monetary else False,
                "decimals": currency.decimal_places if monetary else 2,
                "group": meta["groups"].get(group, ""), "measure": measures[measure]}
