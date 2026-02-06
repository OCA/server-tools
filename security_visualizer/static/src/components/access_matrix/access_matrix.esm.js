/** @odoo-module **/

/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

import {Component} from "@odoo/owl";
import {
    OPERATIONS,
    OPERATION_SHORT_LABELS,
    getOperationLabels,
    getReasonLabels,
} from "../../utils.esm";
import {VERDICT_STYLES, Verdict, toVerdict} from "../verdict/verdict.esm";

export class AccessMatrix extends Component {
    get operations() {
        return OPERATIONS;
    }

    get operationShortLabels() {
        return OPERATION_SHORT_LABELS;
    }

    get operationLabels() {
        return getOperationLabels(this.env._t);
    }

    /**
     * Get cell data for user, model, operation combination
     */
    getCellData(userId, modelId, operation) {
        const key = `${userId},${modelId},${operation}`;
        return (
            this.props.matrixData.cells[key] || {
                has_access: false,
                reason: "no_rule_defined",
            }
        );
    }

    cellState(cell) {
        return toVerdict(cell.has_access);
    }

    cellClass(cell) {
        return VERDICT_STYLES[this.cellState(cell)].cell;
    }

    cellTitle(cell) {
        return getReasonLabels(this.env._t)[cell.reason] || "";
    }
}

AccessMatrix.template = "security_visualizer.AccessMatrix";
AccessMatrix.components = {Verdict};
AccessMatrix.props = {
    matrixData: {type: Object},
};
