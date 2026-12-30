**Installing the module revokes every portal link, invitation and password reset
link already sent.** It cannot be
undone: back up the database first. Customers need a new email to get back in, and pending users a new invitation.

The lifetime is 30 days by default for every company.

Go to *Settings* and set *Token Expiration > Lifetime* (in days). Zero means
tokens never expire.

Saving a lifetime also applies it to the links already shared: from that moment
they expire at most that many days later. Removing or raising the lifetime does
not extend the tokens that already have an expiration date.

Pending invitations are also shortened when the company lifetime is reduced.
Invitations last at most 6 days; a shorter positive company lifetime shortens
them further. A company lifetime of zero still leaves the 6-day invitation cap.
Password reset links keep their Odoo supplied expiration.

Review or revoke portal links at *Settings > Users & Companies > Access Tokens*.
Invitations and password resets have a separate *Invitations and Resets* menu
beside it. That list shows contact, type, expiration and validity without
exposing the secret token.

Each company has its own lifetime. Records without a company follow the one of
the main company.
