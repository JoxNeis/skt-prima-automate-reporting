# SKT PRIMA Automated Reporting

Automated IPC quality-report transfer from production server devices to the SKT PRIMA Excel workbooks.

A client device requests new quality-report samples from one or more server devices over TLS. Each server reads unsent samples from MySQL, returns them as JSON, and the client validates and calculates them, archives the result, and appends it to SKT PRIMA MONITORING PLANT and SKT DATABASE IPC.

For what each part of the code does, see [docs/README.md](docs/README.md). To change the reporting
rules, see [docs/report-settings.md](docs/report-settings.md).

## Table of contents

- [SKT PRIMA Automated Reporting](#skt-prima-automated-reporting)
  - [Table of contents](#table-of-contents)
  - [How it works](#how-it-works)
  - [Requirements](#requirements)
  - [Installation](#installation)
    - [Server device](#server-device)
    - [Client device](#client-device)
  - [Quick start](#quick-start)
    - [Run from a terminal](#run-from-a-terminal)
  - [Configuration](#configuration)
    - [Client configuration](#client-configuration)
    - [Brand configuration](#brand-configuration)
    - [Server configuration](#server-configuration)
  - [Settings pages](#settings-pages)
  - [Reporting flow](#reporting-flow)
    - [Client modules](#client-modules)
  - [Changing the rules (report\_settings.py)](#changing-the-rules-report_settingspy)
  - [Calculation](#calculation)
  - [Brands, models and in-spec requirements](#brands-models-and-in-spec-requirements)
  - [Response IDs and archives](#response-ids-and-archives)
    - [Response IDs](#response-ids)
    - [Archives](#archives)
  - [Network configuration](#network-configuration)
  - [Direct Ethernet setup on Windows](#direct-ethernet-setup-on-windows)
    - [1. Find each Ethernet IP](#1-find-each-ethernet-ip)
    - [2. Configure `.env`](#2-configure-env)
    - [3. Copy the TLS certificate](#3-copy-the-tls-certificate)
    - [4. Test the connection](#4-test-the-connection)
    - [Keep the addresses stable](#keep-the-addresses-stable)
  - [Testing](#testing)
  - [Troubleshooting](#troubleshooting)
  - [Security notes](#security-notes)

## How it works

```text
MySQL on server device
        |
        v
Server reads unsent IPC samples
        |
        | TLS + JSON
        v
Client validates the report and calculates it (SKT DATABASE IPC calculation)
        |
        +--> 1. Creates an archive workbook per Set Sample
        |
        +--> 2. Appends rows to SKT PRIMA MONITORING PLANT
        |
        +--> 3. Appends rows to SKT DATABASE IPC
```

The client processes the devices listed in `SERVER_IP_ADDRESSES` one at a time. If one server fails, the remaining servers are still processed. At the end of the run, the client reports which servers failed.

## Requirements

- Windows server and client devices
- Python available on `PATH`, or a project-level `.venv`
- MySQL access from the server device
- The SKT PRIMA MONITORING PLANT and SKT DATABASE IPC workbooks on the client device (copied from their templates)
- Microsoft Excel on the client device, which appends the rows. The client must be run by a logged-in user (for example with `run-client.bat`), not as a Windows service
- Network connectivity between the client and each server

## Installation

Clone the repository:

```powershell
git clone https://github.com/ThePerfectJox/skt-prima-automate-reporting.git
cd skt-prima-automate-reporting
```

### Server device

```powershell
python -m pip install -r requirements.txt
```

### Client device

The client only requires the following packages:

```powershell
python -m pip install python-dotenv==1.2.4 openpyxl==3.1.5 tzdata==2026.3 pywin32==312
```

`openpyxl` writes the archives, `pywin32` lets Microsoft Excel append the rows to the workbooks, and `tzdata` provides the Asia/Jakarta time zone.

Create `.env` from its template:

```powershell
Copy-Item .env.example .env
```

The config files in `config/` are not in the repository; only their `.example` templates
(with dummy data) are. Create each device's own files with the [settings pages](#settings-pages):

- Server device: `server-setting.bat`
- Client device: `brand-setting.bat` first, then `client-setting.bat`

You can also copy a `.example` file without its `.example` suffix and edit it by hand.

## Quick start

Double-click a `.bat` file in the project folder:

| File | Device | What it does |
| --- | --- | --- |
| `run-server.bat` | Server | Runs the server until <kbd>Ctrl</kbd>+<kbd>C</kbd> |
| `run-client.bat` | Client | Gets each server's report, archives it and appends it to both workbooks |
| `server-setting.bat` | Server | Edits `config/server-config.json` in the browser |
| `client-setting.bat` | Client | Edits `config/client-config.json` in the browser |
| `brand-setting.bat` | Client | Edits `config/brand-config.json` (brands, models, in-spec) in the browser |

They use `.venv` when one exists; otherwise, they use Python from `PATH`. To stop the server or
a settings page, press <kbd>Ctrl</kbd>+<kbd>C</kbd>.

### Run from a terminal

```powershell
python src/run_server.py
python src/run_client.py [server] [message]
python src/run_settings_editor.py <server|client|brand> [port]
```

`[server]` is optional. It may be:

- An IP address
- A `MACHINE_NAME` from `SERVER_IP_ADDRESSES`
- A `MACHINE_SERIAL_CODE` from `SERVER_IP_ADDRESSES`

Without `[server]`, the client contacts every configured server. An entry with an empty `IP_ADDRESS` is skipped.

On its first run, the server generates its TLS certificate under `certs/`.

## Configuration

| File | Device | Edited with |
| --- | --- | --- |
| `config/server-config.json` | Server | `server-setting.bat` |
| `config/client-config.json` | Client | `client-setting.bat` |
| `config/brand-config.json` | Client | `brand-setting.bat` |

Only the `.example` templates are committed (see `.gitignore`), so each device keeps its own
settings. Relative paths are resolved from the project folder.

### Client configuration

| Setting | Purpose |
| --- | --- |
| `OUTPUT_FILES.ARCHIVE_FOLDER` | Folder for the archive workbooks; created when needed |
| `OUTPUT_FILES.MONITORING_PLANT` | Path to the existing SKT PRIMA MONITORING PLANT workbook |
| `OUTPUT_FILES.DATABASE_IPC` | Path to the existing SKT DATABASE IPC workbook |
| `GROUP_MODELS` | Each group (the report's `Nama Group / Cell`) and the model it makes, such as `"G14 - CELL 7": "DSS12"`. The model must be in `brand-config.json` |
| `SERVER_IP_ADDRESSES` | Server devices to request: machine name, serial code, and IP address |

```json
{
  "OUTPUT_FILES": {
    "ARCHIVE_FOLDER": "C:\\Path\\To\\Archive",
    "MONITORING_PLANT": "C:\\Path\\To\\SKT_PRIMA_MONITORING_PLANT.xlsx",
    "DATABASE_IPC": "C:\\Path\\To\\SKT_DATABASE_IPC.xlsx"
  },
  "GROUP_MODELS": { "G14 - CELL 7": "DSS12", "G14 - CELL 8": "DSS16" },
  "SERVER_IP_ADDRESSES": [
    { "MACHINE_NAME": "DEVICE-01", "MACHINE_SERIAL_CODE": "000-0000-001", "IP_ADDRESS": "192.168.50.1" }
  ]
}
```

The worksheets and columns of both workbooks are in `src/client/report_settings.py` (see
[Changing the rules](#changing-the-rules-report_settingspy)). An older `MASTER_DATA` section is no
longer used; replace it with `OUTPUT_FILES` in `client-setting.bat`.

Group names match ignoring case and repeated spaces. If a report has a group that isn't in
`GROUP_MODELS`, nothing is appended and the error lists every missing group.

### Brand configuration

See [Brands, models and in-spec requirements](#brands-models-and-in-spec-requirements).

### Server configuration

| Setting | Purpose |
| --- | --- |
| `PLANT`, `LOKASI`, `BAGIAN` | Server location metadata written to every report row. `LOKASI` is also the UNIT (archive name and Monitoring Plant `GEDUNG`/`UNIT`); the VFI is only calculated when `BAGIAN` is `Rolling & Cutting` |
| `MACHINE_NAME` | Device name sent with each report and stored in the archive |
| `MACHINE_SERIAL_CODE` | Device identifier checked against the client's configured server entry |

Each server's `MACHINE_NAME` and `MACHINE_SERIAL_CODE` should match its entry in the client's
`SERVER_IP_ADDRESSES` list. The server's IP address is only needed on the client.

## Settings pages

Each settings `.bat` opens a page in the browser, served from the `settings/` folder by
`src/run_settings_editor.py`:

| Page | Port | Sections |
| --- | --- | --- |
| `server-setting.bat` | [8765](http://127.0.0.1:8765/) | Plant, Lokasi, Bagian, machine name and serial code |
| `client-setting.bat` | [8766](http://127.0.0.1:8766/) | Output files: archive folder and both workbooks (with **Browse...**), groups and their models, server devices |
| `brand-setting.bat` | [8767](http://127.0.0.1:8767/) | Brands, their models, and each brand's in-spec requirement |

Each section has its own **Save** button and only changes its own part of the file. A save is
refused with a message when a value is invalid, using the same checks as the programs. The
model list of the client page comes from the brand settings, so set up the brands first.

Keep the terminal open while editing. Press <kbd>Ctrl</kbd>+<kbd>C</kbd> to close it. The pages
accept connections only from the local computer, and don't work when opened directly from the
folder, because a browser page can't save files.

## Reporting flow

`src/run_client.py` processes each server response as soon as it is received:

1. **Get the JSON response** from the server (`status`, `responded_at`, `server_config` and `report.samples`).
2. **Calculate and archive.** Every sample is calculated the way `SKT_DATABASE_IPC_CALCULATION.xlsx` does it (see [Calculation](#calculation)). One archive workbook is written per `Set Sample` (see [Archives](#archives)).
3. **Append** the calculated rows to **SKT PRIMA MONITORING PLANT** (worksheet `DATABASE`) and to **SKT DATABASE IPC** (worksheet `IPC_SKT`).
4. Save the last `ID tanggapan` to `cache/last-response.json`.

The rows are appended by Microsoft Excel itself (through `pywin32`), in a hidden Excel of its own, so everything else in the workbooks is kept as it is: the DASHBOARD, charts, shapes, pivot tables and formatting. Excel's Table is extended, and its formulas and formats are filled into the new rows. Text is always stored as text, so `Tanggal Pemeriksaan` such as `2026-11-23 12:16:16` isn't turned into a date.

Both workbooks are saved together at the end. If anything fails before that (a workbook is open in Excel, a column is missing, a group has no model...), neither workbook changes, and the archives of that run are deleted again, so the report can simply be processed again.

Samples are **not** checked for duplicates: the same report processed twice is appended twice. Each server remembers which samples it already sent (`cache/last_report_sent.json`), so only process a saved report JSON once.

To process a previously saved JSON report instead:

```powershell
python src/run_append_to_database.py [report.json]
```

When no file is provided, `run_append_to_database.py` uses `REPORT_JSON_PATH` from `.env`.

Close both workbooks in Excel before running the client.

### Client modules

| File | Responsibility |
| --- | --- |
| `src/client/report_settings.py` | **Every rule management may change**: columns of each output, defects, VFI, brand codes, plants, archive name |
| `src/client/append_to_database.py` | Coordinates the flow: calculate, archive, append, save the last ID |
| `src/client/report_conversion.py` | Checks the response and the `summary_report` rows, finds each sample's model |
| `src/client/calculation.py` | The SKT DATABASE IPC calculation |
| `src/client/archive.py` | Creates the archive workbooks |
| `src/client/excel_database.py` | Appends rows through Microsoft Excel: extends the Excel Table, copies formulas and formatting, saves, and closes Excel |
| `src/client/brands.py`, `src/client/inspec.py` | Read `config/brand-config.json`: brands, models and in-spec requirements |

## Changing the rules (report_settings.py)

All the reporting rules are dictionaries in [`src/client/report_settings.py`](src/client/report_settings.py). When management changes a rule, edit only that file:

| Section | What it holds |
| --- | --- |
| `VIEW COLUMNS` | The `summary_report` column names, and `UNIT_SERVER_CONFIG_KEY` (the UNIT is the server's `LOKASI`) |
| `DEFECTS` | Each defect: its view column, severity and category (`H` or `L`) |
| `VFI` | `VFI_BAGIAN` (`Rolling & Cutting`), sample size (6), factor (5), category multipliers (`L` = 1/10), cap (30 for severity 1) |
| `CIGARETTE WEIGHT` | Avg CW divisor (3), weight range width (0.05), the in-spec divisor (6), the `SPEC ...` text format |
| `BRAND_CODES` | The `Brand Code` of each model |
| `PLANT_FACTORIES` | The `Factory` and `Product` of each plant |
| `ARCHIVE` | Archive subfolders, file name, worksheet, table name and style |
| `OUTPUT COLUMNS` | `ARCHIVE_COLUMNS`, `MONITORING_PLANT_COLUMNS`, `DATABASE_IPC_COLUMNS` and the two worksheet names |

Each output is a dictionary `{"Excel header": "field"}`, for example:

```python
MONITORING_PLANT_COLUMNS = {
    "NO": ROW_NUMBER_FIELD,
    "TANGGAL": "inspection_date",
    "IF": vfi("IF"),            # The VFI of Incompletely Field
    "SPEC_BOTTOM_CW": "lsl_cw",
    ...
}
```

- Headers are matched by name, ignoring case and repeated spaces, so the column order in the workbook doesn't matter.
- A workbook column that isn't in the dictionary is left empty, or gets its formula copied down if the rows above have one.
- If a header in the dictionary isn't in the workbook, nothing is written and the error names it.
- The available fields are listed in `FIELDS` in the same file: calculated values such as `avg_cw`, `in_spec_be` and `total_vfi_cig`, `nc("IF")` (a defect count) and `vfi("IF")` (its VFI), and any view column as `"view:<column>"`.

Run the tests after a change; they check that every dictionary uses existing fields and existing view columns.

Targets and tolerances stay in `config/brand-config.json` (`brand-setting.bat`), and which model each group makes in `GROUP_MODELS` (`client-setting.bat`).

## Calculation

`src/client/calculation.py` follows the formulas of `SKT_DATABASE_IPC_CALCULATION.xlsx` (worksheets `IPC SKT` and `Spec`). It was checked against the cached Excel results of 1,151 `Rolling & Cutting` rows of that workbook, with no differences.

| Value | Calculation |
| --- | --- |
| CW per cigarette | Cigarettes 1–3 weigh `Avg CW [1] / 3`, cigarettes 4–6 `Avg CW [2] / 3`. Rounded to 0.01 g, the weight falls in a 0.05 g range such as `2.00-2.04`; the cigarette's CW is the middle of the range, `2.02` |
| `Avg. CW`, `Avg. Dia. BE`, `Avg. Dia. ME` | Average of the 6 CWs, `UB [1-6]` and `UH [1-6]`; empty when their sum is 0 |
| `VFI NC ...` | `severity × multiplier × (count / 6 × 100) × 5`, at most 30 when the severity is 1. The multiplier is 1/10 for `L` defects (Loose / Void) |
| `Total VFI Cig.` | The sum of the 22 VFIs |
| `%In Spec ...` | The number of the 6 values within `target ± tolerance`, `/ 6 × 100` (a missing value counts as not in spec) |
| `% O ... Low`, `% O ... High` | The same, for the values below and above the limits |
| `Target ...`, `SPEC_BOTTOM_...`, `SPEC_UPPER_...` | From the brand's `INSPEC_REQUIREMENTS` |
| `Date`, `Year`, `Week`, `Month`, `Month Name` | From the view's `Start`; `Week` is the ISO week |
| `Brand Code`, `Factory`, `Product`, `Loc.-Brand` | `BRAND_CODES`, `PLANT_FACTORIES`, and `LOKASI-model` |

As in the workbook, the VFI, `Total VFI Cig.`, `%In Spec`, `% O` and targets are only calculated when the server's `BAGIAN` is `Rolling & Cutting`; otherwise they stay empty and the client warns.

The PRIMA device only measures cigarette defects, so the FW, BL, ST and FM VFI columns of SKT DATABASE IPC stay empty, as do `Halaman terakhir`, `Bahasa utama`, `Seed`, `Batch No` and the `MC - ...` columns.

## Brands, models and in-spec requirements

`config/brand-config.json` lists every brand. A brand has one or more models, and one in-spec
requirement shared by all its models:

```json
{
  "BRANDS": {
    "DSS": {
      "MODELS": ["DSS12", "DSS16"],
      "INSPEC_REQUIREMENTS": {
        "TARGET_CW": 2.02, "TOLERANCE_CW": 0.14,
        "TARGET_ME": 8.0, "TOLERANCE_ME": 0.2,
        "TARGET_BE": 10.0, "TOLERANCE_BE": 0.2
      }
    }
  }
}
```

For each sample:

1. Its group (`Nama Group / Cell`) gives its model through `GROUP_MODELS` in `client-config.json`.
2. The model is written to the `BRAND` / `Brand` columns.
3. The model's brand gives the targets and tolerances used by the calculation.

A model can only be in one brand. A measurement is in specification when:

```text
target - tolerance <= value <= target + tolerance
```

## Response IDs and archives

### Response IDs

Each row receives an `ID tanggapan` (written to SKT DATABASE IPC) before any workbook is opened. The format is:

```text
YYMMDD###
```

For example, `261124001` is the first response ID generated on 24 November 2026.

The counter continues from `cache/last-response.json` and resets to `001` on a new date:

```json
{
  "last_response_id": "261124003",
  "saved_at": "2026-11-24T15:16:12+07:00"
}
```

The file is created after the first successful run. If SKT DATABASE IPC already contains response IDs, create `cache/last-response.json` first and set `last_response_id` to the latest ID. A `last-response.json` left in the project folder by an older version is moved to `cache/` automatically.

### Archives

Each run creates one archive workbook for every `Set Sample` in the report, in `OUTPUT_FILES.ARCHIVE_FOLDER`:

```text
<ARCHIVE_FOLDER>/<PLANT>/<ISO year>/<ISO week>/SKT_PRIMA_<PLANT>_<UNIT>_YY_MM_DD_SS_NNNN.xlsx
```

Example:

```text
Archive/RK1/2026/48/SKT_PRIMA_RK1_GEDUNG-14_26_11_24_01_0001.xlsx
```

- `UNIT` is the server's `LOKASI`. Spaces in `PLANT` and `UNIT` become `-`.
- `YY_MM_DD` is the submission date, `SS` the `Set Sample` (2 digits).
- `NNNN` is the sequence: one more than the highest existing archive with the same name, starting at `0001`. A number is never reused, even if an archive is deleted.

The archive has the columns of the template `SKT_PRIMA_PLANT_UNIT_YY_MM_DD_SS_NNNN.xlsx` (`ARCHIVE_COLUMNS`), in the `PRIMA_IPC_SKT` worksheet and the `Table_PRIMA_IPC` table.

## Network configuration

Configure `.env` separately on each device. Use `.env.example` as the template.

| Setting | Device | Purpose | Behavior when empty |
| --- | --- | --- | --- |
| `SERVER_LISTEN_HOST` | Server | Local IP on which the server listens | Listens on all interfaces using `0.0.0.0` |
| `CLIENT_DEFAULT_SERVER_HOST` | Client | Deprecated fallback used only when `SERVER_IP_ADDRESSES` is empty | No fallback server |
| `CLIENT_BIND_IP` | Client | Client Ethernet IP used as the connection's source address | Windows chooses the interface |
| `REPORT_JSON_PATH` | Client | Default JSON report used by `run_append_to_database.py` | A file must be supplied on the command line |

A system environment variable overrides a value with the same name in `.env`.

> [!WARNING]
> Do not copy the server's `.env` file to the client because the server file contains database credentials.

## Direct Ethernet setup on Windows

Use this setup when two Windows devices are connected directly by Ethernet.

Windows may route `169.254.x.x` traffic through Wi-Fi or a VPN instead of the cable. Setting `CLIENT_BIND_IP` forces the client to use its Ethernet address.

### 1. Find each Ethernet IP

Run on both devices:

```powershell
ipconfig
```

Find the cable connection, usually under `Ethernet adapter Ethernet`, and note its `IPv4 Address`. Do not use an address from a Wi-Fi or VPN adapter.

### 2. Configure `.env`

The following example uses:

- Server: `169.254.50.1`
- Client: `169.254.183.0`

Use the actual addresses assigned to your devices.

Server `.env`:

```ini
SERVER_LISTEN_HOST=169.254.50.1
```

The server's `.env` also contains the `DB_` settings. Leaving `SERVER_LISTEN_HOST` empty listens on every interface. Setting it to a specific address limits access to that interface, but the server will not start if the address changes.

Client `.env`:

```ini
CLIENT_BIND_IP=169.254.183.0
```

Client `config/client-config.json`:

```json
{
  "SERVER_IP_ADDRESSES": [
    {
      "MACHINE_NAME": "DESKTOP-1",
      "MACHINE_SERIAL_CODE": "DESKTOP-1",
      "IP_ADDRESS": "169.254.50.1"
    }
  ]
}
```

### 3. Copy the TLS certificate

1. Start the server once so it creates `certs/server.crt`.
2. Copy only `certs/server.crt` to the client's `certs/` folder.
3. Never copy `certs/server.key` to the client.

The client verifies the certificate against the fixed name `quality-report-server`, not an IP address, so the certificate remains valid when a device IP changes.

### 4. Test the connection

From the client, test the cable using the example addresses:

```powershell
ping -S 169.254.183.0 -n 20 169.254.50.1
```

Then start the server and run:

```powershell
python src/run_client.py
```

A successful connection prints messages similar to:

```text
Client: Connected securely to 169.254.50.1:5000 from 169.254.183.0
Server: Client connected from 169.254.183.0
```

### Keep the addresses stable

Automatic `169.254.x.x` link-local addresses can change. For a permanent link, assign static addresses on a private network that does not overlap with Wi-Fi or VPN routes, for example:

- Server: `192.168.50.1`
- Client: `192.168.50.2`
- Subnet mask: `255.255.255.0`

Confirm with your network administrator that the subnet is available. Configure it under **Settings > Network & internet > Ethernet > IP assignment**, then update `.env` and `SERVER_IP_ADDRESSES`.

## Testing

Run all unit tests from the project folder:

```powershell
python -m unittest discover -s tests -v
```

The end-to-end tests start Microsoft Excel, so they take about half a minute; they're skipped on a
computer without Excel or `pywin32`.

## Troubleshooting

| Message or symptom | What to check |
| --- | --- |
| `CLIENT_BIND_IP is ..., but that IP can't be used on this device` | The client's Ethernet IP changed or the cable is disconnected. Run `ipconfig` and update `.env`. |
| `Could not listen on ...` | The server Ethernet IP changed, the cable is disconnected, or the port is already in use. Run `ipconfig` and update `SERVER_LISTEN_HOST`. |
| `attempted to an unreachable network` | `CLIENT_BIND_IP` and the server IP are not on the same network. Confirm that `CLIENT_BIND_IP` is the Ethernet address, not Wi-Fi or VPN. |
| `timed out` | Verify `CLIENT_BIND_IP`, repeat the source-bound `ping` test, and allow inbound TCP port `5000` through Windows Firewall on the server. |
| `certificate verify failed` | Replace the client's `certs/server.crt` with the current certificate from the server. |
| Workbook cannot be saved / `is open in Excel` | Close both workbooks in Excel and confirm that the client has write permission to their folders. |
| `Microsoft Excel couldn't be started` / `pywin32 isn't installed` | Install Excel on the client device, and run `python -m pip install -r requirements.txt`. Run the client as a logged-in user, not as a service. |
| `couldn't be opened. If it's damaged...` | Open the workbook in Excel; if Excel offers to repair it, let it, save, and run again. |
| `has no column '...'` | A header of the column dictionary isn't in row 1 of the worksheet. Add the column, or change the dictionary in `src/client/report_settings.py`. |
| `has no worksheet '...'` | Rename the worksheet, or change `MONITORING_PLANT_SHEET` / `DATABASE_IPC_SHEET` in `report_settings.py`. |
| `Brand Code` / `Factory` empty, with a warning | Add the model to `BRAND_CODES` or the plant to `PLANT_FACTORIES` in `report_settings.py`. |
| VFI and %In Spec empty | The server's `BAGIAN` isn't `Rolling & Cutting` (`VFI_BAGIAN`). |
| `These groups aren't in GROUP_MODELS` | Add each listed group with its model in `client-setting.bat`. |
| `... isn't a model in config/brand-config.json` | Add the model to its brand in `brand-setting.bat`, or pick another model for the group. |
| Empty `Set Sample` error | Correct the source data because reports without `Set Sample` are rejected. |

## Security notes

- TLS protects report data while it is transferred between devices.
- Copy `server.crt` to clients, but keep `server.key` only on the server.
- Do not commit `.env`, database credentials, generated private keys, production configuration, report JSON files, or the Excel workbooks and their templates. `.gitignore` already excludes `config/*.json` (only the `.example` templates are committed), `cache/` and `template/`.
- Restrict Windows Firewall inbound TCP port `5000` to the required network profile or client addresses where possible.
