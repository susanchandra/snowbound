# Contingency B only (docs/CONTINGENCY.md). Starts the portable Ollama server with models stored on D:.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\ollama_serve.ps1          (leave it running)
#         powershell -ExecutionPolicy Bypass -File scripts\ollama_serve.ps1 -Pull    (download qwen3:4b, 2.5 GB)
param([switch]$Pull, [string]$Model = "qwen3:4b")
$Exe = "D:\tools\ollama\ollama.exe"
if (-not (Test-Path $Exe)) { throw "Ollama not found at $Exe (portable zip from github.com/ollama/ollama releases)" }
$env:OLLAMA_MODELS = "D:\tools\ollama-models"   # keep multi-GB models off C:
$env:OLLAMA_HOST = "127.0.0.1:11434"            # local only, never exposed on the network
New-Item -ItemType Directory -Force $env:OLLAMA_MODELS | Out-Null
if ($Pull) {
  $srv = Start-Process -FilePath $Exe -ArgumentList "serve" -WindowStyle Hidden -PassThru
  Start-Sleep -Seconds 3
  & $Exe pull $Model
  $code = $LASTEXITCODE
  Stop-Process -Id $srv.Id -ErrorAction SilentlyContinue
  exit $code
}
& $Exe serve
