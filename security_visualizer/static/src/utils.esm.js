/** @odoo-module **/

/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

import {useState} from "@odoo/owl";

export const OPERATIONS = ["create", "read", "write", "unlink"];

// One letter per operation, used everywhere a compact label is needed.
export const OPERATION_SHORT_LABELS = {
    create: "C",
    read: "R",
    write: "W",
    unlink: "D",
};

/**
 * @param {Function} _t translation function (``this.env._t``)
 * @returns {Object} translated operation names
 */
export function getOperationLabels(_t) {
    return {
        create: _t("Create"),
        read: _t("Read"),
        write: _t("Write"),
        unlink: _t("Delete"),
    };
}

/**
 * @param {Function} _t translation function (``this.env._t``)
 * @returns {Object} short explanation of the reason codes sent by the server
 */
export function getReasonLabels(_t) {
    return {
        granted: _t("Granted by an access rule"),
        not_granted: _t("The access rules applying to the user do not grant it"),
        no_applicable_rule: _t("No access rule applies to the user's groups"),
        no_rule_defined: _t("No access rule is defined for this model"),
        implicit_superuser: _t("Superuser: access rights are not checked"),
        implicit_transient: _t("Transient model: access rights are not checked"),
    };
}

/**
 * Reactive list of selected ``{id, name}`` items, with the add/remove logic
 * shared by every multi selector of the screen.
 *
 * @param {Function} onChange called after each effective change
 */
export function useSelection(onChange) {
    const state = useState({items: []});
    return {
        get items() {
            return state.items;
        },
        get ids() {
            return state.items.map((item) => item.id);
        },
        add(item) {
            if (state.items.some((existing) => existing.id === item.id)) {
                return;
            }
            state.items.push({id: item.id, name: item.name});
            onChange();
        },
        remove(id) {
            const index = state.items.findIndex((item) => item.id === id);
            if (index !== -1) {
                state.items.splice(index, 1);
                onChange();
            }
        },
    };
}
