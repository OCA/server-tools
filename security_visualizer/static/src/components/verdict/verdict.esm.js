/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

import {Component, types as t, useProps} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";

/**
 * Single source of truth for how a verdict looks: every screen of the module
 * uses it, so the same verdict always has the same icon and colors. Each pair
 * of background/text classes comes from Bootstrap, which guarantees a readable
 * contrast without computing anything.
 */
export const VERDICT_STYLES = {
    allowed: {
        icon: "check_circle",
        text: "text-success",
        badge: "bg-success",
        cell: "table-success",
    },
    partial: {
        icon: "error",
        text: "text-warning",
        badge: "bg-warning text-dark",
        cell: "table-warning",
    },
    conditional: {
        icon: "error",
        text: "text-warning",
        badge: "bg-warning text-dark",
        cell: "table-warning",
    },
    denied: {
        icon: "cancel",
        text: "text-danger",
        badge: "bg-danger",
        cell: "table-danger",
    },
};

export function toVerdict(allowed) {
    return allowed ? "allowed" : "denied";
}

export class Verdict extends Component {
    static template = "security_visualizer.Verdict";

    props = useProps({
        state: t.string(),
        label: t.string().optional(),
        title: t.string().optional(),
        compact: t.boolean().optional(),
    });

    get style() {
        return VERDICT_STYLES[this.props.state];
    }

    get label() {
        if (this.props.label) {
            return this.props.label;
        }
        const labels = {
            allowed: _t("Allowed"),
            partial: _t("Partial"),
            conditional: _t("Conditional"),
            denied: _t("Denied"),
        };
        return labels[this.props.state];
    }

    get tooltip() {
        return this.props.title || this.label;
    }
}
