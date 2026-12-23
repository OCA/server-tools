/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

import {Component, types as t, useProps} from "@odoo/owl";
import {OPERATIONS, OPERATION_SHORT_LABELS, getOperationLabels} from "../../utils.esm";
import {Verdict, toVerdict} from "../verdict/verdict.esm";
import {StepCard} from "../step_card/step_card.esm";
import {_t} from "@web/core/l10n/translation";

export class RuleExplainer extends Component {
    static template = "security_visualizer.RuleExplainer";
    static components = {StepCard, Verdict};

    props = useProps({
        analysisResult: t.object(),
    });

    formatDomain(domain) {
        if (!domain) {
            return _t("(no domain: all records)");
        }
        if (typeof domain === "string") {
            return domain;
        }
        return JSON.stringify(domain, null, 2);
    }

    toVerdict(allowed) {
        return toVerdict(allowed);
    }

    get context() {
        return this.props.analysisResult.context || {};
    }

    get crudSummary() {
        return this.props.analysisResult.crud_summary || {};
    }

    get summaryTable() {
        return this.crudSummary.summary_table || [];
    }

    get recordRulesPerOp() {
        return this.props.analysisResult.record_rules_per_op || {};
    }

    get simulations() {
        return this.props.analysisResult.simulations || null;
    }

    get operations() {
        return OPERATIONS;
    }

    get operationLabels() {
        return getOperationLabels();
    }

    get operationShortLabels() {
        return OPERATION_SHORT_LABELS;
    }

    /**
     * Compact verdicts shown in the header of the ACL step, even when collapsed
     */
    get aclBadges() {
        return this.summaryTable.map((row) => ({
            operation: row.operation,
            label: this.operationShortLabels[row.operation],
            title: this.operationLabels[row.operation],
            state: toVerdict(row.allowed),
        }));
    }

    get simulationBadges() {
        return this.operations
            .filter((op) => this.simulations && this.simulations[op])
            .map((op) => ({
                operation: op,
                label: this.operationShortLabels[op],
                title: this.operationLabels[op],
                state: toVerdict(this.simulations[op].has_access),
            }));
    }

    getOperationDetails(operation) {
        return (this.crudSummary.operations || {})[operation] || {};
    }

    /**
     * "Group (rule name)" for each ACL entry of a list
     */
    formatEntries(entries) {
        return entries.map((e) => `${e.name} (${e.rule_name})`).join(", ");
    }

    /**
     * Count total unique record rules across all operations
     */
    get totalRecordRules() {
        const seen = new Set();
        for (const op of this.operations) {
            const opRules = this.recordRulesPerOp[op];
            if (opRules && opRules.rules) {
                for (const rule of opRules.rules) {
                    seen.add(rule.id);
                }
            }
        }
        return seen.size;
    }

    /**
     * Get record rules that apply to a specific operation
     */
    getRulesForOp(op) {
        return this.recordRulesPerOp[op] || {};
    }

    hasRulesForOp(op) {
        const opRules = this.recordRulesPerOp[op];
        return Boolean(opRules && opRules.rules && opRules.rules.length);
    }
}
