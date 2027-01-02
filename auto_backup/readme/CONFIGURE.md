Go to *Settings -\> Database Structure -\> Automated Backup* to create
your configurations for each database that you needed to backups.

## Verify the SFTP server identity

pysftp verifies the identity of the SFTP server by default, using the host
keys stored in the `~/.ssh/known_hosts` file of the Odoo user.

The **SFTP Host Keys** field accepts a single OpenSSH public key: either a
bare key or one line of the output of `ssh-keyscan`. Copy one of the lines
printed by `ssh-keyscan`; pysftp verifies the server against one key only.

    ssh-keyscan -p <port> your.sftp.server

where `<port>` is the configured **SFTP Port**.

When the field is filled in, only that key is accepted for the configured
server, and the local `~/.ssh/known_hosts` file is ignored.

Enable **Ignore Host Key** to skip the verification altogether; the form
shows a warning while it is enabled.

When the field is empty, the local `~/.ssh/known_hosts` file is used
instead. If it holds no key for this host, the connection is refused with an
explanatory error. The *Test SFTP Connection* button applies the same rules.

With a port other than 22, `ssh` stores the key as `[host]:port` in
`known_hosts`, which is not matched from the configured host name, so that
case needs **SFTP Host Keys**.
