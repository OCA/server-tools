/** @odoo-module **/

/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

import {Component, onWillStart, useState} from "@odoo/owl";
import {AutoComplete} from "@web/core/autocomplete/autocomplete";
import {KeepLast} from "@web/core/utils/concurrency";
import {TagsList} from "@web/views/fields/many2many_tags/tags_list";
import {registry} from "@web/core/registry";
import {useDebounced} from "@web/core/utils/timing";
import {useService} from "@web/core/utils/hooks";
import {AccessMatrix} from "../access_matrix/access_matrix.esm";
import {RuleExplainer} from "../rule_explainer/rule_explainer.esm";
import {OPERATIONS, useSelection} from "../../utils.esm";

export class SecurityVisualizer extends Component {
    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.user = useService("user");

        // Only the answer of the latest request is kept, so that quickly
        // changing the filters can never display an outdated result.
        this.analysisKeepLast = new KeepLast();
        this.matrixKeepLast = new KeepLast();

        this.analysisRequestId = 0;
        this.matrixRequestId = 0;

        this.state = useState({
            currentView: "analyzer",

            // Analyzer
            selectedUser: {id: null, name: ""},
            selectedModel: {label: "", technical: ""},
            recordId: null,
            analysisResult: null,
            isAnalyzing: false,

            // Matrix
            matrixData: null,
            isLoadingMatrix: false,
        });

        this.debouncedAnalyze = useDebounced(this.analyzeAccess.bind(this), 400);
        this.debouncedLoadMatrix = useDebounced(this.loadAccessMatrix.bind(this), 300);
        this.matrixUsers = useSelection(this.debouncedLoadMatrix);
        this.matrixModels = useSelection(this.debouncedLoadMatrix);

        // Sources are created once: a new array on each render would make the
        // AutoComplete components think that their props changed.
        this.userSources = [
            {
                placeholder: this.env._t("Loading..."),
                options: this.searchUsers.bind(this),
            },
        ];
        this.modelSources = [
            {
                placeholder: this.env._t("Loading..."),
                options: this.searchModels.bind(this),
            },
        ];

        onWillStart(async () => {
            const [currentUser] = await this.orm.read(
                "res.users",
                [this.user.userId],
                ["name"]
            );
            this.state.selectedUser = {id: currentUser.id, name: currentUser.name};
        });
    }

    // --- AutoComplete sources ---

    withNoResult(options) {
        if (options.length) {
            return options;
        }
        return [
            {
                label: this.env._t("No records"),
                classList: "o_m2o_no_result",
                unselectable: true,
            },
        ];
    }

    async searchUsers(request) {
        const results = await this.orm.call("res.users", "name_search", [], {
            name: request,
            limit: 8,
        });
        return this.withNoResult(
            results.map(([id, name]) => ({
                userId: id,
                name,
                label: name,
            }))
        );
    }

    async searchModels(request) {
        // Search both on the label and on the technical name (sale.order)
        const domain = request
            ? ["|", ["name", "ilike", request], ["model", "ilike", request]]
            : [];
        const models = await this.orm.searchRead(
            "ir.model",
            domain,
            ["name", "model"],
            {limit: 8, order: "name"}
        );
        return this.withNoResult(
            models.map((model) => ({
                modelId: model.id,
                name: model.name,
                technical: model.model,
                label: `${model.name} (${model.model})`,
            }))
        );
    }

    notifyError(title, error) {
        const message = (error.data && error.data.message) || error.message || "";
        this.notification.add(message, {title, type: "danger"});
    }

    // --- View switching ---

    switchView(viewName) {
        this.state.currentView = viewName;
    }

    // --- Analyzer: refreshed automatically when a parameter changes ---

    onUserSelected(option) {
        this.state.selectedUser = {id: option.userId, name: option.name};
        this.analyzeAccess();
    }

    onModelSelected(option) {
        this.state.selectedModel = {
            id: option.modelId,
            label: option.label,
            technical: option.technical,
        };
        this.analyzeAccess();
    }

    onRecordIdInput(ev) {
        const recordId = parseInt(ev.target.value, 10);
        this.state.recordId = recordId > 0 ? recordId : null;
        this.analysisRequestId++;
        this.analysisKeepLast.add(Promise.resolve());
        this.state.analysisResult = null;
        this.debouncedAnalyze();
    }

    async analyzeAccess() {
        const userId = this.state.selectedUser.id;
        const userName = this.state.selectedUser.name;
        const modelName = this.state.selectedModel.label;
        const technicalModel = this.state.selectedModel.technical;
        const recordId = this.state.recordId;

        const requestId = ++this.analysisRequestId;

        // Clear the previous result as soon as the parameters change.
        this.state.analysisResult = null;

        if (!userId || !technicalModel) {
            this.state.isAnalyzing = false;
            return;
        }

        this.state.isAnalyzing = true;

        try {
            const overview = await this.analysisKeepLast.add(
                this.orm.call("security.analyzer", "get_access_overview", [
                    technicalModel,
                    userId,
                    recordId,
                ])
            );

            if (
                overview.crud_summary.user_id !== userId ||
                overview.crud_summary.model !== technicalModel
            ) {
                throw new Error(
                    "The analysis response does not match the selected user and model."
                );
            }

            this.state.analysisResult = {
                ...overview,
                context: {userName, modelName, technicalModel},
            };
        } catch (error) {
            this.state.analysisResult = null;
            this.notifyError(this.env._t("Analysis failed"), error);
        } finally {
            if (requestId === this.analysisRequestId) {
                this.state.isAnalyzing = false;
            }
        }
    }

    // --- Matrix: refreshed automatically when a filter changes ---

    onMatrixUserSelected(option) {
        this.matrixUsers.add({
            id: option.userId,
            name: option.name,
        });
    }

    onMatrixModelSelected(option) {
        this.matrixModels.add({
            id: option.modelId,
            name: option.label,
        });
    }

    getTags(selection) {
        return selection.items.map((item) => ({
            id: item.id,
            text: item.name,
            colorIndex: 0,
            onDelete: () => selection.remove(item.id),
        }));
    }

    get matrixUserTags() {
        return this.getTags(this.matrixUsers);
    }

    get matrixModelTags() {
        return this.getTags(this.matrixModels);
    }

    async loadAccessMatrix() {
        const requestId = ++this.matrixRequestId;
        const userIds = this.matrixUsers.ids;
        const modelIds = this.matrixModels.ids;

        if (!userIds.length || !modelIds.length) {
            this.matrixRequestId++;
            this.matrixKeepLast.add(Promise.resolve());
            this.state.matrixData = null;
            this.state.isLoadingMatrix = false;
            return;
        }

        this.state.isLoadingMatrix = true;

        try {
            const matrixData = await this.matrixKeepLast.add(
                this.orm.call("security.analyzer", "get_access_matrix", [
                    userIds,
                    modelIds,
                    OPERATIONS,
                ])
            );

            this.state.matrixData = matrixData;
        } catch (error) {
            this.state.matrixData = null;
            this.notifyError(this.env._t("Failed to load the access matrix"), error);
        } finally {
            if (requestId === this.matrixRequestId) {
                this.state.isLoadingMatrix = false;
            }
        }
    }
}

SecurityVisualizer.template = "security_visualizer.SecurityVisualizer";
SecurityVisualizer.components = {
    AutoComplete,
    TagsList,
    RuleExplainer,
    AccessMatrix,
};

registry.category("actions").add("security_visualizer", SecurityVisualizer);
