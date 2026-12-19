Reads the [C2PA](https://c2pa.org) Content Credentials embedded in
uploaded images and fills the fields of `attachment_license` from them:

- **AI content**: *Generated with AI* when the image was created by a
  generative model (IPTC digital source type `trainedAlgorithmicMedia`),
  *Edited with AI* when AI was used to change it or a part of it, also in
  the history of the image (its ingredients);
- the **AI tool**, from the software agent of that action or the claim
  generator;
- the **author**, from a `stds.schema-org.CreativeWork` assertion, and the
  **license**, from its `license` link.

It also stores who signed the credentials, their validation state and the
manifest itself. OpenAI, Google, Adobe Firefly, Microsoft and others sign
the images they generate this way.

Content Credentials are removed when an image is re-encoded, e.g. resized,
or stripped on purpose: an image without them may still be made with AI.
They are read before Odoo resizes an uploaded image.
