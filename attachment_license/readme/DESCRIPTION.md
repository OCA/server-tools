This module records where an attachment, typically an image, comes from
and under which terms it may be used:

- the **license** (All Rights Reserved, CC0, the Creative Commons 4.0
  licenses, Unsplash, Pixabay, Pexels, ... and any you add),
- the **author** or rights holder to credit, and the **source** of the
  content,
- whether the content was **generated or edited with AI**, and with which
  tool.

From these it builds a **credit line** (e.g. "© Jane Doe · CC BY 4.0 ·
Generated with AI") to show next to the content.

The fields are filled in by hand or by other modules; this module does
not change how attachments are created. `attachment_license_embedded` fills
them from the EXIF, IPTC and XMP metadata of uploaded images, and
`attachment_license_c2pa` from C2PA Content Credentials, which AI image
generators embed.
