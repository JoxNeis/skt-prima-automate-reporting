# MySQL / MariaDB set-up of a server device

The inspection database the server reads. Run the files **in this order**:

| File | Creates |
| --- | --- |
| `01_schema.sql` | Database `sampoerna`, the tables (`form_setting`, `member`, `setting`, `process_header`, `process_raw`, `process_result`), and their primary keys, foreign keys, unique keys and **indexes** |
| `02_views.sql` | The views `result_per_header`, `measurement_per_header`, **`summary_report`** (what the server reads) and `measurement_report` |
| `03_seed.sql` | The reference rows of `form_setting` and `setting` |

> [!WARNING]
> `01_schema.sql` starts with `DROP DATABASE IF EXISTS sampoerna`. Running it on a device that already has data **deletes every inspection**. Only run it on a new device, or after a backup.

`02_views.sql` and `03_seed.sql` don't select a database, so pass `sampoerna` to them. A PowerShell script can run them like this, with MariaDB's or MySQL's client on `PATH`:

```powershell
$folder = "skt-prima-automate-reporting-server\set-up\mysql"
$mysql  = "mysql"                      # or the full path, such as "C:\Program Files\MariaDB 10.11\bin\mysql.exe"
$user   = "root"

Get-Content "$folder\01_schema.sql" -Raw | & $mysql -u $user -p
Get-Content "$folder\02_views.sql"  -Raw | & $mysql -u $user -p sampoerna
Get-Content "$folder\03_seed.sql"   -Raw | & $mysql -u $user -p sampoerna
```

Then set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE` (`sampoerna`), `MYSQL_USER` and `MYSQL_PASSWORD` in `skt-prima-automate-reporting-server/.env` (copy `.env.example`), open the settings page (`setting-server.bat`), and click **Check settings**.

These files are the v2 `set-up/` folder, unchanged.
