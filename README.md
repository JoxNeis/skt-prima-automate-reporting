# SKT PRIMA Automated Reporting

Automated IPC quality-report transfer from production server devices to a centralized Excel master database.

A client device requests new quality-report samples from one or more server devices over TLS. Each server reads unsent samples from MySQL, returns them as JSON, and the client converts, validates, archives, and appends the results to the Excel master data.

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
  - [Excel master-data append](#excel-master-data-append)
    - [Client modules](#client-modules)
  - [Settings pages](#settings-pages)
  - [Data mapping](#data-mapping)
  - [Brands, models and in-spec requirements](#brands-models-and-in-spec-requirements)
  - [Excel columns and formulas](#excel-columns-and-formulas)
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
Client validates and converts the report
        |
        +--> Appends rows to the Excel master data
        |
        +--> Creates an archive workbook
```

The client processes the devices listed in `SERVER_IP_ADDRESSES` one at a time. If one server fails, the remaining servers are still processed. At the end of the run, the client reports which servers failed.

## Requirements

- Windows server and client devices
- Python available on `PATH`, or a project-level `.venv`
- MySQL access from the server device
- An existing Excel master-data workbook on the client device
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
python -m pip install python-dotenv==1.2.4 openpyxl==3.1.5 tzdata==2026.3
```

`openpyxl` and `tzdata` are used to append reports to the Excel database.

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
| `run-client.bat` | Client | Gets each server's report and appends it to the master data |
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
| `MASTER_DATA.EXCEL_PATH` | Path to the existing master-data workbook |
| `MASTER_DATA.SHEET_NAME` | Master-data worksheet, normally `IPC SKT`; may be empty when only one worksheet contains an `ID tanggapan` header in row 1 |
| `GROUP_MODELS` | Each group (the report's `Nama Group / Cell`) and the model it makes, such as `"G14 - CELL 7": "DSS12"`. The model must be in `brand-config.json` |
| `SERVER_IP_ADDRESSES` | Server devices to request: machine name, serial code, and IP address |

```json
{
  "MASTER_DATA": { "EXCEL_PATH": "C:\\Path\\To\\Master Data.xlsx", "SHEET_NAME": "IPC SKT" },
  "GROUP_MODELS": { "G14 - CELL 7": "DSS12", "G14 - CELL 8": "DSS16" },
  "SERVER_IP_ADDRESSES": [
    { "MACHINE_NAME": "DEVICE-01", "MACHINE_SERIAL_CODE": "000-0000-001", "IP_ADDRESS": "192.168.50.1" }
  ]
}
```

Group names match ignoring case and repeated spaces. If a report has a group that isn't in
`GROUP_MODELS`, nothing is appended and the error lists every missing group.

### Brand configuration

See [Brands, models and in-spec requirements](#brands-models-and-in-spec-requirements).

### Server configuration

| Setting | Purpose |
| --- | --- |
| `PLANT`, `LOKASI`, `BAGIAN` | Server location metadata written to every report row |
| `MACHINE_NAME` | Device name sent with each report and stored in the archive |
| `MACHINE_SERIAL_CODE` | Device identifier checked against the client's configured server entry |

Each server's `MACHINE_NAME` and `MACHINE_SERIAL_CODE` should match its entry in the client's
`SERVER_IP_ADDRESSES` list. The server's IP address is only needed on the client.

Close the master-data workbook in Excel before running the client.

## Excel master-data append

`src/run_client.py` appends each server response to the Excel master data immediately after it is received.

To append a previously saved JSON report instead:

```powershell
python src/run_append_to_database.py [report.json]
```

When no file is provided, `run_append_to_database.py` uses `REPORT_JSON_PATH` from `.env`.

### Client modules

| File | Responsibility |
| --- | --- |
| `src/client/append_to_database.py` | Coordinates the append workflow |
| `src/client/report_conversion.py` | Converts rows from the `summary_report` view into master-data records |
| `src/client/brands.py` | Reads `config/brand-config.json`: brands, their models and in-spec requirements |
| `src/client/inspec.py` | Calculates whether measurements are within brand targets and tolerances |
| `src/client/master_data_mapping.py` | Maps report and calculated values to master-data columns |
| `src/client/excel_database.py` | Appends records, copies formulas and formatting, extends the filter, and saves safely |
| `src/client/archive.py` | Creates the archive workbook |

## Settings pages

Each settings `.bat` opens a page in the browser, served from the `settings/` folder by
`src/run_settings_editor.py`:

| Page | Port | Sections |
| --- | --- | --- |
| `server-setting.bat` | [8765](http://127.0.0.1:8765/) | Plant, Lokasi, Bagian, machine name and serial code |
| `client-setting.bat` | [8766](http://127.0.0.1:8766/) | Master-data workbook (with **Browse...**), groups and their models, server devices |
| `brand-setting.bat` | [8767](http://127.0.0.1:8767/) | Brands, their models, and each brand's in-spec requirement |

Each section has its own **Save** button and only changes its own part of the file. A save is
refused with a message when a value is invalid, using the same checks as the programs. The
model list of the client page comes from the brand settings, so set up the brands first.

Keep the terminal open while editing. Press <kbd>Ctrl</kbd>+<kbd>C</kbd> to close it. The pages
accept connections only from the local computer, and don't work when opened directly from the
folder, because a browser page can't save files.

## Data mapping

| Master-data column | Source |
| --- | --- |
| `Plant/Reg`, `Lokasi`, `Bagian` | Server's `config/server-config.json` |
| `Group/Cell` | Report view's `ID Group / Cell` |
| `Brand` | The model of the sample's group in `GROUP_MODELS`, such as `DSS12`; the `Spec` worksheet looks it up |
| `Tanggal Pemeriksaan` | Report view's `Start`, stored as text such as `2026-11-06 07:41:59` so the existing `Year` formula can use `=LEFT(F2,4)` |
| `Cig. Weight - Reg. [1]` to `[6]` | Cigarette weight ranges, such as `2.00-2.04`, looked up by the `CW` formula in `Spec!U:V`; cigarettes 1–3 use `Avg CW [1] / 3`, while 4–6 use `Avg CW [2] / 3` |
| `NC ...` | Defect counts from the report view |
| `Dia. BE - Reg. [1]` to `[6]` | Report view's `UB [1-6]` |
| `Dia. ME - Reg. [1]` to `[6]` | Report view's `UH [1-6]` |
| `Set Sample` | Report view's `Set Sample`; reports with an empty value are rejected |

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
        "TARGET_ME": 8.0, "TOLERANCE_ME": 0.25,
        "TARGET_BE": 10.0, "TOLERANCE_BE": 0.25
      }
    }
  }
}
```

For each sample:

1. Its group (`Nama Group / Cell`) gives its model through `GROUP_MODELS` in `client-config.json`.
2. The model is written to the master data's `Brand` column.
3. The model's brand gives the in-spec requirement, used for the archive's `In Spec` values.

A model can only be in one brand. A measurement is in specification when:

```text
target - tolerance <= value <= target + tolerance
```

## Excel columns and formulas

The master data uses the `IPC SKT` worksheet. It is a standard worksheet, not an Excel Table.

- Row 1 contains the headers.
- Columns `A:EQ` contain raw data.
- Columns `ER:JA` contain formulas for `CW`, `VFI`, totals, averages, `%In Spec`, date components, targets, and related calculations.
- Formula columns use the raw-data columns and the `Spec` worksheet.

`src/client/master_data_mapping.py` defines every column written by the application:

- `REPORT_TO_MASTER_COLUMNS` maps report-view columns directly, such as `Loose / Void` to `NC LV` and `UB [1]` to `Dia. BE - Reg. [1]`.
- `CALCULATED_TO_MASTER_COLUMNS` maps calculated and metadata values, such as weight ranges.

New records are added below the last populated row. For every new row, the application:

1. Copies formatting from the preceding row.
2. Copies formulas as Excel would when filling down.
3. Adjusts relative references while preserving `$` absolute references.
4. Extends the worksheet filter.
5. Saves the workbook safely.

For example:

```excel
=IF(N2122="","",VLOOKUP(N2122,Spec!$U$3:$V$250,2,FALSE))
```

becomes:

```excel
=IF(N2123="","",VLOOKUP(N2123,Spec!$U$3:$V$250,2,FALSE))
```

Excel calculates the formulas when the workbook is opened.

All current rows are treated as regular cigarettes and written to the `Reg.` columns. To use another type, change `CIGARETTE_TYPE` in `master_data_mapping.py` to `Slim` or `Cyl`.

If a model or weight range is missing from the `Spec` worksheet, the append continues but warns that the formulas may display `#N/A`. Add the missing entry to `Spec`, or correct the model names in `brand-config.json`.

Unused master-data columns remain empty. The archive retains every report-view column, averages, in-spec fractions, `Total VFI Cig`, and server machine metadata.

## Response IDs and archives

### Response IDs

Each row receives an `ID tanggapan` before the master-data workbook is opened. The format is:

```text
YYMMDD###
```

For example, `261106001` is the first response ID generated on 6 November 2026.

The counter continues from `cache/last-response.json` and resets to `001` on a new date:

```json
{
  "last_response_id": "261106003",
  "saved_at": "2026-11-06T15:16:12+07:00"
}
```

The file is created after the first successful append. If the existing master data already contains response IDs, create `cache/last-response.json` first and set `last_response_id` to the latest ID. A `last-response.json` left in the project folder by an older version is moved to `cache/` automatically.

If a generated ID already exists in the workbook, nothing is appended and the application asks you to update `cache/last-response.json`.

### Archives

Each run creates one archive workbook for every `Set Sample` in the report:

```text
archived-<PLANT>/<ISO year>/<ISO week>/<yy_mm_dd_set-sample_counter>.xlsx
```

Example:

```text
archived-RK1/2026/45/26_11_06_2_001.xlsx
```

The archive date is the submission date. The counter starts at `001` for each date and `Set Sample`, then increases for each archive.

The application does not compare incoming samples with existing master-data rows because the workbook contains multiple sources and has no reliable unique sample key. Each server tracks sent samples through `cache/last_report_sent.json` (moved there automatically from the project folder of an older version). Do not append the same saved report JSON more than once.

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

## Troubleshooting

| Message or symptom | What to check |
| --- | --- |
| `CLIENT_BIND_IP is ..., but that IP can't be used on this device` | The client's Ethernet IP changed or the cable is disconnected. Run `ipconfig` and update `.env`. |
| `Could not listen on ...` | The server Ethernet IP changed, the cable is disconnected, or the port is already in use. Run `ipconfig` and update `SERVER_LISTEN_HOST`. |
| `attempted to an unreachable network` | `CLIENT_BIND_IP` and the server IP are not on the same network. Confirm that `CLIENT_BIND_IP` is the Ethernet address, not Wi-Fi or VPN. |
| `timed out` | Verify `CLIENT_BIND_IP`, repeat the source-bound `ping` test, and allow inbound TCP port `5000` through Windows Firewall on the server. |
| `certificate verify failed` | Replace the client's `certs/server.crt` with the current certificate from the server. |
| Workbook cannot be saved | Close the workbook in Excel and confirm that the client has write permission to the folder. |
| Formulas display `#N/A` | Add the missing model or weight range to the `Spec` worksheet, or correct the models in `brand-config.json`. |
| `These groups aren't in GROUP_MODELS` | Add each listed group with its model in `client-setting.bat`. |
| `... isn't a model in config/brand-config.json` | Add the model to its brand in `brand-setting.bat`, or pick another model for the group. |
| Empty `Set Sample` error | Correct the source data because reports without `Set Sample` are rejected. |

## Security notes

- TLS protects report data while it is transferred between devices.
- Copy `server.crt` to clients, but keep `server.key` only on the server.
- Do not commit `.env`, database credentials, generated private keys, production configuration, report JSON files, or Excel master-data files. `.gitignore` already excludes `config/*.json` (only the `.example` templates are committed) and `cache/`.
- Restrict Windows Firewall inbound TCP port `5000` to the required network profile or client addresses where possible.
