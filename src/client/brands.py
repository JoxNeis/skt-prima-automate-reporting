"""Reads config/brand-config.json: the brands, their models, and each brand's inspec requirement.

    {
        "BRANDS": {
            "DSS": {
                "MODELS": ["DSS12", "DSS16"],
                "INSPEC_REQUIREMENTS": {
                    "TARGET_CW": 2.02, "TOLERANCE_CW": 0.14,
                    "TARGET_ME": 8.0,  "TOLERANCE_ME": 0.25,
                    "TARGET_BE": 10.0, "TOLERANCE_BE": 0.25
                }
            }
        }
    }

A brand has one or more models. The model is what the master data's Brand column holds and
what its Spec worksheet looks up, such as "DSS12". The inspec requirement belongs to the
brand, so DSS12 and DSS16 share it. Each model belongs to exactly one brand.

Which model a sample is comes from GROUP_MODELS in client-config.json (see configuration.py).
Edit this file with brand-setting.bat, or by hand.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from client.errors import ConfigurationError
from client.inspec import InspecRequirement, InspecRequirementError, parse_requirement

BRAND_CONFIG_LABEL = "config/brand-config.json"
CONFIG_BRANDS = "BRANDS"
BRAND_MODELS = "MODELS"
BRAND_INSPEC_REQUIREMENTS = "INSPEC_REQUIREMENTS"
BRAND_KEYS = (BRAND_MODELS, BRAND_INSPEC_REQUIREMENTS)


@dataclass(frozen=True)
class Brand:
    """One brand of brand-config.json."""

    name: str
    models: tuple[str, ...]
    inspec: InspecRequirement


def parse_brands(values: Any) -> dict[str, Brand]:
    """Returns {brand: Brand} from the file's JSON object. Raises ValueError if it's invalid."""
    if not isinstance(values, dict) or not isinstance(values.get(CONFIG_BRANDS), dict):
        raise ValueError(f'must be an object with "{CONFIG_BRANDS}": {{"<brand>": {{...}}}}.')
    entries = values[CONFIG_BRANDS]
    if not entries:
        raise ValueError(f"{CONFIG_BRANDS} has no brands. Add at least one.")

    brands: dict[str, Brand] = {}
    model_owners: dict[str, str] = {}
    for raw_name, entry in entries.items():
        name = raw_name.strip()
        if not name:
            raise ValueError(f"{CONFIG_BRANDS} has a brand with an empty name.")
        if any(existing.casefold() == name.casefold() for existing in brands):
            raise ValueError(f"{CONFIG_BRANDS} has the brand {name!r} more than once.")
        if not isinstance(entry, dict):
            raise ValueError(f"brand {name!r} must be an object with {', '.join(BRAND_KEYS)}.")
        unknown = sorted(set(entry) - set(BRAND_KEYS))
        if unknown:
            raise ValueError(f"brand {name!r} has unknown keys: {', '.join(unknown)}.")

        models = _parse_models(name, entry.get(BRAND_MODELS))
        for model in models:
            owner = model_owners.get(model.casefold())
            if owner is not None:
                raise ValueError(f"the model {model!r} is in brand {owner!r} and brand {name!r}. A model has one brand.")
            model_owners[model.casefold()] = name

        try:
            inspec = parse_requirement(name, entry.get(BRAND_INSPEC_REQUIREMENTS))
        except InspecRequirementError as error:
            raise ValueError(f"{BRAND_INSPEC_REQUIREMENTS} of {error}") from error
        brands[name] = Brand(name, models, inspec)
    return brands


def _parse_models(brand: str, values: Any) -> tuple[str, ...]:
    if not isinstance(values, list) or not values:
        raise ValueError(f'{BRAND_MODELS} of brand {brand!r} must be a list such as ["{brand}12", "{brand}16"].')
    models: list[str] = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{BRAND_MODELS} of brand {brand!r} has an empty model.")
        model = value.strip()
        if any(existing.casefold() == model.casefold() for existing in models):
            raise ValueError(f"{BRAND_MODELS} of brand {brand!r} has {model!r} twice.")
        models.append(model)
    return tuple(models)


def load_brands(config_file: Path) -> dict[str, Brand]:
    """Reads and checks brand-config.json. Raises ConfigurationError if it's missing or invalid."""
    if not config_file.is_file():
        raise ConfigurationError(
            f"{config_file} was not found. Create it with brand-setting.bat, or copy "
            f"{config_file.name}.example and fill it in."
        )
    try:
        values = json.loads(config_file.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ConfigurationError(f"{config_file} isn't valid JSON: {error}") from error
    except OSError as error:
        raise ConfigurationError(f"{config_file} can't be read: {error}") from error
    try:
        return parse_brands(values)
    except ValueError as error:
        raise ConfigurationError(f"{config_file}: {error}") from error


def find_brand_of_model(brands: dict[str, Brand], model: str) -> tuple[Brand, str] | None:
    """Returns (brand, model as written in the config), ignoring case, or None if unknown."""
    for brand in brands.values():
        for known in brand.models:
            if known.casefold() == model.strip().casefold():
                return brand, known
    return None


def all_models(brands: dict[str, Brand]) -> list[str]:
    return [model for brand in brands.values() for model in brand.models]
