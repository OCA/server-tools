/** @odoo-module **/

/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

/* global QUnit */

import {Component, useState, xml} from "@odoo/owl";
import {
    click,
    getFixture,
    mockTimeout,
    mount,
    nextTick,
} from "@web/../tests/helpers/utils";
import {
    makeFakeLocalizationService,
    makeFakeNotificationService,
} from "@web/../tests/helpers/mock_services";
import {AccessMatrix} from "@security_visualizer/components/access_matrix/access_matrix.esm";
import {SecurityVisualizer} from "@security_visualizer/components/security_visualizer/security_visualizer.esm";
import {hotkeyService} from "@web/core/hotkeys/hotkey_service";
import {makeTestEnv} from "@web/../tests/helpers/mock_env";
import {ormService} from "@web/core/orm_service";
import {registry} from "@web/core/registry";
import {uiService} from "@web/core/ui/ui_service";

const OPERATIONS = ["create", "read", "write", "unlink"];
const SHORT_LABELS = ["C", "R", "W", "D"];

const USERS = {
    11: {id: 11, name: "Alice", login: "alice"},
    12: {id: 12, name: "Bob", login: "bob"},
    13: {id: 13, name: "Carol", login: "carol"},
    14: {id: 14, name: "Dave", login: "dave"},
};
const MODELS = {
    21: {id: 21, name: "Sales Order", model: "sale.order"},
    22: {id: 22, name: "Invoice", model: "account.move"},
};

// Operations granted to each "userId,modelId" pair. Every user has a different
// pattern, so that a value displayed in the wrong row or column is detected.
const GRANTS = {
    "11,21": ["create", "read", "write"],
    "11,22": ["read"],
    "12,21": ["read"],
    "12,22": ["create", "read", "unlink"],
    "13,21": [],
    "13,22": ["write"],
    "14,21": ["read", "write", "unlink"],
    "14,22": [],
};

/**
 * Same structure as ``security.analyzer.get_access_matrix``.
 */
function buildMatrix(userIds, modelIds, grants = GRANTS) {
    const cells = {};
    for (const userId of userIds) {
        for (const modelId of modelIds) {
            for (const operation of OPERATIONS) {
                const granted = (grants[`${userId},${modelId}`] || []).includes(
                    operation
                );
                cells[`${userId},${modelId},${operation}`] = {
                    has_access: granted,
                    reason: granted ? "granted" : "not_granted",
                    rule_count: 0,
                };
            }
        }
    }
    return {
        users: userIds.map((id) => USERS[id]),
        models: modelIds.map((id) => MODELS[id]),
        operations: OPERATIONS,
        cells,
    };
}

/**
 * @returns {Object} what the table displays, read from the DOM only
 */
function readTable(target) {
    const rows = [...target.querySelectorAll(".o_security_visualizer_matrix tbody tr")];
    const cells = {};
    for (const row of rows) {
        for (const td of row.querySelectorAll("td")) {
            const key = `${row.dataset.userId},${td.dataset.modelId},${td.dataset.operation}`;
            cells[key] = td.querySelector("i.fa-check-circle") ? "allowed" : "denied";
        }
    }
    return {userIds: rows.map((row) => Number(row.dataset.userId)), cells};
}

function expectedCells(userIds, modelIds, grants = GRANTS) {
    const cells = {};
    for (const userId of userIds) {
        for (const modelId of modelIds) {
            for (const operation of OPERATIONS) {
                const granted = (grants[`${userId},${modelId}`] || []).includes(
                    operation
                );
                cells[`${userId},${modelId},${operation}`] = granted
                    ? "allowed"
                    : "denied";
            }
        }
    }
    return cells;
}

/**
 * Renders the matrix inside a parent, so that tests can replace the data and
 * observe how the table is patched.
 */
