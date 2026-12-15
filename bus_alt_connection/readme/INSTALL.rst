You don't need to install this module in the database(s) to enable it.

But you need to load it server-wide:

* By starting Odoo with ``--load=web,bus_alt_connection``

* Or by updating its configuration file:

.. code-block:: ini

  [options]
  (...)
  server_wide_modules = web,bus_alt_connection

Loading it server-wide is mandatory: the cron workers open their listening
connection at startup, before any database registry is loaded. If the module
is only loaded as part of a database's registry, the cron connection is
silently not redirected.
