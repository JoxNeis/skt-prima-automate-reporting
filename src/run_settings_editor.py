"""Opens a settings page in the browser: server-setting.bat, client-setting.bat and
brand-setting.bat run this.

Usage: python src/run_settings_editor.py <server|client|brand> [port]

- server: config/server-config.json, on the server device.
- client: config/client-config.json (master data, groups and server devices), on the client.
- brand: config/brand-config.json (brands, models and inspec requirements), on the client.

Keep this window open while editing. Press Ctrl+C to close the page's server.
"""

import sys
import webbrowser

from settings_editor.web import EDITOR_HOST, PAGES, create_settings_server


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    page = sys.argv[1] if len(sys.argv) > 1 else ""
    if page not in PAGES:
        sys.exit(f"Usage: python src/run_settings_editor.py <{'|'.join(PAGES)}> [port]")
    try:
        port = int(sys.argv[2]) if len(sys.argv) > 2 else PAGES[page][1]
    except ValueError:
        sys.exit(f"The port must be a whole number, such as {PAGES[page][1]}.")

    try:
        server = create_settings_server(page, port)
    except OSError as error:
        sys.exit(
            f"Could not open the {page} settings on port {port}: {error}\n"
            f"They may already be open at http://{EDITOR_HOST}:{port}/. Otherwise, choose another "
            f"port: python src/run_settings_editor.py {page} {port + 10}"
        )

    url = f"http://{EDITOR_HOST}:{port}/"
    print(f"{page.capitalize()} settings: {url}")
    print("Keep this window open while editing. Press Ctrl+C to close it.")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print("Settings closed")


if __name__ == "__main__":
    main()
