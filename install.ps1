# Install or update OrdenaLibros on Windows, for the current user and without an administrator:
#   irm https://raw.githubusercontent.com/JoelDin/ordenalibros/main/install.ps1 | iex
# Downloads the installer of the latest release, checks its SHA-256 and runs it. It changes no security setting.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'  # the progress bar makes downloads many times slower
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072  # TLS 1.2

    $release = 'https://github.com/JoelDin/ordenalibros/releases/latest/download'
    $name = 'OrdenaLibros-Windows-Setup.exe'
    $folder = Join-Path ([IO.Path]::GetTempPath()) ('ordenalibros-' + [guid]::NewGuid())
    New-Item -ItemType Directory $folder | Out-Null
    try {
        $setup = Join-Path $folder $name
        $sums = Join-Path $folder 'SHA256SUMS'
        Write-Host 'Downloading OrdenaLibros...'
        Invoke-WebRequest "$release/$name" -OutFile $setup -UseBasicParsing
        Invoke-WebRequest "$release/SHA256SUMS" -OutFile $sums -UseBasicParsing

        $line = Get-Content $sums | Where-Object { ($_ -split '\s+\*?', 2)[1] -eq $name }
        $expected = ("$line" -split '\s+')[0]
        if (-not $expected -or (Get-FileHash $setup -Algorithm SHA256).Hash -ne $expected) {
            throw 'The download is damaged or was altered, so nothing was installed. Please try again.'
        }

        Write-Host 'Installing...'
        $run = Start-Process $setup '/SILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER' -Wait -PassThru
        if ($run.ExitCode -ne 0) { throw "The installer ended with code $($run.ExitCode)." }
    }
    finally {
        Remove-Item $folder -Recurse -Force -ErrorAction SilentlyContinue
    }

    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0B3B52-5B0C-4E0E-9A57-6C1B8B0F2D41}_is1'
    Start-Process (Join-Path (Get-ItemProperty $key).InstallLocation 'OrdenaLibros.exe')
    Write-Host 'Done. OrdenaLibros is in your Start menu.'
}
