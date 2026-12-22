/** @odoo-module **/

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { Domain } from "@web/core/domain";
import { DomainSelector } from "@web/core/domain_selector/domain_selector";
import { _t } from "@web/core/l10n/translation";
import { useOwnedDialogs, useService } from "@web/core/utils/hooks";
import { FieldDirectory, LensPicker, fieldChoices, sourceChoices } from "./fields";
import { COLORS, PERIODS, LensChart, MODEL, clone, message } from "./plot";

export class ChartEditor extends Component {
    static template = "lens_dashboard.Editor";
    static components = { Dialog, DomainSelector, LensChart, LensPicker };
    props = useProps({
        sources: t.object(), filters: t.object(), tile: t.object().optional(),
        close: t.function(), save: t.function(),
    });
    colors = COLORS;
    periods = { board: _t("Dashboard period"), ...PERIODS };
    intervals = { day: _t("Day"), week: _t("Week"), month: _t("Month"), quarter: _t("Quarter"), year: _t("Year") };
    aggregates = { sum: _t("Sum"), avg: _t("Average"), min: _t("Minimum"), max: _t("Maximum"), count_distinct: _t("Count distinct") };
    kinds = {
        bar: [_t("Columns"), "bar_chart"], horizontal: [_t("Bars"), "format_align_left"],
        line: [_t("Line"), "show_chart"], area: [_t("Area"), "area_chart"],
        doughnut: [_t("Doughnut"), "circle"], pie: [_t("Pie"), "pie_chart"],
        kpi: [_t("KPI"), "tag"], table: [_t("Table"), "table"],
    };

    setup() {
        this.orm = useService("orm");
        this.addDialog = useOwnedDialogs();
        this.cache = new Map();
        this.sources = sourceChoices(this.props.sources);
        this.sequence = 0;
        const model = this.props.tile?.model || (this.props.sources["sale.order"] ? "sale.order" : "res.partner");
        this.state = proxy({
            tile: { model }, info: null, loading: false, prompt: "", error: "",
            ready: false, saving: false, asking: false, invalidFilter: false, advanced: false,
        });
        onWillStart(() => this.loadSource(model, this.props.tile));
    }

    async loadSource(model, existing = null) {
        const sequence = ++this.sequence;
        this.state.error = "";
        this.state.loading = true;
        this.state.ready = false;
        this.state.invalidFilter = false;
        this.state.info = null;
        const { title, color } = this.tile;
        this.state.tile = { model, title, color };
        try {
            if (!this.cache.has(model)) {
                this.cache.set(model, await this.orm.call(MODEL, "get_source_fields", [model]));
            }
            if (sequence !== this.sequence) {
                return;
            }
            const info = this.cache.get(model);
            this.options = Object.fromEntries(["measures", "groups", "dates", "distinct"].map(
                (mode) => [mode, fieldChoices(info, mode)]
            ));
            this.state.info = info;
            this.state.tile = existing ? clone(existing) : {
                ...this.defaults(model), title: title || "", color: color ?? 0,
            };
            this.state.advanced = this.tile.domain.length > 0 || this.tile.period !== "board";
        } catch (err) {
            if (sequence === this.sequence) {
                this.state.error = message(err);
            }
        } finally {
            if (sequence === this.sequence) {
                this.state.loading = false;
            }
        }
    }

    defaults(model) {
        const info = this.info;
        const group = [info.date, "state", "name"].find((key) => info.groups[key]) ||
            Object.keys(info.groups)[0] || "";
        const sales = model === "sale.order" && info.measures.amount_total && info.fields.state?.searchable;
        return {
            title: "", model, measure: sales ? "amount_total" : "__count", agg: "sum",
            group, kind: group ? "bar" : "kpi", domain: sales ? [["state", "=", "sale"]] : [],
            date: info.date, interval: "month", period: "board",
            width: 6, height: 2, color: 0, limit: 10,
        };
    }

    get tile() {
        return this.state.tile;
    }

    get info() {
        return this.state.info;
    }

    get title() {
        return this.props.tile ? _t("Edit chart") : _t("New chart");
    }

