# Native onedir bundles; Qt libraries remain replaceable shared libraries.
import sys
import tomllib
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules
root=Path(SPECPATH)
version=tomllib.loads((root/"pyproject.toml").read_text())["project"]["version"]
datas=[(str(root/'pixel_forge/depixelize.mjs'),'pixel_forge'),
       (str(root/'node_modules'),'node_modules'),(str(root/'vendor/node'),'vendor/node')]
hidden=collect_submodules('scalerack')+['pixel_forge.gui','pixel_forge.cli','pixel_forge.worker','pixel_forge.smoke','PySide6.QtSvg','PySide6.QtSvgWidgets']
a=Analysis([str(root/'scripts/entry.py')],pathex=[str(root)],datas=datas,hiddenimports=hidden,
    excludes=['PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','PySide6.QtWebEngineQuick',
              'PySide6.QtQml','PySide6.QtQuick','PySide6.QtPdf','PySide6.QtPdfWidgets',
              'PySide6.QtMultimedia','PySide6.Qt3DCore','tkinter'])
pyz=PYZ(a.pure)
cli=EXE(pyz,a.scripts,[],exclude_binaries=True,name='pixel-forge',console=True)
gui=EXE(pyz,a.scripts,[],exclude_binaries=True,name='pixel-forge-gui',console=False)
coll=COLLECT(cli,gui,a.binaries,a.datas,strip=False,upx=False,name='PixelForge')
if sys.platform=='darwin':
    app=BUNDLE(coll,name='Pixel Forge.app',bundle_identifier='org.cipherfall.pixel-forge',
       info_plist={'CFBundleShortVersionString':version.split('-')[0],'NSHighResolutionCapable':True})
