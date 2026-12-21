@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
python -m pip install --upgrade pip || goto :error
python -m pip install -r requirements.txt || goto :error
python prepare_assets.py || goto :error
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "铁包金吉娃娃桌宠" --add-data "a6451fb3-158c-4089-914c-857a3a529295.png;." --add-data "body_layer.png;." --add-data "left_paw_layer.png;." --add-data "right_paw_layer.png;." --add-data "mouse_paw_layer.png;." --add-data "mouse_ref.png;." --add-data "keyboard_ref.png;." --add-data "front_arm.png;." --collect-all pynput pet.py || goto :error
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" goto :error
"%ISCC%" installer.iss || goto :error
echo SUCCESS: dist\铁包金吉娃娃桌宠_V2.5.0_矢量键鼠版.exe
exit /b 0
:error
echo BUILD FAILED
exit /b 1
