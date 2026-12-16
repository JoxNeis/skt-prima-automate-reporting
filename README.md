# SKT PRIMA Automated Reporting (v3)

Automated IPC quality-report transfer from the production devices (servers) to the SKT PRIMA Excel workbooks (client).

The client asks each server device for its new inspection samples over TLS 1.3. The server reads them from MySQL and sends them. The client calculates them, archives them, and appends them to SKT PRIMA MONITORING PLANT, SKT DATABASE IPC, and the ANOMALY workbook. It then tells the server whether that worked. The server only marks samples as delivered after a **success** reply, so a failed or interrupted run sends the same samples again next time.

## Contents

- [How it works](#how-it-works)
- [Requirements and installation](#requirements-and-installation)
- [Setting up a server device](#setting-up-a-server-device)
- [Setting up the client](#setting-up-the-client)
- [Running](#running)
- [Settings pages](#settings-pages)
- [What the client writes](#what-the-client-writes)
- [Retries and the report history](#retries-and-the-report-history)
- [Changing the rules](#changing-the-rules)
- [Network (direct Ethernet)](#network-direct-ethernet)
- [Project layout](#project-layout)
- [Troubleshooting](#troubleshooting)
- [Security notes](#security-notes)

## How it works

```text
Server device (one per machine)                     Client PC (one)
MySQL summary_report view
   |
server: samples after last_data_date (Configuration)
   |                <---- 1. request (unique token) ----
   |                ----- 2. report (token + samples) -->  3. calculate (groups -> brand -> specification)
   |                                                       4. archive (new workbook per date + Set Sample, always kept)
   |                                                       5. append (Excel): MONITORING PLANT, DATABASE IPC, ANOMALY
   |                <---- 6. result (token + success | failed)
success -> last_data_date = the report's newest End, so the next report starts after it
failed  -> last_data_date unchanged, so the same samples are sent again
(sent_reports logs every report)
```

- The server serves **one client connection at a time** and keeps running after each one disconnects.
- Each device keeps its settings in its own **SQLite** database, edited on a **settings web page**. The one exception is the server's MySQL connection, which is read from environment variables or `skt-prima-automate-reporting-server/.env`.
- Each server creates its own TLS certificate. The client trusts a device only through the certificate in that device's **device file**, which you download from the server's settings page and import on the client's.

## Requirements and installation

- Windows, Python 3.10 or newer.
- Server: its MySQL/MariaDB inspection database. To create it on a new device, see [skt-prima-automate-reporting-server/set-up/mysql](skt-prima-automate-reporting-server/set-up/mysql/README.md) (schema + indexes, views, seed; for a set-up script).
- Client: Microsoft Excel, run by a logged-in user (rows are appended through Excel so the workbooks' dashboards, tables and formulas are kept).

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

The `.bat` files use `.venv` when it exists, otherwise Python on `PATH`.

## Setting up a server device

1. Copy `skt-prima-automate-reporting-server/.env.example` to `skt-prima-automate-reporting-server/.env` and fill in the inspection database's connection: `MYSQL_HOST`, `MYSQL_PORT` (default `3306`), `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`. Environment variables of the same name take precedence. Changes apply on the next report, without a restart.
2. Double-click **`setting-server.bat`**. The first run creates the database (`database/database.sqlite3`) and opens the settings page.
3. In **Configuration**, fill in:

   | Name | Value |
   | --- | --- |
   | `device_name`, `serial_code` | This machine, such as `SKT CIGARETTE INSPECTION GEDUNG 14` / `001-3108-009` |
   | `plant`, `building`, `unit`, `bagian` | Where it is, such as `RK2` / `GEDUNG 14` / `UNIT 6` / `Rolling & Cutting` |
   | `ip_address` | The IP the client connects to. Leave it empty to use the detected one |
   | `listen_host`, `listen_port` | Where the server listens (default `0.0.0.0`, `5000`) |
   | `report_view`, `report_end_column` | Default `summary_report` and `End` |
   | `last_data_date` | The `report_end_column` value of the newest sample delivered, such as `2026-11-30 10:05:00`. The next report sends the samples after it. Empty = every sample. Updated automatically after each successful report; edit it to send samples again or to skip old ones |

4. Click **Check settings**: every line should start with `OK`, including the MySQL connection.
5. Click **Download device file**. This gives you `device-<serial>.json`, which holds the identity, address and TLS certificate. Copy it to the client PC, for example on a USB stick.
6. Close the settings window and double-click **`run-server.bat`**. Leave it running.

## Setting up the client

1. Double-click **`setting-client.bat`**.
2. **Import device file** for each server device. A device with the same serial code is updated, so you can import again after a server's IP or certificate changes. Then set each device's **Last ID tanggapan** in **Devices**: the last "ID tanggapan" written for that device in SKT DATABASE IPC (such as `261106003`). Each device keeps its own value, updated automatically after each of its reports and kept when its device file is imported again.
3. **Configuration**:

   | Name | Value |
   | --- | --- |
   | `monitoring_workbook_path` | SKT PRIMA MONITORING PLANT `.xlsx` (worksheet `DATABASE`) |
   | `report_workbook_path` | SKT DATABASE IPC `.xlsx` (worksheet `IPC_SKT`) |
   | `anomaly_workbook_path` | ANOMALY `.xlsx`. Created automatically on the first anomaly if it doesn't exist |
   | `archive_folder_path` | Folder for the archives |
   | `client_bind_ip` | Optional, see [Network](#network-direct-ethernet) |

4. **Brands**, **Subbrands**, **Specifications**: each brand's targets, tolerances and **anomaly tolerances** (CW, BE, ME), with a validity period. A subbrand is a model such as `DSS12` and **belongs to a brand**; its id is the *Brand Code*. The seed adds the v2 models, with a brand per model prefix (rename them as needed).
5. **Groups**: every group in the report (`Nama Group / Cell`, such as `G14 - CELL 7`) with **its own brand** and, optionally, its subbrand/model, which must belong to that brand.
6. **Non-conformities** and **Categories**: the defects counted in the report (seeded with the v2 list: code, report column, severity), each with a **category** whose multiplier is used in the VFI (`H` = 1, `L` = 0.1).
7. Click **Check settings**.

## Running

| What | Double-click | Or from the repository folder |
| --- | --- | --- |
| Server | `run-server.bat` | `python skt-prima-automate-reporting-server\src\skt-prima-automate-reporting-server` |
| Client: every device | `run-client.bat` | `python skt-prima-automate-reporting-client\src\skt-prima-automate-reporting-client` |
| Client: one device | | `... skt-prima-automate-reporting-client run <id, name, serial code or IP>` |
| Settings pages | `setting-server.bat`, `setting-client.bat` | `... settings` |

The client prints one line per device (`OK` / `FAILED` with the reason) and exits with code 1 if any device failed, so it can be scheduled with Windows Task Scheduler. When every device was delivered, the `run-client.bat` window closes after 10 seconds (press a key to close it sooner; `CLOSE_AFTER_SECONDS` in the file). When a device failed, it stays open until a key is pressed, so the error can be read.

Both show a **progress bar** for every step, with the log lines above it:

```text
[1/3] GEDUNG 14 [##############----------]  60% 4/10 Calculating | 12/40 samples
Client 10.0.0.9:51234 [########----------------]  33% 3/6 Creating report | 2/3 reading MySQL summary_report after 2026-11-30 10:05:00
```

| Bar | Steps |
| --- | --- |
| Client, one per device | Connecting, Requesting report, Receiving report (bytes), Calculating (samples), Writing archives (files), Opening workbooks, Appending rows (per workbook), Saving workbooks, Saving IDs, Sending result |
| Server, one per client | TLS handshake, Waiting for request, Creating report (settings, MySQL, recording), Sending report (bytes), Waiting for client result, Saving result |
| Both, at start-up | Database: Checking, Migrating, Seeding. Server start: Preparing TLS, Reading settings, Checking report history, Opening port |

When the output isn't a console (Task Scheduler, or redirected to a file), each step is printed once as a plain line instead.

## Settings pages

Each page lists every table on the left. For the selected table you can:

- **View** its rows in the grid. Hover over a column header marked ⓘ to read its note.
- **Change a value in its cell**: click the cell (or select it and start typing) and type. **Enter** saves, **Esc** cancels, **Tab** / **Shift+Tab** save and move to the next / previous cell, and clicking elsewhere also saves. A choice picked from a list is saved at once. While a cell is being edited, its column's note is shown above the grid. If a value is refused, the message says why and the cell stays open to fix it (or Esc to undo). The arrow keys move between cells.
- **Edit all fields** of the selected row in a form, with every note and the fields not shown in the grid (such as a device's TLS certificate).
- **Create** a row with **New**.
- **Delete** the selected row.

The pages only open on the same PC (`127.0.0.1`, server port 8765, client port 8766). Requests from other websites are refused. Values are checked by the same models the reports use, so an invalid IP or a negative tolerance is rejected with a message.

## What the client writes

Every row gets a **UUID** `PLANT_UNIT_YYMMDD_NNNN` (such as `RK2_UNIT-6_261130_0001`: the device's plant and unit, the inspection date, and a counter per plant + unit + date). It is written to the `UUID` column of **every** workbook, so a row can be found in each of them. A missing `UUID` column is added at the end of the existing workbooks' tables on the first run. A retried report keeps its UUIDs, because the counter is saved only once the rows reached the workbooks.

| Output | How |
| --- | --- |
| **Archive** | A new workbook per **report date** and **Set Sample**: `<archive_folder>/<PLANT>/<year>/<week>/PLANT_GEDUNG_UNIT_YYMMDD_YYMMDDHHMMSS_SS_NNN.xlsx`. In order: the report (inspection) date, when the archive was created, the Set Sample, and a sequence number. Spaces become `-`. **Archives are never deleted**, even if a later step fails |
| **SKT PRIMA MONITORING PLANT** | Every inspection is appended to `DATABASE` |
| **SKT DATABASE IPC** | Every inspection is appended to `IPC_SKT`, with a new ID tanggapan that continues after the device's Last ID tanggapan (on the same day) |
| **ANOMALY** | Inspections with any UB, UH or CW reading further from the brand's target than its anomaly tolerance. The `ANOMALY` column says which (`BE`, `ME`, `CW`) |

Formats in every workbook come from `config.py` on the client:

- Dates: `DD-MMM-YYYY`, such as `30-Nov-2026` (`EXCEL_DATE_FORMAT`). Dates with a time: `DD-MMM-YYYY hh:mm:ss`.
- Decimal numbers show `DISPLAY_DECIMAL_DIGIT` digits (`0.00`). Whole-number columns show `0`: NO, ID tanggapan, Set Sample, IDs, defect counts, Brand Code.
- Values are stored at full precision; only the display is rounded.

The calculation (CW ranges, averages, VFI, %In Spec, % O, targets) is the same as in v2. VFI and the in-spec fields are only filled for the `Rolling & Cutting` bagian.

## Retries and the report history

- The next report holds the samples whose `End` (`report_end_column`) is after **`last_data_date`** in the server's Configuration. It is set to the report's newest `End` only after the client replies **success**. A failed or interrupted report leaves it unchanged, so the same samples are sent again.
- To send samples again, set `last_data_date` to an earlier date and time on the server's settings page, such as `2026-12-12 06:00:00`. To send every sample, empty it. To skip old samples, set it later. **Check settings** shows where the next report starts and how many samples are waiting.
- The server's **Report history** (`sent_reports`) is a log with one row per request: the token, the status (`pending` → `success` | `failed`), the number of samples, and the newest `End`. It doesn't decide where the next report starts.
- The client replies `failed` when nothing reached the workbooks, for example when a workbook is open in Excel, a group isn't configured, or Excel is missing. Running again sends the same samples.
- If some workbooks were saved but a later one couldn't be, the client still replies `success`, so the saved rows aren't duplicated. It logs which workbook needs the rows, which you can copy from the archive.
- If the client disconnects without replying, the report counts as failed. Reports still `pending` when the server restarts are marked failed.

## Changing the rules

Edit `skt-prima-automate-reporting-client/src/skt-prima-automate-reporting-client/report_settings.py` for:

- the view column names,
- the VFI formula constants,
- the CW ranges,
- the plant factories,
- the archive name,
- the **output columns** of each workbook (`ARCHIVE_COLUMNS`, `MONITORING_PLANT_COLUMNS`, `DATABASE_IPC_COLUMNS`, `ANOMALY_COLUMNS`).

Defects, brands, specifications and groups are edited on the settings page instead.

## Network (direct Ethernet)

When the client and a server are connected directly by cable, Windows may route traffic through Wi-Fi or a VPN instead. Find each PC's Ethernet IPv4 address with `ipconfig`. On the server, set `ip_address` (and optionally `listen_host`) to its Ethernet IP and download the device file again. On the client, import it and set `client_bind_ip` to the client's own Ethernet IP.

Automatic `169.254.x.x` addresses can change. For a permanent link, use static addresses on an unused private subnet, such as `192.168.50.1` for the server and `192.168.50.2` for the client, and confirm the subnet with your network administrator.

The certificate is issued to the fixed name `skt-prima-reporting-server`, not an IP, so it stays valid when an IP changes. Only the IP in the device row needs updating.

## Project layout

Both packages share the same layout:

```text
skt-prima-automate-reporting-<client|server>/src/skt-prima-automate-reporting-<client|server>/
  __main__.py       commands: run (default), settings, migrate
  config.py         constants (formats, ports, timeouts, configuration names)
  models/           validated data classes
  dao/              SQL
  database/         SQLite: migrations/ (one .py per change) and seeds/ (.csv), applied at start-up
  services/         the work (TCP + TLS, reporting, Excel, MySQL, ...)
  utils/            small helpers; message_framing.py and protocol.py are identical on both sides
  web/              settings page: crud.py, web_server.py and pages/ are identical on both sides
```

| Client service | Does |
| --- | --- |
| `fetch_service` | Asks each device, in turn |
| `tcp_client_service` | The TLS 1.3 exchange: request → response → result |
| `processing_service` | Calculate → archive → append → save the last ID tanggapan |
| `record_service`, `calculation_service` | Check and calculate the samples |
| `archive_service` | The archives |
| `monitoring_service`, `report_service`, `anomaly_service` | The three appended workbooks |
| `excel_service`, `pywin_service` | Worksheet appends and formats, and the hidden Excel |

| Server service | Does |
| --- | --- |
| `tcp_server_service` | Accepts one client at a time over TLS 1.3 and keeps running |
| `job_service` | The report job and `sent_reports` |
| `mysql_service` | Reads the samples |
| `settings_service`, `tls_service` | Settings (configurations table + `.env`) and the certificate |

## Troubleshooting

| Message | Fix |
| --- | --- |
| `... is open in Excel` | Close the workbook (or delete the leftover `~$...` lock file) and run again. The report is resent |
| `These groups aren't in the groups table` | Add the group with its brand on the client's settings page, then run again |
| `These brands have no specification valid on the inspection date` | Add a specification whose validity covers that date |
| `Device ... has no TLS certificate` | Import the device file from the server |
| `certificate verify failed` | The server's certificate changed. Download its device file again and import it |
| `connection ... failed` | Check that the server is running, its `ip_address` / `listen_port`, the firewall (allow the port), and `client_bind_ip` |
| `MySQL: ...` on the server check | Check the `MYSQL_*` values in `skt-prima-automate-reporting-server/.env` (or the environment) |

## Security notes

- Never copy `certs/server.key` or the server's `.env` (it holds the MySQL password in plain text) off the server device. Both are git-ignored, as is every `database.sqlite3`. Limit who can read the `.env` file.
- The device file only holds the public certificate and the device's identity.
- The settings pages only accept requests from the same PC.
