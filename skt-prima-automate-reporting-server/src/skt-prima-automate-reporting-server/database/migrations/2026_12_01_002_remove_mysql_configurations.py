# The MySQL connection moved from the configurations table to the environment / the server's .env
# file (see .env.example). Removes the old rows, including the encrypted password, from databases
# that were already seeded. A no-op on a new database.
def up(connection):
    """Delete the mysql_* rows from `configurations`."""
    connection.execute(
        "DELETE FROM configurations WHERE name IN "
        "('mysql_host', 'mysql_port', 'mysql_database', 'mysql_user', 'mysql_password')"
    )
