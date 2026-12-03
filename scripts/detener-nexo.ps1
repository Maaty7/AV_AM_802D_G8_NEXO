<#
.SINOPSIS
    Apaga el tunel de ngrok y el servidor de desarrollo de NEXO (puerto 8000),
    cerrando tambien las ventanas que abrio iniciar-nexo.ps1. No toca
    PostgreSQL.

    Ejecutar desde cualquier carpeta:
        powershell -ExecutionPolicy Bypass -File scripts\detener-nexo.ps1
#>

function Escribir-Ok($texto) { Write-Host "  OK: $texto" -ForegroundColor Green }
function Escribir-Aviso($texto) { Write-Host "  AVISO: $texto" -ForegroundColor Yellow }

# Cierra el proceso y, si su padre es la ventana de PowerShell que lo lanzo, tambien esa ventana.
function Detener-ConVentana([int]$id, [string]$marca) {
    $proceso = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
    while ($proceso) {
        $padre = Get-CimInstance Win32_Process -Filter "ProcessId=$($proceso.ParentProcessId)" -ErrorAction SilentlyContinue
        if ($padre -and $padre.Name -eq "powershell.exe" -and $padre.CommandLine -match $marca) {
            Stop-Process -Id $padre.ProcessId -Force -ErrorAction SilentlyContinue
        }
        if ($padre -and $padre.Name -eq "python.exe") { $proceso = $padre } else { $proceso = $null }
    }
    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
}

Write-Host "`n== Tunel de ngrok ==" -ForegroundColor Cyan
$ngrok = Get-Process ngrok -ErrorAction SilentlyContinue
if ($ngrok) {
    $ngrok | ForEach-Object { Detener-ConVentana $_.Id "ngrok" }
    Escribir-Ok "ngrok detenido."
} else {
    Escribir-Aviso "ngrok no estaba corriendo."
}

Write-Host "`n== Servidor (puerto 8000) ==" -ForegroundColor Cyan
$conexiones = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($conexiones) {
    $conexiones.OwningProcess | Select-Object -Unique | ForEach-Object { Detener-ConVentana $_ "runserver" }
    Start-Sleep -Seconds 1
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
        Escribir-Aviso "El puerto 8000 sigue en uso. Cierra a mano la ventana del servidor."
    } else {
        Escribir-Ok "Servidor detenido."
    }
} else {
    Escribir-Aviso "El servidor no estaba corriendo."
}

Write-Host "`nListo. Para volver a encender: scripts\iniciar-nexo.ps1 -Tunel" -ForegroundColor Cyan
