# Install the published release as a user would, open it, and update it. For build servers: it closes OrdenaLibros.
$ErrorActionPreference = 'Stop'
Get-Content -Raw install.ps1 | Invoke-Expression
Start-Sleep 15
$app = Get-Process OrdenaLibros
$exe = $app[0].Path
"Running: $exe"
$marked = Get-ChildItem (Split-Path $exe) -Recurse -File | Where-Object {
    Get-Item -LiteralPath $_.FullName -Stream Zone.Identifier -ErrorAction SilentlyContinue }
if ($marked) { throw "Marked as downloaded: $($marked[0])" }
$app | Stop-Process -Force
Start-Sleep 3
Get-Content -Raw install.ps1 | Invoke-Expression
Start-Sleep 10
Get-Process OrdenaLibros | Stop-Process -Force
python packaging/smoke_test.py $exe
if ($LASTEXITCODE) { throw 'The self-test failed' }
