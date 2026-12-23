Open an attachment (*Settings \> Technical \> Database Structure \>
Attachments*) and fill in the *License & AI* tab. The list of
attachments has filters for content made with AI and for content without a
license, and can be grouped by license.

In code:

- `attachment.license_credit_text` is the credit line; override
  `_compute_license_credit_text()` to word it differently.
- `attachment._copy_license_to(other_attachments)` copies the license
  fields, e.g. to a resized or converted copy of an image.
- `env["attachment.license"]._find_by_url(url)` returns the license whose
  text is at the URL, e.g. a Creative Commons link.
