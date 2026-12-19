Upload an image: the *License & AI* tab of the attachment shows what its
metadata says.

In code:

- `env["ir.attachment"]._license_extract_metadata(content)` returns the
  license values embedded in image bytes, e.g. of a downloaded picture
  before it is converted. Modules extend it to read other formats.
- Creating or writing with the context key `attachment_license_no_extract`
  skips reading the embedded metadata.
- Fields listed by `_get_license_reset_fields()` describe the stored bytes
  (e.g. the state of a signature): they are emptied, or read again, when
  the content is replaced.
