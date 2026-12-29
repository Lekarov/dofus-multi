"""Live Windows DWM previews. No capture, input or activation of source windows."""
import ctypes
from ctypes import wintypes


class Properties(ctypes.Structure):
    _fields_ = [('flags', wintypes.DWORD), ('destination', wintypes.RECT),
                ('source', wintypes.RECT), ('opacity', wintypes.BYTE),
                ('visible', wintypes.BOOL), ('client_only', wintypes.BOOL)]


class WindowThumbnail:
    def __init__(self, destination, source):
        self.handle = wintypes.HANDLE()
        self.api = ctypes.WinDLL('dwmapi')
        self.api.DwmRegisterThumbnail.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.POINTER(wintypes.HANDLE)]
        self.api.DwmRegisterThumbnail.restype = ctypes.c_long
        self.api.DwmUpdateThumbnailProperties.argtypes = [wintypes.HANDLE, ctypes.POINTER(Properties)]
        self.api.DwmUpdateThumbnailProperties.restype = ctypes.c_long
        self.api.DwmQueryThumbnailSourceSize.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.SIZE)]
        self.api.DwmQueryThumbnailSourceSize.restype = ctypes.c_long
        self.api.DwmUnregisterThumbnail.argtypes = [wintypes.HANDLE]
        self.api.DwmUnregisterThumbnail.restype = ctypes.c_long
        if self.api.DwmRegisterThumbnail(destination, source, ctypes.byref(self.handle)) < 0:
            self.handle = wintypes.HANDLE()

    def update(self, rect, visible=True, ratio=1.0):
        if not self.handle:
            return False
        # Preserve aspect ratio instead of stretching the game UI.
        size = wintypes.SIZE()
        if self.api.DwmQueryThumbnailSourceSize(self.handle, ctypes.byref(size)) >= 0 and size.cx and size.cy:
            scale = min(rect.width() / size.cx, rect.height() / size.cy)
            width, height = size.cx * scale, size.cy * scale
            x = rect.x() + (rect.width() - width) / 2
            y = rect.y() + (rect.height() - height) / 2
        else:
            x, y, width, height = rect.x(), rect.y(), rect.width(), rect.height()
        props = Properties()
        props.flags = 1 | 4 | 8 | 16
        props.destination = wintypes.RECT(round(x * ratio), round(y * ratio),
                                         round((x + width) * ratio), round((y + height) * ratio))
        props.opacity = 255
        props.visible = visible
        props.client_only = True
        return self.api.DwmUpdateThumbnailProperties(self.handle, ctypes.byref(props)) >= 0

    def close(self):
        if self.handle:
            self.api.DwmUnregisterThumbnail(self.handle)
            self.handle = wintypes.HANDLE()
