/** @odoo-module **/

/** Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
 * License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
 */

import {Component, useState} from "@odoo/owl";

/**
 * Collapsible card with a ``title`` slot, an optional ``badges`` slot always
 * visible in the header, and the body as default slot.
 */
export class StepCard extends Component {
    static template = "security_visualizer.StepCard";
    static props = {
        icon: {type: String, optional: true},
        open: {type: Boolean, optional: true},
        slots: {
            type: Object,
            shape: {
                default: Object,
                title: Object,
                badges: {type: Object, optional: true},
            },
        },
    };
    static defaultProps = {
        open: false,
    };

    setup() {
        this.state = useState({open: this.props.open});
    }

    toggle() {
        this.state.open = !this.state.open;
    }
}
