"""Processes a saved report JSON file without contacting the server: calculates it, archives
it and appends it to SKT PRIMA MONITORING PLANT and SKT DATABASE IPC."""

import logging
import sys

from client.append_to_database import (
    AppendDatabaseError,
    PostAppendError,
    append_data_to_excel_database,
)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    input_json_path = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        append_data_to_excel_database(input_json_path)
    except PostAppendError as error:
        sys.exit(str(error))
    except AppendDatabaseError as error:
        sys.exit(f"Nothing was archived or appended: {error}")


if __name__ == "__main__":
    main()
