Odoo sends links by email that open records in the portal without logging in.
Their access token never expires, so anyone who gets hold of an old email keeps
the access.

This module gives those tokens a lifetime and revokes the ones already sent.
