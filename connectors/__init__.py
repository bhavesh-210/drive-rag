import config as C
from connectors.base import Connector, SourceError


def get_connector() -> Connector:
    if C.SOURCE == "gdrive":
        from connectors.google_drive import GoogleDriveConnector
        return GoogleDriveConnector()
    if C.SOURCE == "local":
        from connectors.local_folder import LocalFolderConnector
        return LocalFolderConnector()
    raise SourceError(f"Unknown SOURCE '{C.SOURCE}'. Use gdrive or local.")
