# How the project is put together

The project has two sides:

- The **server** runs on each production device. It reads new IPC samples from MySQL and sends them to the client.
- The **client** runs on one office PC. It asks every server for its report, calculates it, archives it and appends it to the Excel workbooks.

```text
Server device                          Client device
MySQL (summary_report view)
   |
run_server.py  ---- TLS + JSON ---->   run_client.py
                                          |
                                          1. check and calculate the report
                                          2. write the archive (one file per Set Sample)
                                          3. append to SKT PRIMA MONITORING PLANT
                                          4. append to SKT DATABASE IPC
```

## What happens to one report

| Step | Done by | What it does |
| --- | --- | --- |
| 1. Get the report | `src/run_client.py`, `src/client/tcp_client.py` | Connects to each server in `SERVER_IP_ADDRESSES` and receives its JSON report |
| 2. Check it | `src/client/report_conversion.py` | Checks the JSON, finds each sample's model from `GROUP_MODELS`, reads PLANT / LOKASI / BAGIAN |
| 3. Calculate | `src/client/calculation.py` | Calculates every value: CW, averages, VFI, %In Spec, targets, dates |
| 4. Number it | `src/client/response_ids.py` | Gives each row its `ID tanggapan` (`YYMMDD###`), continuing from `cache/last-response.json` |
| 5. Archive | `src/client/archive.py` | Writes `SKT_PRIMA_<PLANT>_<UNIT>_YY_MM_DD_SS_NNNN.xlsx`, one per Set Sample |
| 6. Append | `src/client/excel_database.py` | Opens a hidden Microsoft Excel, adds the rows to both workbooks' tables, saves, closes Excel |
| 7. Coordinate | `src/client/append_to_database.py` | Runs steps 2–6 in order. If something fails before saving, it changes nothing and deletes that run's archives |

## Folders and files

### Client (`src/client/`)

| File | Purpose |
| --- | --- |
| `report_settings.py` | **The rules management may change**: output columns, defects, VFI numbers, brand codes, plants, archive name. See [report-settings.md](report-settings.md) |
| `append_to_database.py` | The whole client flow, from a received report to the saved workbooks |
| `report_conversion.py` | Checks the server's JSON and turns each sample into a calculated record |
| `calculation.py` | The SKT DATABASE IPC calculation |
| `archive.py` | Creates the archive workbook (with openpyxl; it's always a new file) |
| `excel_database.py` | Appends rows through Excel (pywin32), so dashboards and charts in the workbooks are kept |
| `response_ids.py` | The `ID tanggapan` numbering and `cache/last-response.json` |
| `configuration.py` | Reads `config/client-config.json`: output files, group models, server list |
| `brands.py`, `inspec.py` | Read `config/brand-config.json`: brands, models, targets and tolerances |
| `values.py` | Small helpers: numbers, names, time zone |
| `errors.py` | The error types; each message says what to fix |
| `tcp_client.py` | The TLS connection to a server |

### Server (`src/server/`)

| File | Purpose |
| --- | --- |
| `tcp_server.py` | Accepts clients over TLS, one thread per client |
| `message_handler.py` | Answers a report request: the report plus `server_config` |
| `reporting.py` | Reads the samples not sent yet from MySQL; remembers what was sent in `cache/last_report_sent.json` |
| `server_config.py` | Reads `config/server-config.json`: PLANT, LOKASI, BAGIAN, machine name and serial code |

### Shared and the rest

| Path | Purpose |
| --- | --- |
| `src/shared/` | Settings and message framing used by both sides |
| `src/tls/` | Creates and loads the TLS certificate |
| `src/managers/` | `.env` and MySQL access |
| `src/settings_editor/`, `settings/` | The browser settings pages opened by the `setting-*.bat` files |
| `src/run_*.py`, `*.bat` | Entry points: run the server, run the client, open a settings page |
| `set-up/` | The MySQL tables and the `summary_report` view the server reads |
| `config/*.example` | Templates of the config files; the real files stay on each device |
| `tests/` | Unit and end-to-end tests: `python -m unittest discover -s tests` |

## Where each setting lives

| What | Where | Edited with |
| --- | --- | --- |
| Calculation rules and output columns | `src/client/report_settings.py` | A text editor |
| Targets and tolerances of each brand | `config/brand-config.json` | `setting-brand.bat` |
| Output file paths, group → model, server list | `config/client-config.json` | `setting-client.bat` |
| Plant, location, Bagian, machine of a server | `config/server-config.json` on that server | `setting-server.bat` |
| Database connection, IP addresses | `.env` on each device | A text editor |
