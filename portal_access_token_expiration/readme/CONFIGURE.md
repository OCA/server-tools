**Installing the module revokes every portal link, invitation and password reset
link already sent.** It cannot be
undone: back up the database first. Customers need a new email to get back in, and pending users a new invitation.

The lifetime is 30 days by default for every company.

Go to *Settings* and set *Token Expiration > Lifetime* (in days). Zero means
tokens never expire.

Saving a lifetime also applies it to the links already shared: from that moment
they expire at most that many days later. Removing or raising the lifetime does
not extend the tokens that already have an expiration date.

Each company has its own lifetime. Records without a company follow the one of
the main company.
