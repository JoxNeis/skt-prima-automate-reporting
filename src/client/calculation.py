"""The SKT DATABASE IPC calculation, done in Python for each sample of the report."""

import logging
from datetime import datetime, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Iterable

from client.brands import Brand
from client.errors import InvalidInputError
from client.inspec import SpecLimit
from client.report_settings import (
    BRAND_CODES,
    CIGARETTES_PER_SAMPLE,
    CW_DIVISOR,
    CW_RANGE_STEP_HUNDREDTHS,
    DEFECTS,
    IN_SPEC_DIVISOR,
    MONTH_NAMES,
    PLANT_FACTORIES,
    ROW_NUMBER_FIELD,
    SPEC_TEXT_FORMAT,
    VFI_BAGIAN,
    VFI_CAP,
    VFI_CAP_SEVERITY,
    VFI_CATEGORY_MULTIPLIERS,
    VFI_FACTOR,
    VFI_SAMPLE_SIZE,
    VIEW_FIELD_PREFIX,
    VIEW_CW,
    VIEW_END,
    VIEW_GROUP_ID,
    VIEW_GROUP_NAME,
    VIEW_SET_SAMPLE,
    VIEW_START,
    VIEW_UB,
    VIEW_UH,
    VIEW_WORKER_ID,
    VIEW_WORKER_NAME,
    Defect,
    nc,
    vfi,
)
from client.values import (
    is_missing,
    normalize_identifier,
    normalize_source_key,
    safe_divide,
    to_nullable_float,
    to_number_or_text,
)

LOGGER = logging.getLogger(__name__)

RESPONSE_ID_FIELD = "response_id"
# Values are compared after rounding to this many decimals, so 2.01 - 0.14 (1.8699999...)
# still counts 1.87 as in spec, as Excel does.
COMPARISON_DECIMALS = 9


