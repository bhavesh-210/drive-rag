"""Sign in to Google once, in the browser, and save a read-only token for the sync.

    python -m connectors.google_login
"""
import os
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

import config as C
from connectors.google_drive import SCOPES


def main() -> int:
    if not C.GOOGLE_OAUTH_CLIENT.exists():
        print(f"OAuth client file not found: {C.GOOGLE_OAUTH_CLIENT}\nSee 'Connect Google Drive' in README.md.")
        return 1
    flow = InstalledAppFlow.from_client_secrets_file(str(C.GOOGLE_OAUTH_CLIENT), SCOPES)
    credentials = flow.run_local_server(port=0, open_browser="--no-browser" not in sys.argv)
    fd = os.open(C.GOOGLE_TOKEN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # readable by this user only
    with os.fdopen(fd, "w") as f:
        f.write(credentials.to_json())
    print(f"Signed in. Token saved to {C.GOOGLE_TOKEN}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