    get autoTitle() {
        const metric = this.tile.agg === "count_distinct"
            ? _t("Distinct %s", this.info.distinct[this.tile.measure] || "")
            : this.info.measures[this.tile.measure] || "";
        if (this.tile.kind === "kpi") {
            return this.tile.measure === "__count" ? this.props.sources[this.tile.model]?.label : metric;
        }
        return _t("%s by %s", metric, this.info?.groups[this.tile.group] || "");
    }

    get preview() {
        return { ...this.tile, title: (this.tile.title.trim() || this.autoTitle).slice(0, 120) };
    }

    get domain() {
        return new Domain(this.tile.domain).toString();
    }

    get ledger() {
        return this.tile.measure.startsWith("@");
    }

    openFields() {
        this.addDialog(FieldDirectory, {
            source: this.sources.find((item) => item.value === this.tile.model),
            info: this.info, ledger: this.ledger, select: (role, key) => this.selectField(role, key),
        });
    }

    selectField(role, key) {
        if (role === "groups") {
            if (this.tile.kind === "kpi") {
                this.selectKind("bar");
            }
            // Follow the date row unless the user chose a separate filter or disabled it.
            if (!this.ledger && this.info.dates[key] && this.tile.date &&
                (this.tile.date === this.tile.group || this.tile.date === this.info.date)) {
                this.tile.date = key;
            }
            this.tile.group = key;
        } else if (role === "dates") {
            this.tile.date = key;
            this.state.advanced = true;
        } else {
            this.tile.measure = key;
            if (role === "distinct") {
                this.tile.agg = "count_distinct";
            } else if (this.ledger || key === "__count" || this.tile.agg === "count_distinct") {
                this.tile.agg = "sum";
            }
            if (this.ledger) {
                this.tile.date = "date";
            }
        }
    }

    changeCalculation(ev) {
        this.tile.agg = ev.target.value;
        const distinct = this.tile.agg === "count_distinct";
        if (distinct && !this.info.distinct[this.tile.measure]) {
            this.tile.measure = this.info.distinct.id ? "id" : Object.keys(this.info.distinct)[0];
        } else if (!distinct && !this.info.measures[this.tile.measure]) {
            this.tile.measure = this.options.measures.find((option) => option.type)?.value || "__count";
        }
    }

    updateDomain(value) {
        try {
            this.tile.domain = new Domain(value).toList();
            this.state.invalidFilter = false;
        } catch {
            this.state.invalidFilter = true;
        }
    }

    selectKind(kind) {
        const wasKpi = this.tile.kind === "kpi";
        this.tile.kind = kind;
        if (kind === "kpi") {
            this.tile.width = 4;
            this.tile.height = 1;
        } else if (wasKpi) {
            this.tile.width = 6;
            this.tile.height = 2;
            this.tile.group ||= this.defaults(this.tile.model).group;
        }
    }

    async suggest() {
        if (!this.state.prompt.trim() || this.state.asking) {
            return;
        }
        this.state.asking = true;
        this.state.error = "";
        try {
            const tile = await this.orm.call(MODEL, "suggest_chart", [this.state.prompt]);
            await this.loadSource(tile.model, tile);
        } catch (err) {
            this.state.error = message(err);
        } finally {
            this.state.asking = false;
        }
    }

    async save() {
        if (!this.state.ready || this.state.saving || !this.info || this.state.invalidFilter) {
            return;
        }
        this.state.saving = true;
        try {
            await this.props.save(clone(this.preview));
            this.props.close();
        } catch (err) {
            this.state.error = message(err);
        } finally {
            this.state.saving = false;
        }
    }
}

export class BoardEditor extends Component {
    static template = "lens_dashboard.BoardEditor";
    static components = { Dialog };
    props = useProps({ close: t.function(), save: t.function(), name: t.string(), edit: t.boolean() });

    setup() {
        this.state = proxy({ name: this.props.name, error: "", busy: false });
    }

    get title() {
        return this.props.edit ? _t("Rename dashboard") : _t("New dashboard");
    }

    async save() {
        if (!this.state.name.trim() || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.save(this.state.name.trim());
            this.props.close();
        } catch (err) {
            this.state.error = message(err);
        } finally {
            this.state.busy = false;
        }
    }
}
