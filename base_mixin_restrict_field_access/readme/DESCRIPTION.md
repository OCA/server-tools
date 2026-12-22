This module helps developers restrict the access to fields at record level,
in a secure and flexible way.

It provides the abstract model `restrict.field.access.mixin`. A model which
inherits it can decide, for each record and each field, whether the current
user may read or write the field:

- reading a restricted field (form, list, `read()`) raises an access error;
- restricted fields are left out of `create()`, `write()` and `copy()`
  values;
- restricted fields are exported empty;
- searching on a restricted field only returns the records where the field is
  accessible (when the model provides a domain for it);
- in form views, the fields the user cannot write become read-only.

This module is a technical dependency: it does nothing by itself, you need to
write code to use it.
