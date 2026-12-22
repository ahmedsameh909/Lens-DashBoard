/** @odoo-module **/

import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";

export const COLORS = ["#047f80", "#4666d9", "#e58a37", "#9461bc", "#ce5364", "#2686b2"];
export const PERIODS = {
    today: _t("Today"), week: _t("This week"), month: _t("This month"),
    quarter: _t("This quarter"), year: _t("This year"), "3m": _t("Last 3 months"),
    "6m": _t("Last 6 months"), "12m": _t("Last 12 months"), all: _t("All dates"),
};
export const MODEL = "lens.dashboard";
export const clone = (obj) => JSON.parse(JSON.stringify(obj));

export function message(error) {
    return error.data?.message || error.message || _t("Unable to load chart.");
}

export class LensPlot extends Component {
    static template = "lens_dashboard.Plot";
    static props = {
        tile: Object, result: Object, open: { type: Function, optional: true },
    };

    setup() {
        this.canvas = useRef("canvas");
        this.locale = user.lang?.replace("_", "-") || "en-US";
        useEffect((canvas) => {
            if (canvas) {
                const chart = new Chart(canvas, this.config());
                return () => chart.destroy();
            }
        }, () => [this.canvas.el, this.props.result, this.props.tile.kind, this.props.tile.color]);
    }

    get points() {
        return this.props.result.points;
    }

    get kind() {
        const { kind } = this.props.tile;
        if (kind !== "kpi" && this.points.every((point) => point.value === 0)) {
            return "table";
        }
        // Pie areas have no meaningful sign or all-zero representation.
        if (["pie", "doughnut"].includes(kind) &&
            (this.points.some((p) => p.value < 0) || !this.points.some((p) => p.value))) {
            return "horizontal";
        }
        return kind;
    }

    format(value, compact = false) {
        const { currency, decimals } = this.props.result;
        const options = { maximumFractionDigits: decimals };
        if (currency && !compact) {
            Object.assign(options, { style: "currency", currency, minimumFractionDigits: decimals });
        }
        if (compact) {
            Object.assign(options, { notation: "compact", maximumFractionDigits: 1 });
        }
        return new Intl.NumberFormat(this.locale, options).format(value);
    }

    config() {
        const tile = this.props.tile;
        const kind = this.kind;
        const round = ["pie", "doughnut"].includes(kind);
        const line = ["line", "area"].includes(kind);
        const horizontal = kind === "horizontal";
        const color = COLORS[tile.color];
        const values = this.points.map((p) => p.value);
        const labels = this.points.map((p) => p.label);
        const axisTitle = (text) => ({
            display: true, text, color: "#516880", font: { size: 11, weight: "bold" },
        });
        const category = {
            title: axisTitle(this.props.result.group),
            grid: { display: false }, border: { display: false },
            ticks: {
                maxRotation: 0, autoSkip: true, maxTicksLimit: horizontal ? 12 : 8,
                callback: (index) => {
                    const text = labels[index];
                    const max = horizontal ? 18 : 12;
                    return text?.length > max ? text.slice(0, max) + "…" : text;
                },
            },
        };
        const scale = {
            title: axisTitle(this.props.result.measure),
            border: { display: false }, beginAtZero: !line,
            grid: { color: "#ebeff4" },
            ticks: { maxTicksLimit: 6, callback: (n) => this.format(n, true) },
        };
        return {
            type: round ? kind : line ? "line" : "bar",
            data: {
                labels,
                datasets: [{
                    data: values, label: this.props.result.measure,
                    borderColor: line ? color : "#fff", borderWidth: line ? 2.5 : round ? 2 : 0,
                    backgroundColor: round ? values.map((_, i) => COLORS[(tile.color + i) % COLORS.length])
                        : line ? color + "20" : values.map((v) => v < 0 ? "#ce5364" : color),
                    borderRadius: line || round ? 0 : 5, maxBarThickness: 38,
                    pointBackgroundColor: color, pointRadius: values.length > 45 ? 0 : 3,
                    fill: kind === "area", cubicInterpolationMode: "monotone",
                }],
            },
            options: {
                responsive: true, maintainAspectRatio: false, animation: false,
                indexAxis: horizontal ? "y" : "x", color: "#657389",
                interaction: { mode: "nearest", intersect: true },
                onClick: (_, hits) => {
                    if (hits.length) {
                        this.props.open?.(this.points[hits[0].index].domain);
                    }
                },
                scales: round ? {} : horizontal ? { x: scale, y: category } : { x: category, y: scale },
                plugins: {
                    legend: { display: round && labels.length <= 12, position: "bottom",
                        labels: { boxWidth: 9, boxHeight: 9, usePointStyle: true, padding: 12 } },
                    tooltip: {
                        padding: 12, backgroundColor: "#182942", displayColors: false,
                        callbacks: { label: (ctx) => ctx.dataset.label + " · " + this.format(ctx.raw) },
                    },
                },
            },
        };
    }
}

export class LensChart extends Component {
    static template = "lens_dashboard.Chart";
    static components = { LensPlot };
    static props = {
        tile: Object, filters: Object, refresh: Number, preview: { type: Boolean, optional: true },
        onReady: { type: Function, optional: true }, slots: { type: Object, optional: true },
    };
    periods = PERIODS;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ result: null, error: "" });
        useEffect(() => {
            let active = true;
            this.state.error = "";
            this.state.result = null;
            this.props.onReady?.(false);
            const timeout = setTimeout(async () => {
                try {
                    const result = await this.orm.call(MODEL, "get_chart", [this.props.tile], this.props.filters);
                    if (active) {
                        this.state.result = result;
                        this.props.onReady?.(true);
                    }
                } catch (error) {
                    if (active) {
                        this.state.error = message(error);
                    }
                }
            }, this.props.preview ? 280 : 0);
            return () => {
                active = false;
                clearTimeout(timeout);
            };
        }, () => {
            const { width, height, title, color, ...query } = this.props.tile;
            return [JSON.stringify(query), JSON.stringify(this.props.filters), this.props.refresh];
        });
    }

    get notes() {
        const period = this.props.tile.period;
        const notes = [...this.state.result.notes];
        if (period !== "board" && this.props.tile.date) {
            notes.unshift(PERIODS[period]);
        }
        if (this.state.result.currency && this.props.tile.kind !== "kpi" &&
            !notes.some((note) => note.includes(this.state.result.currency))) {
            notes.unshift(this.state.result.currency);
        }
        return notes.join(" · ");
    }

    open(domain) {
        if (this.props.preview || !this.state.result) {
            return;
        }
        const { title, model } = this.props.tile;
        this.action.doAction({
            type: "ir.actions.act_window", name: title, res_model: model,
            views: [[false, "list"], [false, "form"]], domain: domain || this.state.result.domain,
            target: "current",
        });
    }
}
