/** @odoo-module **/

import { Component, onMounted, onWillStart, useEffect, useRef, useState } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { clamp } from "@web/core/utils/numbers";
import { useSortable } from "@web/core/utils/sortable_owl";
import { useSetupAction } from "@web/webclient/actions/action_hook";
import { session } from "@web/session";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { BoardEditor, ChartEditor } from "./editor";
import { LensChart, COLORS, MODEL, PERIODS, clone } from "./plot";

class LensBoard extends Component {
    static template = "lens_dashboard.Board";
    static components = { LensChart, Dropdown, DropdownItem };
    static props = { ...standardActionServiceProps };
    periods = { ...PERIODS, custom: _t("Custom dates") };
    colors = COLORS;
    icons = {
        "@income": "arrow-up", "@expenses": "arrow-down", "@profit": "line-chart",
        price_subtotal: "shopping-cart", sales_amount: "shopping-cart", __count: "list-ul",
        product_uom_qty: "cubes", units_sold: "cubes", profit_amount: "line-chart",
    };

    setup() {
        this.user = useService("user");
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notify = useService("notification");
        this.grid = useRef("grid");
        const content = useRef("content");
        const saved = this.props.state || this.props.globalState?.lens || {};
        const today = luxon.DateTime.local();
        const filters = saved.filters || { period: "12m" };
        this.state = useState({
            boards: [], selected: saved.selected, refresh: 0, filters,
            period: filters.period, start: filters.start || today.startOf("month").toISODate(),
            end: filters.end || today.toISODate(), busy: false,
        });
        const snapshot = () => ({
            selected: this.state.selected, filters: { ...this.state.filters },
            scrollTop: content.el?.scrollTop || 0,
        });
        useSetupAction({ getLocalState: snapshot, getGlobalState: () => ({ lens: snapshot() }) });
        onMounted(() => {
            if (saved.selected === this.state.selected && saved.scrollTop) {
                content.el.scrollTop = saved.scrollTop;
            }
        });
        onWillStart(async () => {
            const [home] = await Promise.all([this.orm.call(MODEL, "get_home", []), loadBundle("web.chartjs_lib")]);
            this.home = home;
            this.selectionKey = `lens.board.${session.db}.${this.user.userId}.${home.company_id}`;
            this.state.boards = home.boards.map((board) => ({ ...board, tiles: board.tiles || [] }));
            this.state.selected ??= Number(browser.localStorage.getItem(this.selectionKey));
            if (!this.board) {
                this.state.selected = this.state.boards[0]?.id;
            }
        });
        useEffect((id) => {
            if (id) {
                browser.localStorage.setItem(this.selectionKey, id);
            }
        }, () => [this.state.selected]);
        useSortable({
            ref: this.grid, elements: ".ln-tile", handle: ".ln-grip", cursor: "grabbing",
            enable: () => !this.state.busy,
            onDrop: ({ element, previous }) => {
                const from = Number(element.dataset.index);
                const after = previous ? Number(previous.dataset.index) : -1;
                this.move(from, after >= from ? after : after + 1);
            },
        });
    }

    get board() {
        return this.state.boards.find((board) => board.id === this.state.selected);
    }

    async write(data) {
        const board = this.board;
        if (this.state.busy) {
            throw new Error(_t("Please wait for the previous change to finish."));
        }
        this.state.busy = true;
        try {
            await this.orm.write(MODEL, [board.id], data);
            Object.assign(board, data);
        } finally {
            this.state.busy = false;
        }
    }

    boardDialog(template, edit = false) {
        this.dialog.add(BoardEditor, {
            edit, name: edit ? this.board.name : template?.name || "",
            save: async (name) => {
                if (edit) {
                    return this.write({ name });
                }
                const data = { name, tiles: clone(template?.tiles || []) };
                const [id] = await this.orm.create(MODEL, [data]);
                this.state.boards.push({ id, ...data });
                this.state.selected = id;
            },
        });
    }

    removeBoard() {
        const id = this.board.id;
        this.confirm(_t("Delete dashboard"), this.board.name, async () => {
            await this.orm.unlink(MODEL, [id]);
            this.state.boards = this.state.boards.filter((b) => b.id !== id);
            this.state.selected = this.state.boards[0]?.id;
        });
    }

    confirm(title, name, confirm) {
        this.dialog.add(ConfirmationDialog, {
            title, body: _t("Delete “%s”? The underlying records will be kept.", name),
            confirmLabel: _t("Delete"), confirmClass: "btn-danger", confirm,
        });
    }

    chartDialog(index) {
        const tiles = this.board.tiles;
        this.dialog.add(ChartEditor, {
            sources: this.home.sources, filters: this.state.filters, tile: tiles[index],
            save: async (tile) => {
                const updated = [...tiles];
                updated[index ?? tiles.length] = tile;
                await this.write({ tiles: updated });
            },
        });
    }

    removeChart(index) {
        const tiles = this.board.tiles;
        this.confirm(_t("Delete chart"), tiles[index].title, () =>
            this.write({ tiles: tiles.filter((_, i) => i !== index) }));
    }

    duplicate(index) {
        const tiles = [...this.board.tiles];
        tiles.splice(index + 1, 0, clone(tiles[index]));
        return this.write({ tiles });
    }

    move(from, to) {
        if (from !== to) {
            const tiles = [...this.board.tiles];
            tiles.splice(to, 0, ...tiles.splice(from, 1));
            return this.write({ tiles });
        }
    }

    startResize(event, index) {
        if (event.button !== 0 || this.state.busy) {
            return;
        }
        const grip = event.currentTarget;
        const element = grip.closest(".ln-tile");
        const tile = this.board.tiles[index];
        const grid = this.grid.el;
        const gap = parseFloat(getComputedStyle(grid).columnGap);
        const unit = (grid.clientWidth + gap) / 12;
        const row = parseFloat(getComputedStyle(grid).gridAutoRows) + gap;
        const rtl = getComputedStyle(grid).direction === "rtl";
        grip.setPointerCapture(event.pointerId);
        let { width, height } = tile;
        element.classList.add("ln-sizing");
        grip.onpointermove = (e) => {
            width = clamp(tile.width + Math.round((e.clientX - event.clientX) * (rtl ? -1 : 1) / unit), 3, 12);
            height = clamp(tile.height + Math.round((e.clientY - event.clientY) / row), tile.kind === "kpi" ? 1 : 2, 5);
            element.style.setProperty("--cols", width);
            element.style.setProperty("--rows", height);
        };
        grip.onlostpointercapture = async () => {
            grip.onpointermove = grip.onlostpointercapture = null;
            element.classList.remove("ln-sizing");
            try {
                if (width !== tile.width || height !== tile.height) {
                    const tiles = [...this.board.tiles];
                    tiles[index] = { ...tile, width, height };
                    await this.write({ tiles });
                }
            } finally {
                const saved = this.board?.tiles[index] || tile;
                element.style.setProperty("--cols", saved.width);
                element.style.setProperty("--rows", saved.height);
            }
        };
    }

    changePeriod(event) {
        this.state.period = event.target.value;
        if (this.state.period !== "custom") {
            this.state.filters = { period: this.state.period };
        }
    }

    applyDates() {
        const { start, end } = this.state;
        if (!start || !end || start > end) {
            this.notify.add(_t("Select a valid start and end date."), { type: "warning" });
            return;
        }
        this.state.filters = { period: "custom", start, end };
    }
}

registry.category("actions").add("lens_dashboard.board", LensBoard);
