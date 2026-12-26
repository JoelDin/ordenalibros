# PyInstaller recipe for every platform. Run from the repository root:
#   pyinstaller --noconfirm packaging/ordenalibros.spec
# Result: dist/OrdenaLibros/ (a folder with the app) and, on macOS, dist/OrdenaLibros.app
import platform
import re
import sys
from pathlib import Path, PurePath

import certifi

ROOT = Path(SPECPATH).parent
PACKAGE = ROOT / "src" / "ordenalibros"
VERSION = re.search(r'__version__ = "([\d.]+)"', (PACKAGE / "__init__.py").read_text(encoding="utf-8"))[1]
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
ICON = PACKAGE / "assets" / ("icon.icns" if MAC else "icon.ico")

# Optional extras of our dependencies. The app never uses them and they would multiply the download size.
EXCLUDES = [
    "tkinter", "_tkinter", "numpy", "pandas", "PIL", "lxml", "matplotlib", "IPython", "pytest",
    "pymupdf4llm", "pymupdf.layout", "onnxruntime", "networkx", "yaml", "psutil", "tabulate", "fontTools",
    *(f"PySide6.{name}" for name in (
        "QtConcurrent", "QtDesigner", "QtHelp", "QtLabsStyleKit", "QtOpenGL", "QtOpenGLWidgets", "QtQml",
        "QtQmlFeatures", "QtQuick", "QtQuickControls2", "QtQuickTest", "QtQuickWidgets", "QtSql", "QtTest",
        "QtUiTools", "QtXml",
    )),
]

# Files that dependencies bring along but a widgets application never loads.
UNWANTED = re.compile(
    r"""
    mupdf-devel | opengl32sw\.dll$ | d3dcompiler_\d+\.dll$
    | Qt6?(Qml|Quick|VirtualKeyboard|Pdf|EglF)  # libraries, on any platform
    | plugins/(egldeviceintegrations|qmltooling|sqldrivers|designer|generic)/
    | plugins/platforms/(lib)?q(eglfs|linuxfb|minimalegl|vkkhrdisplay|vnc)
    | plugins/platformthemes/(lib)?qgtk3
    | plugins/imageformats/(lib)?q(pdf|tga|tiff|wbmp)
    """,
    re.VERBOSE,
)
# On Linux these must be the ones of the computer the app runs on: they work together with its graphics drivers,
# fonts and desktop, and an older bundled copy breaks them. Same idea as the AppImage exclude list.
SYSTEM_LIBRARIES = re.compile(
    r"lib(stdc\+\+|gcc_s|GL|GLX|GLdispatch|EGL|X11|X11-xcb|Xau|Xdmcp|Xext|xcb|fontconfig|freetype|harfbuzz|graphite2|"
    r"png16|expat|z|zstd|brotli\w+|glib-2\.0|gthread-2\.0|gobject-2\.0|gio-2\.0|gmodule-2\.0|pcre2-8|dbus-1|systemd|"
    r"wayland-\w+)\.so"
)
QT_LANGUAGES = {"qtbase_en.qm", "qtbase_es.qm", "qtbase_gl.qm"}


def wanted(entry):
    target = PurePath(entry[0]).as_posix()
    name = target.rsplit("/", 1)[-1]
    if name.endswith(".qm"):
        return name in QT_LANGUAGES
    if sys.platform.startswith("linux") and SYSTEM_LIBRARIES.match(name):
        return False
    return not UNWANTED.search(target)


analysis = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(PACKAGE / "locales"), "ordenalibros/locales"),
        (str(PACKAGE / "assets"), "ordenalibros/assets"),
        (certifi.where(), "certifi"),
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "packaging" / "THIRD_PARTY.txt"), "."),
    ],
    runtime_hooks=[str(ROOT / "packaging" / "runtime_hook.py")],
    excludes=EXCLUDES,
)
analysis.binaries = [entry for entry in analysis.binaries if wanted(entry)]
analysis.datas = [entry for entry in analysis.datas if wanted(entry)]


def windows_version():
    """The details Windows shows in the properties of the .exe."""
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numbers = tuple([*map(int, VERSION.split(".")), 0, 0, 0][:4])
    texts = {
        "CompanyName": "JoelDin", "FileDescription": "OrdenaLibros", "FileVersion": VERSION,
        "InternalName": "OrdenaLibros", "LegalCopyright": "AGPL-3.0-or-later", "OriginalFilename": "OrdenaLibros.exe",
        "ProductName": "OrdenaLibros", "ProductVersion": VERSION,
    }
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in texts.items()])]),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )


exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="OrdenaLibros" if WINDOWS or MAC else "ordenalibros",
    icon=str(ICON) if WINDOWS or MAC else None,
    version=windows_version() if WINDOWS else None,
    target_arch=platform.machine() if MAC else None,  # Qt ships both architectures: keep only this one
    console=False,
    upx=False,  # packed programs are slower to start and set off antivirus false alarms
)
folder = COLLECT(exe, analysis.binaries, analysis.datas, name="OrdenaLibros", upx=False)

if MAC:
    app = BUNDLE(
        folder,
        name="OrdenaLibros.app",
        icon=str(ICON),
        bundle_identifier="io.github.joeldin.ordenalibros",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "OrdenaLibros",
            "CFBundleLocalizations": ["en", "es", "gl"],
            "LSApplicationCategoryType": "public.app-category.productivity",
            "LSMinimumSystemVersion": "14.0",  # what the bundled Qt needs
            "NSHighResolutionCapable": True,
            "NSPrincipalClass": "NSApplication",
        },
    )
