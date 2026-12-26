$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    $versions=(Resolve-Path "$PSScriptRoot/../versions.json").Path
    $tool=(Get-Content -Raw $versions | ConvertFrom-Json).tool
    if ($tool -notmatch '^v[0-9]+\.[0-9]+\.[0-9]+$') {throw 'Invalid tool version'}
    $name="Xhub-tool-$tool"
    python -m PyInstaller --noconfirm --distpath build/dist --specpath build --workpath build/pack `
        --onefile --windowed --name $name --add-data "$versions;." --paths . --paths sdk `
        --collect-all libusb_package --hidden-import usb.backend.libusb1 `
        --collect-data qfluentwidgets --collect-data pyqtgraph --log-level WARN gui/app.py
    if($LASTEXITCODE){throw 'PyInstaller failed'}
    if((Get-FileHash ./wchisp.exe).Hash -ne '4A38FBB0C8F535E0C0AECE610DCA18E6FCECE3891F6D5AC58C8132E025A28D21'){throw 'Check wchisp.exe'}
    Copy-Item ./wchisp.exe build/dist/wchisp.exe
    Get-Item "build/dist/$name.exe"
} finally { Pop-Location }
