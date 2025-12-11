Go to *Settings -> Database Structure -> Automated Backup* to
create your configurations for each database that you needed
to backups.

Verify the SFTP server identity
-------------------------------

pysftp verifies the identity of the SFTP server by default, using the host
key stored in the ``~/.ssh/known_hosts`` file of the Odoo user.

The **SFTP Host Keys** field accepts one OpenSSH public key: either a bare
key or one line of the output of ``ssh-keyscan``. To obtain it, run::

    ssh-keyscan -p <port> your.sftp.server

where ``<port>`` is the configured **SFTP Port**, and copy one of the
printed lines. pysftp verifies the server with a single key, so only one
key can be configured.

When the field is filled in, only that key is accepted for the configured host
and the local ``~/.ssh/known_hosts`` file is ignored.

Enable **Ignore Host Key** to skip the verification altogether; the form
shows a warning while it is enabled.

When neither the field nor the ``known_hosts`` file provides a key for the
configured host, the connection is refused with an explanatory error. The
*Test SFTP Connection* button applies the same rules.

With a port other than 22, ``ssh`` stores the key as ``[host]:port`` in
``known_hosts``, which is not matched from the configured host name, so
that case needs **SFTP Host Keys**.
