"""Pastas conhecidas do Windows (respeita redirecionamentos, ex.: OneDrive)."""

import ctypes
import uuid
from pathlib import Path

_FOLDER_IDS = {
    "desktop": ("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "Desktop"),
    "documents": ("FDD39AD0-238F-46AF-ADB4-6C85480369C7", "Documents"),
    "downloads": ("374DE290-123F-4565-9164-39C4925E467B", "Downloads"),
    "music": ("4BD8D571-6D19-48D3-BE97-422220080E43", "Music"),
    "pictures": ("33E28130-4E1E-4676-835A-98395C3BC3BB", "Pictures"),
    "videos": ("18989B1D-99B5-455B-841C-AB7C74E4DDFC", "Videos"),
}


def get_known_folder(key: str) -> Path:
    folder_id, fallback_name = _FOLDER_IDS[key]
    try:
        guid = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(folder_id).bytes_le)
        path_pointer = ctypes.c_wchar_p()
        result = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(guid), 0, None, ctypes.byref(path_pointer)
        )
        if result == 0 and path_pointer.value:
            path = Path(path_pointer.value)
            ctypes.windll.ole32.CoTaskMemFree(path_pointer)
            return path
    except (AttributeError, OSError):
        pass
    return Path.home() / fallback_name
