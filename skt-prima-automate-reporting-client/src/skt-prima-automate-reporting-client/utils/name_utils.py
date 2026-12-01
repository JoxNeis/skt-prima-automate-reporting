"""Plant/building/unit as used in file names and row UUIDs."""
import re

from report_settings import ARCHIVE_NAME_SPACE_REPLACEMENT
from utils.errors import ConfigurationError

INVALID_NAME_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def clean_name_part(value: str, setting: str) -> str:
    """The value usable in a file name or row UUID: spaces replaced, no invalid characters.

    Raises ConfigurationError naming the device `setting` (plant, building, unit) if it can't be used.
    """
    text = " ".join(str(value).split())
    if not text or INVALID_NAME_CHARACTERS.search(text) or text.strip(".") != text:
        raise ConfigurationError(
            f"The device's {setting} {value!r} can't be used in a file name or row UUID. It must not be empty, "
            'contain < > : " / \\ | ? * or start or end with a dot.'
        )
    return text.replace(" ", ARCHIVE_NAME_SPACE_REPLACEMENT)
