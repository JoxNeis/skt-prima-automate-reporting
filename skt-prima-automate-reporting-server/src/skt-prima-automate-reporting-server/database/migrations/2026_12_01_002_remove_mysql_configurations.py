def up(connection):
    connection.execute(
        "DELETE FROM configurations WHERE name IN "
        "('mysql_host', 'mysql_port', 'mysql_database', 'mysql_user', 'mysql_password')"
    )
