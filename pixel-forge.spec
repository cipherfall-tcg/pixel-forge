# Independent onedir distributions; only the GUI includes a private worker.
import os
import sys
import tomllib
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root=Path(SPECPATH)
version=tomllib.loads((root/'pyproject.toml').read_text())['project']['version']
datas=[(str(root/'docs'),'docs'),(str(root/'examples'),'examples'),
       (str(root/'THIRD_PARTY.md'),'.'),(str(root/'LICENSE'),'.'),(str(root/'pixel_forge/depixelize.mjs'),'pixel_forge'),
       (str(root/'pixel_forge/assets'),'pixel_forge/assets'),
       (str(root/'node_modules'),'node_modules'),(str(root/'vendor/node'),'vendor/node')]+collect_data_files('certifi')
hidden=collect_submodules('scalerack')+['pixel_forge.gui','pixel_forge.cli','pixel_forge.worker',
    'pixel_forge.smoke','pixel_forge.cli_smoke','PySide6.QtSvg','PySide6.QtSvgWidgets']
entry_names={'entry.py','cli_entry.py','worker_entry.py'}
a=Analysis([str(root/'scripts'/name) for name in ('entry.py','cli_entry.py','worker_entry.py')],pathex=[str(root)],datas=datas,hiddenimports=hidden,
    excludes=['PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','PySide6.QtWebEngineQuick',
              'PySide6.QtQml','PySide6.QtQuick','PySide6.QtPdf','PySide6.QtPdfWidgets',
              'PySide6.QtMultimedia','PySide6.Qt3DCore','tkinter'])
identity=os.environ.get('PIXEL_FORGE_SIGNING_IDENTITY') if sys.platform=='darwin' else None
entitlements=str(root/'packaging/macos/entitlements.plist') if identity else None
icon=str(root/'pixel_forge/assets/icon.icns') if sys.platform=='darwin' else str(root/'pixel_forge/assets/icon.ico')
pyz=PYZ(a.pure)
options=dict(exclude_binaries=True,icon=icon,codesign_identity=identity,entitlements_file=entitlements)
def scripts_for(name):
    # Retain PyInstaller runtime hooks but run only this product's entry script.
    return [item for item in a.scripts if Path(item[1]).name not in entry_names or Path(item[1]).name==name]
gui=EXE(pyz,scripts_for('entry.py'),[],name='pixel-forge-gui',console=False,**options)
# On Windows/Linux the worker is moved alongside its runtime, inside _internal.
worker=EXE(pyz,scripts_for('worker_entry.py'),[],name='pixel-forge-worker',console=True,
           contents_directory='_internal' if sys.platform=='darwin' else '.',**options)
cli=EXE(pyz,scripts_for('cli_entry.py'),[],name='pixel-forge',console=True,**options)
gui_coll=COLLECT(gui,worker,a.binaries,a.datas,strip=False,upx=False,name='PixelForgeGUI')
cli_coll=COLLECT(cli,a.binaries,a.datas,strip=False,upx=False,name='PixelForgeCLI')
if sys.platform=='darwin':
    # Explicit first EXE controls entry point and foreground/background mode.
    app=BUNDLE(gui,gui_coll.toc,name='Pixel Forge.app',icon=icon,
        bundle_identifier='org.cipherfall.pixel-forge',codesign_identity=identity,
        entitlements_file=entitlements,info_plist={'CFBundleShortVersionString':version.split('-')[0],
        'NSHighResolutionCapable':True,'CFBundleExecutable':'pixel-forge-gui',
        'LSBackgroundOnly':False,'LSUIElement':False})
    cli_app=BUNDLE(cli,cli_coll.toc,name='Pixel Forge CLI.app',icon=icon,
        bundle_identifier='org.cipherfall.pixel-forge.cli',codesign_identity=identity,
        entitlements_file=entitlements,info_plist={'CFBundleShortVersionString':version.split('-')[0],
        'CFBundleExecutable':'pixel-forge','LSBackgroundOnly':True})
