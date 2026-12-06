/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

import {Component, proxy, types as t, useProps, xml} from "@odoo/owl";
import {
    advanceTime,
    animationFrame,
    click,
    describe,
    expect,
    getFixture,
    test,
} from "@odoo/hoot";
import {
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
    serverState,
} from "@web/../tests/web_test_helpers";
import {AccessMatrix} from "@security_visualizer/components/access_matrix/access_matrix.esm";
import {SecurityVisualizer} from "@security_visualizer/components/security_visualizer/security_visualizer.esm";
import {user} from "@web/core/user";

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
function readTable(target = getFixture()) {
    const rows = [...target.querySelectorAll(".o_security_visualizer_matrix tbody tr")];
    const cells = {};
    for (const row of rows) {
        for (const td of row.querySelectorAll("td")) {
            const key = `${row.dataset.userId},${td.dataset.modelId},${td.dataset.operation}`;
            cells[key] = td.querySelector("i[data-icon='check_circle']")
                ? "allowed"
                : "denied";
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
    static template = xml`<AccessMatrix matrixData="this.state.data" />`;
    static components = {AccessMatrix};

    props = useProps({initialData: t.object()});

    setup() {
        this.state = proxy({data: this.props.initialData});
    }
}

/**
 * Clicks the delete icon of the tag displaying ``text``.
 */
async function removeTag(text) {
    const deleteLink = [...getFixture().querySelectorAll(".o_delete")].find((el) =>
        el.parentElement.textContent.includes(text)
    );
    if (!deleteLink) {
        throw new Error(`No removable tag displays "${text}"`);
    }
    await click(deleteLink);
}

/**
 * Mounts the real screen with a server that answers like
 * ``security.analyzer.get_access_matrix``.
 *
 * Default mock services come with ``@web/../tests/web_test_helpers`` and
 * registries are restored after each test: nothing is registered by hand.
 */
async function mountVisualizer() {
    serverState.userId = 7;
    // The screen reads ``user.userId`` from the ``@web/core/user`` singleton
    patchWithCleanup(user, {userId: 7});
    const matrixCalls = [];
    onRpc("res.users", "read", () => [{id: 7, name: "Admin"}]);
    onRpc("security.analyzer", "get_access_matrix", ({args}) => {
        const [userIds, modelIds, operations] = args;
        matrixCalls.push({userIds, modelIds, operations});
        return buildMatrix(userIds, modelIds);
    });
    const component = await mountWithCleanup(SecurityVisualizer);

    // Waits for the debounced reload of the matrix and for its rendering
    const reload = async () => {
        await advanceTime(300);
        await animationFrame();
        await animationFrame();
    };
    return {component, matrixCalls, reload};
}

describe("AccessMatrix", () => {
    test("users are displayed vertically, one per row", async () => {
        await mountWithCleanup(MatrixHost, {
            props: {initialData: buildMatrix([11, 12, 13, 14], [21, 22])},
        });
        const target = getFixture();

        const rows = [...target.querySelectorAll("tbody tr")];
        expect(
            rows.map((row) => [
                row.querySelector("th strong").textContent,
                row.querySelector("th small").textContent,
            ])
        ).toEqual(
            [
                ["Alice", "alice"],
                ["Bob", "bob"],
                ["Carol", "carol"],
                ["Dave", "dave"],
            ],
            {message: "one row per user, in the order of the selection"}
        );
        const bodies = target.querySelectorAll("tbody");
        expect(bodies.length).toBe(1, {message: "a single body holds every user"});
        expect([...bodies[0].children].map((row) => row.tagName)).toEqual(
            ["TR", "TR", "TR", "TR"],
            {message: "each user is a row of its own, stacked vertically"}
        );
        for (const row of rows) {
            expect(row.querySelectorAll("th").length).toBe(1, {
                message: "a row displays a single user",
            });
        }
    });

    test("operation columns are declared once per model", async () => {
        await mountWithCleanup(MatrixHost, {
            props: {initialData: buildMatrix([11, 12, 13, 14], [21, 22])},
        });
        const target = getFixture();

        const [modelRow, operationRow] = target.querySelectorAll("thead tr");
        const modelHeaders = [...modelRow.querySelectorAll("th")];
        // 1 corner cell + 1 group header per model
        expect(modelHeaders.length).toBe(1 + 2);
        expect(modelHeaders.slice(1).map((th) => th.getAttribute("colspan"))).toEqual(
            ["4", "4"],
            {message: "each model spans its four operations"}
        );
        expect(modelHeaders[1].textContent.includes("Sales Order")).toBe(true);
        expect(modelHeaders[1].textContent.includes("sale.order")).toBe(true);
        expect(modelHeaders[2].textContent.includes("Invoice")).toBe(true);
        expect(modelHeaders[2].textContent.includes("account.move")).toBe(true);

        expect(
            [...operationRow.querySelectorAll("th")].map((th) => th.textContent.trim())
        ).toEqual([...SHORT_LABELS, ...SHORT_LABELS], {
            message: "C/R/W/D appear once for each model, not once for each user",
        });
        for (const row of target.querySelectorAll("tbody tr")) {
            expect(row.querySelectorAll("td").length).toBe(2 * OPERATIONS.length, {
                message: "a user row has one cell per model and operation",
            });
        }
    });

    test("adding users makes the table taller, not wider", async () => {
        const host = await mountWithCleanup(MatrixHost, {
            props: {initialData: buildMatrix([11], [21, 22])},
        });
        const target = getFixture();
        const headerCount = () => target.querySelectorAll("thead th").length;
        const columnCount = () => target.querySelector("tbody tr").children.length;
        const initialHeaders = headerCount();
        const initialColumns = columnCount();
        expect(target.querySelectorAll("tbody tr").length).toBe(1);

        host.state.data = buildMatrix([11, 12, 13, 14], [21, 22]);
        await animationFrame();

        expect(target.querySelectorAll("tbody tr").length).toBe(4);
        expect(headerCount()).toBe(initialHeaders, {message: "same header cells"});
        expect(columnCount()).toBe(initialColumns, {
            message: "same number of columns",
        });
    });

    test("each user's permissions are displayed correctly", async () => {
        await mountWithCleanup(MatrixHost, {
            props: {initialData: buildMatrix([11, 12, 13, 14], [21, 22])},
        });
        const target = getFixture();

        const table = readTable(target);
        expect(table.userIds).toEqual([11, 12, 13, 14]);
        expect(table.cells).toEqual(expectedCells([11, 12, 13, 14], [21, 22]));

        // The column of a cell tells its model and its operation.
        const row = target.querySelector("tbody tr[data-user-id='12']");
        const cells = [...row.querySelectorAll("td")];
        expect(
            cells.map((td) => `${td.dataset.modelId}:${td.dataset.operation}`)
        ).toEqual(
            [21, 22].flatMap((modelId) =>
                OPERATIONS.map((operation) => `${modelId}:${operation}`)
            )
        );

        const granted = row.querySelector(
            "td[data-model-id='22'][data-operation='create']"
        );
        expect(granted).toHaveClass("table-success");
        expect(granted).toHaveAttribute("title", "Granted by an access rule");
        const denied = row.querySelector(
            "td[data-model-id='22'][data-operation='write']"
        );
        expect(denied).toHaveClass("table-danger");
        expect(denied).toHaveAttribute(
            "title",
            "The access rules applying to the user do not grant it"
        );
    });

    test("a cell missing from the data is displayed as denied", async () => {
        const data = buildMatrix([11], [21]);
        data.cells = {};
        await mountWithCleanup(MatrixHost, {props: {initialData: data}});
        const target = getFixture();

        expect(readTable(target).cells).toEqual(expectedCells([11], [21], {}));
        expect(target.querySelector("td")).toHaveAttribute(
            "title",
            "No access rule is defined for this model"
        );
    });

    test("a changed permission only changes its own cell", async () => {
        const host = await mountWithCleanup(MatrixHost, {
            props: {initialData: buildMatrix([11, 12, 13], [21, 22])},
        });
        const before = readTable().cells;

        // Bob gets "write" on Sales Order.
        host.state.data = buildMatrix([11, 12, 13], [21, 22], {
            ...GRANTS,
            "12,21": ["read", "write"],
        });
        await animationFrame();
        const after = readTable().cells;

        const changed = Object.keys(after).filter((key) => after[key] !== before[key]);
        expect(changed).toEqual(["12,21,write"]);
        expect(after["12,21,write"]).toBe("allowed");
        // Same operation on the other model, and same pair for the other users.
        expect(after["12,22,write"]).toBe("denied");
        expect(after["11,21,write"]).toBe(before["11,21,write"]);
        expect(after["13,21,write"]).toBe(before["13,21,write"]);
    });
});

describe("SecurityVisualizer matrix selection", () => {
    test("adding and removing users keeps the other values", async () => {
        const {component, matrixCalls, reload} = await mountVisualizer();

        component.onMatrixModelSelected({
            modelId: 21,
            label: "Sales Order (sale.order)",
        });
        component.onMatrixModelSelected({modelId: 22, label: "Invoice (account.move)"});
        component.onMatrixUserSelected({userId: 11, name: "Alice"});
        component.onMatrixUserSelected({userId: 12, name: "Bob"});
        await reload();

        expect(matrixCalls.length).toBe(1, {message: "the changes are sent once"});
        expect(matrixCalls[0]).toEqual({
            userIds: [11, 12],
            modelIds: [21, 22],
            operations: OPERATIONS,
        });
        expect(readTable().userIds).toEqual([11, 12]);
        expect(readTable().cells).toEqual(expectedCells([11, 12], [21, 22]));

        // Adding a user, and adding the same user twice
        component.onMatrixUserSelected({userId: 13, name: "Carol"});
        component.onMatrixUserSelected({userId: 13, name: "Carol"});
        await reload();
        expect(matrixCalls[1].userIds).toEqual([11, 12, 13], {
            message: "no duplicated user",
        });
        expect(readTable().userIds).toEqual([11, 12, 13]);
        expect(readTable().cells).toEqual(expectedCells([11, 12, 13], [21, 22]));

        // Removing a user from the middle of the selection, through its tag
        component.switchView("matrix");
        await animationFrame();
        await removeTag("Bob");
        await reload();
        expect(matrixCalls[2].userIds).toEqual([11, 13]);
        expect(readTable().userIds).toEqual([11, 13]);
        expect(readTable().cells).toEqual(expectedCells([11, 13], [21, 22]), {
            message: "the remaining users keep their own values",
        });
        expect(getFixture().querySelectorAll("thead tr:nth-child(2) th").length).toBe(
            2 * OPERATIONS.length,
            {message: "the operation columns do not depend on the number of users"}
        );
    });

    test("removing every user, then adding one back", async () => {
        const {component, matrixCalls, reload} = await mountVisualizer();

        component.onMatrixModelSelected({
            modelId: 21,
            label: "Sales Order (sale.order)",
        });
        component.onMatrixUserSelected({userId: 14, name: "Dave"});
        await reload();
        const first = readTable();
        expect(first.cells).toEqual(expectedCells([14], [21]));

        component.switchView("matrix");
        await animationFrame();
        await removeTag("Dave");
        await reload();
        expect(".o_security_visualizer_matrix").toHaveCount(0);
        expect(matrixCalls.length).toBe(1, {message: "no request without a user"});

        component.onMatrixUserSelected({userId: 14, name: "Dave"});
        await reload();
        expect(readTable()).toEqual(first, {
            message: "reloading gives the same values",
        });
    });
});