class MatrixHost extends Component {
    setup() {
        this.state = useState({data: this.props.initialData});
    }
}
MatrixHost.template = xml`<AccessMatrix matrixData="state.data" />`;
MatrixHost.components = {AccessMatrix};
MatrixHost.props = {initialData: Object};

let target = null;

/**
 * Clicks the delete icon of the tag displaying ``text``.
 */
async function removeTag(text) {
    const deleteLink = [...target.querySelectorAll(".o_delete")].find((el) =>
        el.parentElement.textContent.includes(text)
    );
    if (!deleteLink) {
        throw new Error(`No removable tag displays "${text}"`);
    }
    await click(deleteLink.parentElement, ".o_delete", true);
}

function registerBaseServices() {
    const serviceRegistry = registry.category("services");
    serviceRegistry.add("localization", makeFakeLocalizationService());
}

QUnit.module("security_visualizer", (hooks) => {
    hooks.beforeEach(() => {
        target = getFixture();
        registerBaseServices();
    });

    QUnit.module("AccessMatrix");

    QUnit.test("users are displayed vertically, one per row", async (assert) => {
        const env = await makeTestEnv();
        await mount(MatrixHost, target, {
            env,
            props: {initialData: buildMatrix([11, 12, 13, 14], [21, 22])},
        });

        const rows = [...target.querySelectorAll("tbody tr")];
        assert.deepEqual(
            rows.map((row) => [
                row.querySelector("th strong").textContent,
                row.querySelector("th small").textContent,
            ]),
            [
                ["Alice", "alice"],
                ["Bob", "bob"],
                ["Carol", "carol"],
                ["Dave", "dave"],
            ],
            "one row per user, in the order of the selection"
        );
        const bodies = target.querySelectorAll("tbody");
        assert.strictEqual(bodies.length, 1, "a single body holds every user");
        assert.deepEqual(
            [...bodies[0].children].map((row) => row.tagName),
            ["TR", "TR", "TR", "TR"],
            "each user is a row of its own, stacked vertically"
        );
        for (const row of rows) {
            assert.strictEqual(
                row.querySelectorAll("th").length,
                1,
                "a row displays a single user"
            );
        }
    });

    QUnit.test("operation columns are declared once per model", async (assert) => {
        const env = await makeTestEnv();
        await mount(MatrixHost, target, {
            env,
            props: {initialData: buildMatrix([11, 12, 13, 14], [21, 22])},
        });

        const [modelRow, operationRow] = target.querySelectorAll("thead tr");
        const modelHeaders = [...modelRow.querySelectorAll("th")];
        // 1 corner cell + 1 group header per model
        assert.strictEqual(modelHeaders.length, 1 + 2);
        assert.deepEqual(
            modelHeaders.slice(1).map((th) => th.getAttribute("colspan")),
            ["4", "4"],
            "each model spans its four operations"
        );
        assert.ok(modelHeaders[1].textContent.includes("Sales Order"));
        assert.ok(modelHeaders[1].textContent.includes("sale.order"));
        assert.ok(modelHeaders[2].textContent.includes("Invoice"));
        assert.ok(modelHeaders[2].textContent.includes("account.move"));

        assert.deepEqual(
            [...operationRow.querySelectorAll("th")].map((th) => th.textContent.trim()),
            [...SHORT_LABELS, ...SHORT_LABELS],
            "C/R/W/D appear once for each model, not once for each user"
        );
        for (const row of target.querySelectorAll("tbody tr")) {
            assert.strictEqual(
                row.querySelectorAll("td").length,
                2 * OPERATIONS.length,
                "a user row has one cell per model and operation"
            );
        }
    });

    QUnit.test("adding users makes the table taller, not wider", async (assert) => {
        const env = await makeTestEnv();
        const host = await mount(MatrixHost, target, {
            env,
            props: {initialData: buildMatrix([11], [21, 22])},
        });
        const headerCount = () => target.querySelectorAll("thead th").length;
        const columnCount = () => target.querySelector("tbody tr").children.length;
        const initialHeaders = headerCount();
        const initialColumns = columnCount();
        assert.strictEqual(target.querySelectorAll("tbody tr").length, 1);

        host.state.data = buildMatrix([11, 12, 13, 14], [21, 22]);
        await nextTick();

        assert.strictEqual(target.querySelectorAll("tbody tr").length, 4);
        assert.strictEqual(headerCount(), initialHeaders, "same header cells");
        assert.strictEqual(columnCount(), initialColumns, "same number of columns");
    });

    QUnit.test("each user's permissions are displayed correctly", async (assert) => {
        const env = await makeTestEnv();
        await mount(MatrixHost, target, {
            env,
            props: {initialData: buildMatrix([11, 12, 13, 14], [21, 22])},
        });

        const table = readTable(target);
        assert.deepEqual(table.userIds, [11, 12, 13, 14]);
        assert.deepEqual(table.cells, expectedCells([11, 12, 13, 14], [21, 22]));

        // The column of a cell tells its model and its operation.
        const row = target.querySelector("tbody tr[data-user-id='12']");
        const cells = [...row.querySelectorAll("td")];
        assert.deepEqual(
            cells.map((td) => `${td.dataset.modelId}:${td.dataset.operation}`),
            [21, 22].flatMap((modelId) =>
                OPERATIONS.map((operation) => `${modelId}:${operation}`)
            )
        );

        const granted = row.querySelector(
            "td[data-model-id='22'][data-operation='create']"
        );
        assert.hasClass(granted, "table-success");
        assert.strictEqual(granted.getAttribute("title"), "Granted by an access rule");
        const denied = row.querySelector(
            "td[data-model-id='22'][data-operation='write']"
        );
        assert.hasClass(denied, "table-danger");
        assert.strictEqual(
            denied.getAttribute("title"),
            "The access rules applying to the user do not grant it"
        );
    });

    QUnit.test(
        "a cell missing from the data is displayed as denied",
        async (assert) => {
            const env = await makeTestEnv();
            const data = buildMatrix([11], [21]);
            data.cells = {};
            await mount(MatrixHost, target, {env, props: {initialData: data}});

            assert.deepEqual(readTable(target).cells, expectedCells([11], [21], {}));
            assert.strictEqual(
                target.querySelector("td").getAttribute("title"),
                "No access rule is defined for this model"
            );
        }
    );

    QUnit.test("a changed permission only changes its own cell", async (assert) => {
        const env = await makeTestEnv();
        const host = await mount(MatrixHost, target, {
            env,
            props: {initialData: buildMatrix([11, 12, 13], [21, 22])},
        });
        const before = readTable(target).cells;

        // Bob gets "write" on Sales Order.
        host.state.data = buildMatrix([11, 12, 13], [21, 22], {
            ...GRANTS,
            "12,21": ["read", "write"],
        });
        await nextTick();
        const after = readTable(target).cells;

        const changed = Object.keys(after).filter((key) => after[key] !== before[key]);
        assert.deepEqual(changed, ["12,21,write"]);
        assert.strictEqual(after["12,21,write"], "allowed");
        // Same operation on the other model, and same pair for the other users.
        assert.strictEqual(after["12,22,write"], "denied");
        assert.strictEqual(after["11,21,write"], before["11,21,write"]);
        assert.strictEqual(after["13,21,write"], before["13,21,write"]);
    });

    QUnit.module("SecurityVisualizer matrix selection");

    /**
     * Mounts the real screen with a server that answers like
     * ``security.analyzer.get_access_matrix``.
     */
    async function mountVisualizer() {
        const serviceRegistry = registry.category("services");
        // The screen only reads ``userId``: no need to depend on the internals
        // of the generic fake user service.
        serviceRegistry.add("user", {
            start() {
                return {userId: 7};
            },
        });
        serviceRegistry.add("notification", makeFakeNotificationService());
        serviceRegistry.add("orm", ormService);
        serviceRegistry.add("ui", uiService);
        serviceRegistry.add("hotkey", hotkeyService);

        const matrixCalls = [];
        const timeout = mockTimeout();
        const env = await makeTestEnv({
            serverData: {
                models: {
                    "res.users": {
                        fields: {name: {string: "Name", type: "char"}},
                        records: [{id: 7, name: "Admin"}],
                    },
                },
            },
            mockRPC(route, args) {
                if (args.method === "get_access_matrix") {
                    const [userIds, modelIds, operations] = args.args;
                    matrixCalls.push({userIds, modelIds, operations});
                    return buildMatrix(userIds, modelIds);
                }
            },
        });
        const component = await mount(SecurityVisualizer, target, {env});

        // Waits for the debounced reload of the matrix and for its rendering
        const reload = async () => {
            await timeout.advanceTime(300);
            await nextTick();
            await nextTick();
        };
        return {component, matrixCalls, reload};
    }

    QUnit.test("adding and removing users keeps the other values", async (assert) => {
        const {component, matrixCalls, reload} = await mountVisualizer();

        component.onMatrixModelSelected({
            modelId: 21,
            label: "Sales Order (sale.order)",
        });
        component.onMatrixModelSelected({modelId: 22, label: "Invoice (account.move)"});
        component.onMatrixUserSelected({userId: 11, name: "Alice"});
        component.onMatrixUserSelected({userId: 12, name: "Bob"});
        await reload();

        assert.strictEqual(matrixCalls.length, 1, "the changes are sent once");
        assert.deepEqual(matrixCalls[0], {
            userIds: [11, 12],
            modelIds: [21, 22],
            operations: OPERATIONS,
        });
        assert.deepEqual(readTable(target).userIds, [11, 12]);
        assert.deepEqual(readTable(target).cells, expectedCells([11, 12], [21, 22]));

        // Adding a user, and adding the same user twice
        component.onMatrixUserSelected({userId: 13, name: "Carol"});
        component.onMatrixUserSelected({userId: 13, name: "Carol"});
        await reload();
        assert.deepEqual(matrixCalls[1].userIds, [11, 12, 13], "no duplicated user");
        assert.deepEqual(readTable(target).userIds, [11, 12, 13]);
        assert.deepEqual(
            readTable(target).cells,
            expectedCells([11, 12, 13], [21, 22])
        );

        // Removing a user from the middle of the selection, through its tag
        component.switchView("matrix");
        await nextTick();
        await removeTag("Bob");
        await reload();
        assert.deepEqual(matrixCalls[2].userIds, [11, 13]);
        assert.deepEqual(readTable(target).userIds, [11, 13]);
        assert.deepEqual(
            readTable(target).cells,
            expectedCells([11, 13], [21, 22]),
            "the remaining users keep their own values"
        );
        assert.strictEqual(
            target.querySelectorAll("thead tr:nth-child(2) th").length,
            2 * OPERATIONS.length,
            "the operation columns do not depend on the number of users"
        );
    });

    QUnit.test("removing every user, then adding one back", async (assert) => {
        const {component, matrixCalls, reload} = await mountVisualizer();

        component.onMatrixModelSelected({
            modelId: 21,
            label: "Sales Order (sale.order)",
        });
        component.onMatrixUserSelected({userId: 14, name: "Dave"});
        await reload();
        const first = readTable(target);
        assert.deepEqual(first.cells, expectedCells([14], [21]));

        component.switchView("matrix");
        await nextTick();
        await removeTag("Dave");
        await reload();
        assert.containsNone(target, ".o_security_visualizer_matrix");
        assert.strictEqual(matrixCalls.length, 1, "no request without a user");

        component.onMatrixUserSelected({userId: 14, name: "Dave"});
        await reload();
        assert.deepEqual(readTable(target), first, "reloading gives the same values");
    });
});
