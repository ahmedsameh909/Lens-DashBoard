from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from ..models.catalog import presets


@tagged("post_install", "-at_install")
class TestLensDashboard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user, cls.other = cls.env["res.users"].with_context(no_reset_password=True).create([
            {"name": login, "login": login,
             "group_ids": [Command.set([cls.env.ref("base.group_user").id])]}
            for login in ("lens_first", "lens_second")
        ])
        cls.lens = cls.env["lens.dashboard"].with_user(cls.user)
        cls.charts = presets(cls.env)

    def test_private_boards(self):
        board = self.lens.create({"name": "Mine", "tiles": []})
        board.write({"tiles": [self.charts["contacts"]]})
        self.assertEqual(self.lens.get_home()["boards"][0]["tiles"], [self.charts["contacts"]])
        self.assertFalse(self.lens.with_user(self.other).get_home()["boards"])
        with self.assertRaises(AccessError):
            board.with_user(self.other).write({"name": "Not mine"})
        with self.assertRaises(AccessError):
            self.lens.with_user(self.env.ref("base.public_user")).get_home()
        board.write({"tiles": []})
        self.assertFalse(board.tiles)

    def test_grouping_and_drill_down(self):
        country = self.env.ref("base.eg")
        partners = self.env["res.partner"].create([
            {"name": name, "country_id": country.id} for name in ("Lens Alice", "Lens Bob")
        ])
        chart = dict(self.charts["contacts"], domain=[["id", "in", partners.ids]])
        result = self.lens.get_chart(chart, period="all")
        self.assertEqual(len(result["points"]), 1)
        point = result["points"][0]
        self.assertEqual(point["value"], 2)
        self.assertEqual(self.lens.env["res.partner"].search(point["domain"]), partners)
        chart["domain"] = [["id", "=", -1]]
        self.assertFalse(self.lens.get_chart(chart)["points"])

    def test_company_and_time_scope(self):
        second = self.env["res.company"].create({"name": "Lens second"})
        self.user.write({"company_ids": [Command.link(second.id)]})
        scoped = self.lens.with_context(allowed_company_ids=[self.env.company.id, second.id], tz="Asia/Tokyo")
        chart = dict(self.charts["contacts"], kind="kpi")
        data = scoped.get_chart(chart, period="custom", start="2026-02-01", end="2026-02-28")
        self.assertIn(("create_date", ">=", "2026-01-31 15:00:00"), data["domain"])
        self.assertIn(("create_date", "<", "2026-02-28 15:00:00"), data["domain"])
        self.assertIn(("company_id", "in", [self.env.company.id, False]), data["domain"])
        scoped.create({"name": "First company"})
        self.assertFalse(scoped.with_company(second).get_home()["boards"])

    def test_rejected_requests(self):
        for changes in [
            {"measure": "not_a_column"}, {"measure": "@cash"}, {"interval": "forever"},
            {"group": "unknown"}, {"agg": "other"}, {"limit": 0},
            {"domain": [["invalid", "=", True]]}, {"domain": [["id", "any", []]]},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                self.lens.get_chart(dict(self.charts["contacts"], **changes))
        with self.assertRaises(ValidationError):
            self.lens.get_chart(self.charts["contacts"], "custom", "2026-02-28", "2026-02-01")
        for name in ("ir.config_parameter", "account.move.line", "nonexistent.model"):
            with self.assertRaises(AccessError):
                self.lens.get_chart(dict(self.charts["contacts"], model=name))
        with self.assertRaises(AccessError):
            self.lens.suggest_chart("أرباح آخر 6 شهور")

    def test_additional_sources(self):
        model = self.env["ir.model"]._get("res.country")
        with self.assertRaises(AccessError):
            self.lens.env["lens.source"].create({"model_id": model.id})
        extra = self.env["lens.source"].create({"model_id": model.id})
        self.assertTrue(self.lens.get_home()["sources"]["res.country"]["pinned"])
        extra.unlink()
        self.assertFalse(self.lens.get_home()["sources"]["res.country"]["pinned"])

    def test_automatic_sources_and_readable_fields(self):
        sources = self.lens.get_home()["sources"]
        self.assertNotIn("fields", sources["res.country"])
        self.assertEqual(sources["res.country"]["table"], "res_country")
        info = self.lens.get_source_fields("res.partner")
        self.assertIn("child_ids", info["fields"])
        self.assertNotIn("child_ids", info["measures"])
        self.assertEqual(info["fields"]["country_id"]["relation"], "res.country")
        self.assertIn("country_id", info["groups"])
        self.assertIn("create_date", info["dates"])
        self.assertNotIn("password", self.lens.get_source_fields("res.users")["fields"])
        for name in ("ir.config_parameter", "account.move.line", "res.config.settings",
                     "res.users.apikeys", "nonexistent.model", "lens.dashboard"):
            self.assertNotIn(name, sources)
            with self.assertRaises(AccessError):
                self.lens.get_source_fields(name)
        with self.assertRaises(AccessError):
            self.lens.with_user(self.env.ref("base.public_user")).get_source_fields("res.partner")

    def test_distinct_and_grouping(self):
        partners = self.env["res.partner"].create([
            {"name": "Lens North", "country_id": self.env.ref("base.eg").id},
            {"name": "Lens South", "country_id": self.env.ref("base.eg").id},
        ])
        tile = dict(self.charts["contacts"], domain=[["id", "in", partners.ids]],
                    measure="country_id", agg="count_distinct")
        data = self.lens.get_chart(tile, period="all")
        self.assertEqual([(p["value"], p["count"]) for p in data["points"]], [(1, 2)])
        with self.assertRaises(ValidationError):
            self.lens.get_chart(dict(tile, agg="sum"))

    def test_optional_pulse_names_and_fields(self):
        if "inventory.flow" not in self.env:
            self.skipTest("Enterprise Pulse is optional")
        lens = self.env["lens.dashboard"].with_user(self.env.ref("base.user_admin")).with_context(lang="en_US")
        sources = lens.get_home()["sources"]
        self.assertEqual(sources["sale.order"]["label"], "Sales Orders")
        self.assertEqual(sources["sale.order"]["table"], "sale_order")
        self.assertEqual(sources["stock.warehouse"]["label"], "Warehouses")
        self.assertEqual(sources["weather.context"]["section"], "Enterprise Pulse")
        self.assertEqual(lens.get_source_fields("inventory.flow")["date"], "flow_date")
        self.assertIn("sales_channel", lens.get_source_fields("sale.order")["groups"])

    def test_local_requests(self):
        from ..models.suggest import suggest
        for text, expected in [
            ("اعرضلي أرباح آخر ٦ شهور", ("@profit", "date", "6m")),
            ("المبيعات حسب العميل", ("price_subtotal", "partner_id", "board")),
            ("vendor payables", ("@payable", "partner_id", "board")),
            ("sales last 3 months", ("price_subtotal", "date", "3m")),
        ]:
            tile = suggest(self.env, text)
            self.assertEqual((tile["measure"], tile["group"], tile["period"]), expected)
        with self.assertRaises(ValidationError):
            suggest(self.env, "xyz")

    def test_available_templates(self):
        lens = self.env["lens.dashboard"].with_user(self.env.ref("base.user_admin"))
        for template in lens.get_home()["templates"]:
            for tile in template["tiles"]:
                with self.subTest(title=tile["title"]):
                    data = lens.get_chart(tile)
                    for point in data["points"]:
                        self.assertEqual(point["count"], lens.env[tile["model"]].search_count(point["domain"]))

    def test_posted_profit_and_balances(self):
        if "account.move.line" not in self.env:
            self.skipTest("Accounting is optional")
        lens = self.env["lens.dashboard"].with_user(self.env.ref("base.user_admin"))
        lines = lens.env["account.move.line"]
        period = {"period": "custom", "start": "2026-01-01", "end": "2026-12-31"}
        tile = self.charts["profit"]
        data = lens.get_chart(tile, **period)
        self.assertIn(("parent_state", "=", "posted"), data["domain"])
        self.assertAlmostEqual(sum(p["value"] for p in data["points"]),
                               -sum(lines.search(data["domain"]).mapped("balance")))
        for key in ("cash", "payable", "receivable"):
            data = lens.get_chart(self.charts[key], **period)
            self.assertNotIn(("date", ">=", period["start"]), data["domain"])
            self.assertIn(("date", "<", date(2027, 1, 1).isoformat()), data["domain"])

    def test_implicit_currency_measure(self):
        if "sale.order" not in self.env:
            self.skipTest("Sales is optional")
        lens = self.env["lens.dashboard"].with_user(self.env.ref("base.user_admin"))
        tile = dict(self.charts["orders"], measure="amount_untaxed")
        data = lens.get_chart(tile, period="all")
        self.assertIn(("currency_id", "=", lens.env.company.currency_id.id), data["domain"])
        self.assertEqual(data["currency"], lens.env.company.currency_id.name)

    def test_optional_pulse_template(self):
        if "sales.daily.aggregate" not in self.env or "store.family.daily.sales" not in self.env:
            self.skipTest("Enterprise Pulse is optional")
        lens = self.env["lens.dashboard"].with_user(self.env.ref("base.user_admin"))
        self.assertIn("Enterprise Pulse", [t["name"] for t in lens.get_home()["templates"]])
        record = self.env["sales.daily.aggregate"].create({
            "date": date(2026, 2, 1), "sales_amount": 732.25, "units_sold": 6, "profit_amount": 150.5,
        })
        chart = dict(self.charts["ep_trend"], domain=[["id", "=", record.id]])
        data = lens.get_chart(chart, period="all")
        self.assertEqual(data["points"][0]["value"], 732.25)

    def test_six_month_series_keeps_inactive_months(self):
        partner = self.env["res.partner"].create({"name": "Lens timeline"})
        lens = self.lens.with_context(tz="Africa/Cairo")
        chart = dict(self.charts["contacts"], kind="line", group="create_date",
                     period="6m", domain=[["id", "=", partner.id]])
        rows = lens.get_chart(chart)["points"]
        self.assertEqual([row["value"] for row in rows], [0, 0, 0, 0, 0, 1])
        for row in rows:
            self.assertEqual(row["value"], lens.env["res.partner"].search_count(row["domain"]))

    def test_sales_bar_date_rows_and_total_column(self):
        if "sale.order" not in self.env:
            self.skipTest("Sales is optional")
        lens = self.env["lens.dashboard"].with_user(self.env.ref("base.user_admin")).with_context(tz="UTC")
        info = lens.get_source_fields("sale.order")
        self.assertIn("date_order", info["groups"])
        self.assertIn("amount_total", info["measures"])
        self.assertNotIn("date_order", info["measures"])
        product = self.env["product.product"].create({"name": "Lens sales test"})
        orders = lens.env["sale.order"].create([
            {"partner_id": lens.env.company.partner_id.id, "date_order": day,
             "order_line": [Command.create({"product_id": product.id, "price_unit": price, "product_uom_qty": 1})]}
            for day, price in [("2026-01-03", 125), ("2026-01-16", 250), ("2026-03-01", 40)]
        ])
        chart = dict(self.charts["orders"], kind="bar", group="date_order", measure="amount_total",
                     domain=[["id", "in", orders.ids]])
        board = lens.create({"name": "Lens sales", "tiles": [chart]})
        period = dict(period="custom", start="2026-01-01", end="2026-03-31")
        data = lens.get_chart(board.tiles[0], **period)
        self.assertEqual(data["group"], info["groups"]["date_order"])
        self.assertEqual(data["measure"], info["measures"]["amount_total"])
        self.assertEqual([p["count"] for p in data["points"]], [2, 0, 1])
        self.assertGreater(data["points"][0]["value"], 0)
        for point in data["points"]:
            rows = orders.search(point["domain"])
            self.assertEqual(point["count"], len(rows))
            self.assertAlmostEqual(point["value"], sum(rows.mapped("amount_total")))
        average = lens.get_chart(dict(chart, agg="avg"), **period)
        self.assertEqual(len(average["points"]), 2)
        self.assertAlmostEqual(average["points"][0]["value"], data["points"][0]["value"] / 2)
        by_customer = lens.get_chart(dict(chart, group="partner_id", measure="amount_untaxed"), **period)
        self.assertEqual(len(by_customer["points"]), 1)
        self.assertAlmostEqual(by_customer["points"][0]["value"], sum(orders.mapped("amount_untaxed")))
