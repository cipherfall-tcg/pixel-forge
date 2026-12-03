# Native onedir bundles; Qt libraries remain replaceable shared libraries.
import os
import sys
import tomllib
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules
root=Path(SPECPATH)
version=tomllib.loads((root/"pyproject.toml").read_text())["project"]["version"]
datas=[(str(root/'pixel_forge/depixelize.mjs'),'pixel_forge'),
       (str(root/'pixel_forge/assets'),'pixel_forge/assets'),
       (str(root/'node_modules'),'node_modules'),(str(root/'vendor/node'),'vendor/node')]
hidden=collect_submodules('scalerack')+['pixel_forge.gui','pixel_forge.cli','pixel_forge.worker','pixel_forge.smoke','PySide6.QtSvg','PySide6.QtSvgWidgets']
a=Analysis([str(root/'scripts/entry.py')],pathex=[str(root)],datas=datas,hiddenimports=hidden,
    excludes=['PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','PySide6.QtWebEngineQuick',
              'PySide6.QtQml','PySide6.QtQuick','PySide6.QtPdf','PySide6.QtPdfWidgets',
              'PySide6.QtMultimedia','PySide6.Qt3DCore','tkinter'])
identity=os.environ.get('PIXEL_FORGE_SIGNING_IDENTITY') if sys.platform=='darwin' else None
entitlements=str(root/'packaging/macos/entitlements.plist') if identity else None
icon=str(root/'pixel_forge/assets/icon.icns') if sys.platform=='darwin' else str(root/'pixel_forge/assets/icon.ico')
pyz=PYZ(a.pure)
cli=EXE(pyz,a.scripts,[],exclude_binaries=True,name='pixel-forge',console=True,icon=icon,codesign_identity=identity,entitlements_file=entitlements)
gui=EXE(pyz,a.scripts,[],exclude_binaries=True,name='pixel-forge-gui',console=False,icon=icon,codesign_identity=identity,entitlements_file=entitlements)
coll=COLLECT(cli,gui,a.binaries,a.datas,strip=False,upx=False,name='PixelForge')
if sys.platform=='darwin':
    # COLLECT sorts entries alphabetically; give BUNDLE the GUI explicitly first.
    app=BUNDLE(gui,coll,name='Pixel Forge.app',icon=icon,bundle_identifier='org.cipherfall.pixel-forge',
       codesign_identity=identity,entitlements_file=entitlements,
       info_plist={'CFBundleShortVersionString':version.split('-')[0],'NSHighResolutionCapable':True,
                   'CFBundleExecutable':'pixel-forge-gui','LSBackgroundOnly':False,'LSUIElement':False})
