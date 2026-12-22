"""One-shot, local HomeFlix key import. Never prints credentials."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys
import xml.etree.ElementTree as ET
import app

CONFIG_ROOT = Path("/service-config")
SERVICES = ("sonarr", "radarr", "prowlarr", "seerr")
MAX_CONFIG_BYTES = 2 * 1024 * 1024


def read_key(service, root=CONFIG_ROOT):
    if service not in SERVICES:
        raise ValueError("Unsupported service.")
    filename = "settings.json" if service == "seerr" else "config.xml"
    with (root / service / filename).open("rb") as f:
        raw = f.read(MAX_CONFIG_BYTES + 1)
    if len(raw) > MAX_CONFIG_BYTES:
        raise ValueError("Config too large.")
    if service == "seerr":
        data = json.loads(raw)
        # Seerr uses main.apiKey in settings.json. Older/future layouts
        # may differ; an unsupported file is not treated as a valid key.
        key = data.get("main", {}).get("apiKey")
    else:
        key = ET.fromstring(raw).findtext("./ApiKey")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("API key not found.")
    key = key.strip()
    app.validate_key(service, key)
    return key


def verify(service, root=CONFIG_ROOT):
    try:
        key = read_key(service, root)
    except FileNotFoundError:
        return service, None, "Configuration not present; complete the first-run setup."
    except PermissionError:
        return service, None, "Configuration not readable by the setup user; use manual key entry."
    except Exception:
        return service, None, "API key unavailable in configuration; use the service UI."
    try:
        result = app.service_api(service, app.SERVICES[service][3], key=key)
        if not isinstance(result, dict):
            raise ValueError("Unexpected API response.")
        # System status endpoints must return real service identity/version.
        # Seerr settings/main returns the API key; check equality, not just HTTP 200.
        if service == "seerr":
            if result.get("apiKey") != key:
                raise ValueError("Key rejected.")
        elif not result.get("version") and not result.get("appName"):
            raise ValueError("Unexpected status response.")
    except Exception:
        return service, None, "Key could not be verified; finish setup, check service and try again."
    return service, key, "Verified and imported."


def run(root=CONFIG_ROOT):
    with ThreadPoolExecutor(max_workers=len(SERVICES)) as pool:
        results = list(pool.map(lambda name: verify(name, root), SERVICES))
    good = {name: key for name, key, _ in results if key}
    try:
        app.store_keys(good)
    except Exception:
        print("Could not save integration keys. Check the HomeFlix state volume and UID/GID.", file=sys.stderr)
        return 1
    for name, _, message in results:
        print(f"{app.SERVICES[name][0]}: {message}")
    print(f"Imported {len(good)} of {len(SERVICES)} API keys. Existing keys for failed services were preserved.")
    if len(good) == len(SERVICES):
        print("Open HomeFlix > Setup and select Refresh checks.")
        return 0
    print("Finish any pending service setup and rerun this command, or enter its key manually.")
    return 2


if __name__ == "__main__":
    sys.exit(run())
