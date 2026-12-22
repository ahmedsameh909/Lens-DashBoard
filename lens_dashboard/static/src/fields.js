/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { SelectMenu } from "@web/core/select_menu/select_menu";

const compare = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
const byLabel = (a, b) => compare.compare(a.label, b.label) || compare.compare(a.value, b.value);

export function sourceChoices(sources) {
    const choices = Object.entries(sources).map(([value, entry]) => ({
        ...entry, value, search: [entry.label, value, entry.table, entry.section],
    }));
    return choices.sort((a, b) => Number(b.pinned) - Number(a.pinned) ||
        compare.compare(a.section, b.section) || byLabel(a, b));
}

export function fieldChoices(info, mode) {
    const choices = Object.entries(info[mode]).map(([value, label]) => {
        const field = info.fields[value];
        return { label, value, type: field?.type, search: [label, value, field?.type, field?.relation].filter(Boolean) };
    });
    choices.sort((a, b) => Number(Boolean(a.type)) - Number(Boolean(b.type)) || byLabel(a, b));
    if (mode === "dates") {
        choices.unshift({ label: _t("No date filter"), value: "", search: _t("No date filter") });
    }
    return choices;
}

// A full technical name must rank above longer models sharing its prefix.
class CatalogMenu extends SelectMenu {
    static props = { ...SelectMenu.props, choices: { type: Array, optional: true } };

    filterOptions(search = "", groups) {
        const query = search.trim().toLowerCase();
        if (!query) {
            return super.filterOptions("", groups);
        }
        const available = groups ? groups.flatMap((g) => g.choices || []) : this.props.choices;
        const rank = (item) => {
            const words = [item.search].flat().map((word) => word.toLowerCase());
            if (words.includes(query)) {
                return 0;
            }
            return words.some((word) => word.startsWith(query)) ? 1 : 2;
        };
        this.state.choices = available
            .filter((item) => [item.search].flat().some((word) => word.toLowerCase().includes(query)))
            .sort((a, b) => rank(a) - rank(b));
        this.sliceDisplayedOptions();
    }
}

export class LensPicker extends Component {
    static template = "lens_dashboard.Picker";
    static components = { SelectMenu: CatalogMenu };
    static props = {
        choices: Array, value: String, select: Function, source: { type: Boolean, optional: true },
        disabled: { type: Boolean, optional: true },
    };
    get selected() {
        return this.props.choices.find((item) => item.value === this.props.value);
    }
    get placeholder() {
        return this.props.source ? _t("Search by name, app, model or table") : _t("Search by field name or type");
    }
}

export class FieldDirectory extends Component {
    static template = "lens_dashboard.FieldDirectory";
    static components = { Dialog };
    static props = { source: Object, info: Object, select: Function, close: Function, ledger: Boolean };

    setup() {
        this.state = useState({ query: "", mode: "fields" });
        this.rows = Object.entries(this.props.info.fields).map(([value, field]) => ({
            ...field, value, label: field.string,
            search: [field.string, value, field.type, field.relation].join(" ").toLowerCase(),
        })).sort(byLabel);
    }

    get title() {
        return _t("Fields in %s", this.props.source.label);
    }

    get results() {
        const query = this.state.query.trim().toLowerCase();
        const mode = this.state.mode;
        return this.rows.filter((field) => field.search.includes(query) &&
            (mode === "computed" ? !field.store : Boolean(this.props.info[mode][field.value])));
    }

    choose(role, key) {
        this.props.select(role, key);
        this.props.close();
    }
}
