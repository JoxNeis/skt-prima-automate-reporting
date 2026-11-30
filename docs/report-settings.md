# Changing the rules: `src/client/report_settings.py`

When management changes how the report is calculated or what goes in a file, edit only
`src/client/report_settings.py`. Then run the tests to check the change:

```powershell
python -m unittest discover -s tests
```

## The sections of the file

| Section | Change it when | Example |
| --- | --- | --- |
| `1. VIEW COLUMNS` | A column of the server's `summary_report` view is renamed | `VIEW_START = "Start"` |
| `2. DEFECTS` | A defect's severity or category changes, or a defect is added | `"IF": Defect("Incompletely Field", severity=5, category="H")` |
| `3. VFI` | The VFI formula changes | `VFI_FACTOR = 5`, `VFI_CAP = 30` |
| `4. CIGARETTE WEIGHT` | The weight ranges or in-spec counting change | `CW_RANGE_STEP_HUNDREDTHS = 5` |
| `5. BRAND CODES` | A new model gets a Brand Code | `"DSS12": 1` |
| `6. PLANT FACTORIES` | A plant gets a Factory and Product | `"RK1": ("PH", "SKT")` |
| `7. ARCHIVE` | The archive's folder or file name changes | `ARCHIVE_FILE_NAME = "SKT_PRIMA_{plant}_{unit}_..."` |
| `8. OUTPUT COLUMNS` | A column is added to, renamed in or removed from a workbook | `"TANGGAL": "inspection_date"` |

Targets and tolerances (`TARGET_CW`, `TOLERANCE_CW`, ...) aren't here: they're per brand in
`config/brand-config.json`, edited with `setting-brand.bat`.

## Output columns

Each output file has a dictionary of `"Excel header": "field"`:

| Dictionary | File |
| --- | --- |
| `ARCHIVE_COLUMNS` | The archive. Its columns are exactly these, in this order |
| `MONITORING_PLANT_COLUMNS` | SKT PRIMA MONITORING PLANT, worksheet `MONITORING_PLANT_SHEET` |
| `DATABASE_IPC_COLUMNS` | SKT DATABASE IPC, worksheet `DATABASE_IPC_SHEET` |

For the two workbooks:

- The header must be in row 1 of the worksheet. Case and repeated spaces don't matter, and neither does the column order.
- A worksheet column that isn't in the dictionary is left empty, or gets its formula filled down if it has one.
- If a header in the dictionary isn't in the worksheet, nothing is written and the error names it.

### Examples

Add a column to SKT DATABASE IPC: first add the header in Excel, then add a line to `DATABASE_IPC_COLUMNS`:

```python
"Nama Pekerja": "worker_name",
```

Write a raw count instead of the VFI in the Monitoring Plant's `IF` column:

```python
"IF": nc("IF"),      # was vfi("IF")
```

Stop writing a column: remove its line. The column stays in the workbook, empty.

## Fields

A field is one calculated value of a sample. The full list, with a description of each, is
`FIELDS` in the file. The most used ones:

| Field | Value |
| --- | --- |
| `response_id`, `submitted_at` | `ID tanggapan`, and when the server sent the report |
| `inspected_at`, `inspection_date`, `inspected_at_text` | The view's `Start`: date and time, date only, and as text |
| `year`, `week`, `month`, `month_name` | From `Start`; `week` is the ISO week |
| `plant`, `lokasi`, `unit`, `bagian` | From the server's `server-config.json`; `unit` is `LOKASI` |
| `group_id`, `group_name`, `worker_id`, `worker_name` | From the view |
| `model`, `brand`, `brand_code` | The group's model, its brand, and `BRAND_CODES` |
| `ub_1` … `ub_6`, `uh_1` … `uh_6` | The BE and ME diameters |
| `avg_cw_1`, `avg_cw_2` | `Avg CW [1] / 3` and `Avg CW [2] / 3`: the weight of one cigarette |
| `cw_range_1` … `cw_range_6`, `cw_1` … `cw_6` | Each cigarette's weight range (`2.00-2.04`) and CW (`2.02`) |
| `avg_cw`, `avg_be`, `avg_me` | The averages |
| `in_spec_cw`, `in_spec_be`, `in_spec_me` | % within target ± tolerance (0–100) |
| `out_low_cw`, `out_high_cw`, … | % below and above the limits |
| `lsl_cw`, `usl_cw`, `target_cw`, `spec_cw`, … | The spec limits, target, and spec as text |
| `nc("IF")`, `vfi("IF")` | A defect's count and its VFI (any code of `DEFECTS`) |
| `total_vfi_cig` | The sum of all the VFIs |
| `"view:Trial 1"` | Any view column, as the server sent it |
| `ROW_NUMBER_FIELD` | `NO`: one more than the highest number already in the column |

## The calculation, in short

| Value | How |
| --- | --- |
| CW of a cigarette | `Avg CW / 3`, rounded to 0.01, put in its 0.05 range; the CW is the middle of the range |
| VFI | `severity × multiplier × (count / 6 × 100) × 5`, at most 30 when the severity is 1. The multiplier is 1/10 for category `L` |
| %In Spec | How many of the 6 values are within target ± tolerance, / 6 × 100 |
| Only for Rolling & Cutting | VFI, Total VFI, %In Spec, % O and targets are empty for any other `BAGIAN` (`VFI_BAGIAN`) |

The code is in `src/client/calculation.py`.
