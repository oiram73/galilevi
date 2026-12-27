import os
from PyInstaller.utils.hooks import collect_submodules
datas = []
for name in ["VERSION", "gui.ly", "README.md", "MANUALE.md", "MANUAL.md", "LICENSE", "splash.jpg", "galilevi_icon.png", "galilevi.desktop"]:
    if os.path.exists(name):
        datas.append((name, "."))
datas.append(("scripts", "scripts"))
icon = None
for candidate in ["galilevi.ico", "galilevi.icns", "galilevi_icon.png"]:
    if os.path.exists(candidate):
        icon = candidate
        break
a = Analysis(["main.py"], pathex=[], binaries=[], datas=datas, hiddenimports=collect_submodules("lilyeditor"), hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="GalileVi", debug=False, bootloader_ignore_signals=False, strip=False, upx=False, console=False, icon=icon)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="GalileVi")
app = BUNDLE(coll, name="GalileVi.app", icon=icon, bundle_identifier="io.github.oiram73.galilevi")