def calculate_cw_range(weight: float | None) -> str | None:
    """Returns the 0.05 g range of one cigarette's weight, as the Spec worksheet writes it:
    2.02 gives "2.00-2.04", and 2.07 gives "2.05-2.09". The weight is rounded to 0.01 first.
    """
    if weight is None:
        return None
    hundredths = int((Decimal(repr(weight)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    low = hundredths - hundredths % CW_RANGE_STEP_HUNDREDTHS
    high = low + CW_RANGE_STEP_HUNDREDTHS - 1
    return f"{low // 100}.{low % 100:02d}-{high // 100}.{high % 100:02d}"


def calculate_cw_range_value(cw_range: str | None) -> float | None:
    """Returns the CW of a range: its middle, so "2.00-2.04" gives 2.02 (Spec!V)."""
    if cw_range is None:
        return None
    low, high = (float(part) for part in cw_range.split("-"))
    return round((low + high) / 2, 2)


def calculate_vfi(count: float | None, defect: Defect) -> float | int:
    """Returns the VFI of one defect count. A missing count counts as 0, as an empty cell does in Excel."""
    count = count or 0
    multiplier = VFI_CATEGORY_MULTIPLIERS[defect.category]
    value = defect.severity * multiplier * (count / VFI_SAMPLE_SIZE * 100) * VFI_FACTOR
    if defect.severity == VFI_CAP_SEVERITY and value > VFI_CAP:
        value = VFI_CAP
    return _tidy(value)


def calculate_average(values: Iterable[float | None]) -> float | None:
    """AVERAGE of the values that aren't missing; None when there are none or their sum is 0."""
    numbers = [value for value in values if value is not None]
    if not numbers or sum(numbers) == 0:
        return None
    return _tidy(sum(numbers) / len(numbers))


def calculate_percentages(values: Iterable[float | None], limit: SpecLimit) -> tuple[float, float, float]:
    """Returns (% in spec, % below, % above) of the values, each counted / IN_SPEC_DIVISOR x 100."""
    low, high = round(limit.low, COMPARISON_DECIMALS), round(limit.high, COMPARISON_DECIMALS)
    numbers = [round(value, COMPARISON_DECIMALS) for value in values if value is not None]
    below = sum(number < low for number in numbers)
    above = sum(number > high for number in numbers)
    inside = len(numbers) - below - above
    return tuple(_tidy(count / IN_SPEC_DIVISOR * 100) for count in (inside, below, above))


def calculate_total(values: Iterable[float | None]) -> float | int:
    """SUM of the values that aren't missing (0 when all are)."""
    return _tidy(sum(value for value in values if value is not None))


def find_brand_code(model: str) -> int | str | None:
    for known, code in BRAND_CODES.items():
        if known.casefold() == model.casefold():
            return code
    return None


def find_plant_factory(plant: str) -> tuple[str, str] | tuple[None, None]:
    for known, factory_and_product in PLANT_FACTORIES.items():
        if known.casefold() == plant.strip().casefold():
            return factory_and_product
    return None, None


def is_vfi_bagian(bagian: str) -> bool:
    return " ".join(bagian.split()).casefold() == " ".join(VFI_BAGIAN.split()).casefold()


def _tidy(value: float) -> float | int:
    """Rounds away float noise (0.30000000000000004 becomes 0.3); whole numbers become int."""
    value = round(value, 10)
    return int(value) if float(value).is_integer() else value


def parse_view_datetime(value: Any, local_timezone: tzinfo, context: str, *, required: bool = True) -> datetime | None:
    """Parses a view time such as Start into a local datetime without a time zone, for Excel."""
    if is_missing(value) and not required:
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and not is_missing(value):
        try:
            parsed = datetime.fromisoformat(value.strip())
        except ValueError as error:
            raise InvalidInputError(f"{context} isn't a valid ISO 8601 time: {value!r}") from error
    else:
        raise InvalidInputError(f"{context} must be an ISO 8601 time, not {value!r}.")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(local_timezone).replace(tzinfo=None)
    return parsed


def parse_set_sample(value: Any, context: str) -> int:
    """Returns the view's Set Sample as a whole number. Raises InvalidInputError if it's
    empty or isn't a whole number from 1 up."""
    if is_missing(value):
        raise InvalidInputError(
            f"{context} has no Set Sample. Check ProcessH_Set of this sample in the database."
        )
    number = to_nullable_float(value)
    if number is None or not number.is_integer() or number < 1:
        raise InvalidInputError(f"{context}: Set Sample must be a whole number such as 1 or 2, not {value!r}.")
    return int(number)


def calculate_record(
    sample: dict[str, Any],
    brand: Brand,
    model: str,
    metadata: dict[str, Any],
    local_timezone: tzinfo,
) -> dict[str, Any]:
    """Returns every field of one sample (see FIELDS in client/report_settings.py)."""
    worker_id = sample.get(normalize_source_key(VIEW_WORKER_ID))
    name = f"Sample of worker {worker_id!r}"

    def get(column: str) -> Any:
        return sample.get(normalize_source_key(column))

    def numeric(column: str) -> float | None:
        value = get(column)
        number = to_nullable_float(value)
        if number is None and not is_missing(value):
            LOGGER.warning("%s: %s is %r, which isn't a number. It's left out.", name, column, value)
        return number

    inspected_at = parse_view_datetime(get(VIEW_START), local_timezone, f"{name}: {VIEW_START}")
    ended_at = parse_view_datetime(get(VIEW_END), local_timezone, f"{name}: {VIEW_END}", required=False)

    cw_undivided = [numeric(column) for column in VIEW_CW]
    cw_per_weighing = [safe_divide(value, CW_DIVISOR) for value in cw_undivided]
    cigarettes_per_weighing = CIGARETTES_PER_SAMPLE // len(VIEW_CW)
    weights = [weight for weight in cw_per_weighing for _ in range(cigarettes_per_weighing)]
    cw_ranges = [calculate_cw_range(weight) for weight in weights]
    cw_values = [calculate_cw_range_value(cw_range) for cw_range in cw_ranges]

    be_values = [numeric(column) for column in VIEW_UB]
    me_values = [numeric(column) for column in VIEW_UH]

    counts = {code: numeric(defect.view_column) for code, defect in DEFECTS.items()}
    calculated_bagian = is_vfi_bagian(metadata["bagian"])
    vfi_values = {
        code: calculate_vfi(counts[code], defect) if calculated_bagian else None
        for code, defect in DEFECTS.items()
    }

    spec = {"cw": brand.inspec.cw, "be": brand.inspec.be, "me": brand.inspec.me}
    measured = {"cw": cw_values, "be": be_values, "me": me_values}
    spec_fields: dict[str, Any] = {}
    for key, limit in spec.items():
        in_spec, below, above = calculate_percentages(measured[key], limit)
        spec_fields.update({
            f"lsl_{key}": _tidy(limit.low),
            f"usl_{key}": _tidy(limit.high),
            f"spec_{key}": SPEC_TEXT_FORMAT.format(low=limit.low, high=limit.high),
            f"target_{key}": limit.target if calculated_bagian else None,
            f"in_spec_{key}": in_spec if calculated_bagian else None,
            f"out_low_{key}": below if calculated_bagian else None,
            f"out_high_{key}": above if calculated_bagian else None,
        })

    factory, product = find_plant_factory(metadata["plant"])
    brand_code = find_brand_code(model)
    iso_year, iso_week, _ = inspected_at.isocalendar()

    record: dict[str, Any] = {
        **metadata,
        "inspected_at": inspected_at,
        "inspected_at_text": inspected_at.strftime("%Y-%m-%d %H:%M:%S"),
        "ended_at": ended_at,
        "inspection_date": inspected_at.date(),
        "year": inspected_at.year,
        "week": iso_week,
        "month": inspected_at.month,
        "month_name": MONTH_NAMES[inspected_at.month - 1],
        "factory": factory,
        "product": product,
        "group_id": normalize_identifier(get(VIEW_GROUP_ID), f"{name}, {VIEW_GROUP_ID}"),
        "group_name": " ".join(str(get(VIEW_GROUP_NAME)).split()),
        "worker_id": normalize_identifier(worker_id, name),
        "worker_name": None if is_missing(get(VIEW_WORKER_NAME)) else str(get(VIEW_WORKER_NAME)).strip(),
        "model": model,
        "brand": brand.name,
        "brand_code": brand_code,
        "loc_brand": f"{metadata['lokasi']}-{model}",
        "set_sample": parse_set_sample(get(VIEW_SET_SAMPLE), name),
        "avg_cw_1": _maybe_tidy(cw_per_weighing[0]),
        "avg_cw_2": _maybe_tidy(cw_per_weighing[1]),
        "avg_cw_1_undivided": cw_undivided[0],
        "avg_cw_2_undivided": cw_undivided[1],
        "avg_cw": calculate_average(cw_values),
        "avg_be": calculate_average(be_values),
        "avg_me": calculate_average(me_values),
        **spec_fields,
        **{nc(code): to_number_or_text(get(defect.view_column)) for code, defect in DEFECTS.items()},
        **{vfi(code): value for code, value in vfi_values.items()},
        "total_vfi_cig": calculate_total(vfi_values.values()) if calculated_bagian else None,
        **{f"ub_{number}": to_number_or_text(get(column)) for number, column in enumerate(VIEW_UB, start=1)},
        **{f"uh_{number}": to_number_or_text(get(column)) for number, column in enumerate(VIEW_UH, start=1)},
        **{f"cw_range_{number}": value for number, value in enumerate(cw_ranges, start=1)},
        **{f"cw_{number}": value for number, value in enumerate(cw_values, start=1)},
        **{f"{VIEW_FIELD_PREFIX}{key}": value for key, value in sample.items()},
    }
    return record


def _maybe_tidy(value: float | None) -> float | int | None:
    return None if value is None else _tidy(value)


def get_field_value(record: dict[str, Any], field: str) -> Any:
    """Returns the record's value of a field of report_settings, such as "avg_cw" or "view:Trial 1"."""
    if field.startswith(VIEW_FIELD_PREFIX):
        return record.get(f"{VIEW_FIELD_PREFIX}{normalize_source_key(field[len(VIEW_FIELD_PREFIX):])}")
    if field == ROW_NUMBER_FIELD:
        raise ValueError(f"{ROW_NUMBER_FIELD} is numbered by the workbook it's written to.")
    value = record.get(field)
    if field == RESPONSE_ID_FIELD and isinstance(value, str) and value.isdigit() and not value.startswith("0"):
        return int(value)
    return value


def warn_about_unknown_lookups(records: list[dict[str, Any]]) -> None:
    """Warns once about each model without a Brand Code and each plant without a Factory."""
    models = sorted({record["model"] for record in records if record.get("brand_code") is None})
    if models:
        LOGGER.warning(
            "These models aren't in BRAND_CODES of client/report_settings.py, so their Brand Code is empty: %s",
            ", ".join(models),
        )
    plants = sorted({record["plant"] for record in records if record.get("factory") is None})
    if plants:
        LOGGER.warning(
            "These plants aren't in PLANT_FACTORIES of client/report_settings.py, so their Factory "
            "and Product are empty: %s", ", ".join(plants),
        )
    bagians = sorted({record["bagian"] for record in records if not is_vfi_bagian(record["bagian"])})
    if bagians:
        LOGGER.warning(
            "BAGIAN %s isn't %r (VFI_BAGIAN in client/report_settings.py), so the VFI, %%In Spec, "
            "%% O and targets are empty, as in the calculation workbook.",
            ", ".join(map(repr, bagians)), VFI_BAGIAN,
        )
