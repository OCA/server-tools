When an image is uploaded or its content replaced, the fields of
`attachment_license` are filled from the metadata embedded in the file:

- **author**: XMP dc:creator or dc:rights, else EXIF Artist, IPTC
  By-line, EXIF Copyright or IPTC Copyright Notice;
- **license**: the license whose URL matches XMP xmpRights:WebStatement or
  cc:license;
- **AI content**: from the IPTC digital source type
  (Iptc4xmpExt:DigitalSourceType): `trainedAlgorithmicMedia` is *Generated
  with AI*, `compositeWithTrainedAlgorithmicMedia` *Edited with AI*.

The metadata is read before Odoo resizes a big image, which removes it.
Only empty fields are filled: values given on upload, or already set, are
kept.

`attachment_license_c2pa` reads C2PA Content Credentials in addition.
