# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import HttpCase, tagged

# Adds <i class="fa fa-check"> to the backend and checks it gets the Font Awesome
# font family and the check mark in its ::before, and that the font file is loaded.
CHECK = r"""
(function () {
    const t0 = Date.now();
    (function poll() {
        if (!document.querySelector(".o_navbar")) {
            if (Date.now() - t0 > 60000) {
                console.error("web client did not load");
            } else {
                setTimeout(poll, 500);
            }
            return;
        }
        const icon = document.createElement("i");
        icon.className = "fa fa-check";
        document.body.appendChild(icon);
        const family = getComputedStyle(icon).fontFamily;
        const content = getComputedStyle(icon, "::before").content;
        if (!/Font ?Awesome/i.test(family)) {
            return console.error("fa icon has no Font Awesome font family: " + family);
        }
        // "\f00c" is the check mark of Font Awesome.
        if (content !== '""') {
            return console.error("fa-check has no check mark in ::before: " + content);
        }
        const [fontFamily] = family.split(",");
        document.fonts.load("900 1em " + fontFamily, "").then((fonts) => {
            if (fonts.length && fonts.every((f) => f.status === "loaded")) {
                console.log("test successful");
            } else {
                console.error(
                    "font file not loaded for " + fontFamily + ": " + fonts.length
                );
            }
        });
    })();
})();
"""


@tagged("post_install", "-at_install")
class TestBaseFontawesome(HttpCase):
    def test_fa_icon_has_font_awesome_font(self):
        self.browser_js("/odoo", CHECK, login="admin", timeout=120)
