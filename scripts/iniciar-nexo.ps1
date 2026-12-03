<#
.SINOPSIS
    Deja el backend de NEXO listo para trabajar: PostgreSQL corriendo,
    IP de red revisada contra la configuracion local, migraciones
    aplicadas y el servidor de desarrollo escuchando en 0.0.0.0:8000.

.DESCRIPCION
    No contiene contraseñas ni IPs fijas: la IP se detecta en el momento
    y se compara contra Nexo_App/local.properties y backend/.env, que
    son archivos locales ignorados por git. Si PostgreSQL necesita
    permisos de administrador para iniciar, pedira aceptar un UAC.

    Ejecutar desde cualquier carpeta:
        powershell -ExecutionPolicy Bypass -File scripts\iniciar-nexo.ps1

    Con -Tunel, ademas abre en otra ventana un tunel HTTPS de ngrok hacia el
    puerto 8000, para que telefonos en otras redes usen el backend. El
    dominio se lee de NGROK_DOMAIN en backend/.env (nunca se escribe aca):
        powershell -ExecutionPolicy Bypass -File scripts\iniciar-nexo.ps1 -Tunel

.PARAMETER Tunel
    Inicia tambien "ngrok http --url=https://<NGROK_DOMAIN> 8000" en otra ventana.
#>

param(
    [switch]$Tunel
)

$raiz = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $raiz "backend"
$appAndroid = Join-Path $raiz "Nexo_App"

function Escribir-Paso($texto) { Write-Host "`n== $texto ==" -ForegroundColor Cyan }
function Escribir-Ok($texto) { Write-Host "  OK: $texto" -ForegroundColor Green }
function Escribir-Aviso($texto) { Write-Host "  AVISO: $texto" -ForegroundColor Yellow }
function Escribir-Error($texto) { Write-Host "  ERROR: $texto" -ForegroundColor Red }

# --- 1. Servicio de PostgreSQL ---------------------------------------------
Escribir-Paso "PostgreSQL"
try {
    $servicio = Get-Service -Name "postgresql-x64-*" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $servicio) {
        Escribir-Error "No se encontro el servicio de PostgreSQL (postgresql-x64-*). Instalalo o revisa el nombre del servicio."
    } elseif ($servicio.Status -eq "Running") {
        Escribir-Ok "$($servicio.Name) ya esta corriendo."
    } else {
        Escribir-Aviso "$($servicio.Name) esta detenido. Intentando iniciarlo..."
        try {
            Start-Service -Name $servicio.Name -ErrorAction Stop
            Escribir-Ok "$($servicio.Name) iniciado."
        } catch {
            Write-Host "  Se necesita una ventana elevada para iniciar el servicio. Acepta el cuadro de UAC que va a aparecer." -ForegroundColor Yellow
            Start-Process powershell -Verb RunAs -ArgumentList '-NoExit', '-Command', "Start-Service -Name '$($servicio.Name)'; Write-Host 'Servicio iniciado.' -ForegroundColor Green"
        }
    }
} catch {
    Escribir-Error $_.Exception.Message
}

# --- 2. IP de red local vs. configuracion ------------------------------------
Escribir-Paso "IP de red local"
try {
    $ipsLocales = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" }).IPAddress

    $propiedades = Join-Path $appAndroid "local.properties"
    $envBackend = Join-Path $backend ".env"
    $ipConfigurada = $null

    if (Test-Path $propiedades) {
        $linea = Get-Content $propiedades | Where-Object { $_ -match "^nexo\.backend\.ip=" } | Select-Object -First 1
        if ($linea) { $ipConfigurada = ($linea -split "=", 2)[1].Trim() }
    }

    if (-not $ipConfigurada) {
        Escribir-Aviso "No se encontro nexo.backend.ip en Nexo_App/local.properties."
    } elseif ($ipsLocales -contains $ipConfigurada) {
        Escribir-Ok "La IP configurada ($ipConfigurada) coincide con una IP local actual."
    } else {
        Escribir-Aviso "La IP configurada en local.properties ($ipConfigurada) NO coincide con ninguna IP local actual ($($ipsLocales -join ', '))."
        Escribir-Aviso "Actualiza nexo.backend.ip en Nexo_App/local.properties y DJANGO_ALLOWED_HOSTS en backend/.env, y reinstala la app con .\gradlew installDebug."
    }

    if ((Test-Path $envBackend) -and $ipConfigurada) {
        $lineaHosts = Get-Content $envBackend | Where-Object { $_ -match "^DJANGO_ALLOWED_HOSTS=" } | Select-Object -First 1
        if ($lineaHosts -and ($lineaHosts -notmatch [regex]::Escape($ipConfigurada))) {
            Escribir-Aviso "DJANGO_ALLOWED_HOSTS en backend/.env no incluye $ipConfigurada. Agregala para que el telefono pueda conectarse."
        }
    }
} catch {
    Escribir-Error $_.Exception.Message
}

# --- 3. Migraciones -----------------------------------------------------------
Escribir-Paso "Migraciones"
try {
    Push-Location $backend
    & ".\venv\Scripts\python.exe" manage.py migrate
    if ($LASTEXITCODE -ne 0) { throw "manage.py migrate termino con codigo $LASTEXITCODE" }
    Escribir-Ok "Migraciones aplicadas."
} catch {
    Escribir-Error $_.Exception.Message
} finally {
    Pop-Location -ErrorAction SilentlyContinue
}

# --- 4. Servidor de desarrollo --------------------------------------------------
Escribir-Paso "Servidor (runserver 0.0.0.0:8000)"
try {
    $enUso = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if ($enUso) {
        Escribir-Aviso "El puerto 8000 ya esta en uso (PID $($enUso.OwningProcess | Select-Object -First 1)). Asumo que el servidor ya esta corriendo."
    } else {
        Start-Process powershell -ArgumentList '-NoExit', '-Command', "cd '$backend'; .\venv\Scripts\Activate.ps1; python manage.py runserver 0.0.0.0:8000"
        Start-Sleep -Seconds 3
        $enUso = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
        if ($enUso) {
            Escribir-Ok "Servidor escuchando en el puerto 8000."
        } else {
            Escribir-Error "El servidor no quedo escuchando en el puerto 8000. Revisa la ventana nueva que se abrio."
        }
    }
} catch {
    Escribir-Error $_.Exception.Message
}

# --- 5. Verificacion ------------------------------------------------------------
Escribir-Paso "Verificacion"
try {
    $respuesta = Invoke-WebRequest -Uri "http://127.0.0.1:8000/admin/" -UseBasicParsing -ErrorAction Stop
    Escribir-Ok "http://127.0.0.1:8000/admin/ responde (codigo $($respuesta.StatusCode))."
} catch {
    Escribir-Error "No se pudo verificar http://127.0.0.1:8000/admin/ : $($_.Exception.Message)"
}

# --- 6. Tunel de ngrok (opcional) -------------------------------------------
if ($Tunel) {
    Escribir-Paso "Tunel de ngrok"
    try {
        $envBackend = Join-Path $backend ".env"
        $dominio = $null
        if (Test-Path $envBackend) {
            $lineaDominio = Get-Content $envBackend | Where-Object { $_ -match "^\s*NGROK_DOMAIN\s*=" } | Select-Object -First 1
            if ($lineaDominio) { $dominio = ($lineaDominio -split "=", 2)[1].Trim().Trim('"').Trim("'") }
        }
        if ($dominio) { $dominio = ($dominio -replace "^https?://", "").TrimEnd("/") }

        $ngrok = Get-Command ngrok -ErrorAction SilentlyContinue
        if (-not $ngrok) {
            # Recien instalado con winget, el PATH de esta ventana puede estar desactualizado:
            # se recarga desde el registro y se busca tambien en la carpeta de paquetes de winget.
            $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
            $ngrok = Get-Command ngrok -ErrorAction SilentlyContinue
            if (-not $ngrok) {
                $exe = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Ngrok.Ngrok*\ngrok.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($exe) { $ngrok = Get-Command $exe.FullName }
            }
        }
        if (-not $dominio) {
            Escribir-Error "No se encontro NGROK_DOMAIN en backend/.env. Agrega NGROK_DOMAIN=tu-dominio.ngrok-free.app."
        } elseif ($dominio -notmatch "^[A-Za-z0-9.-]+$") {
            Escribir-Error "NGROK_DOMAIN en backend/.env no parece un dominio valido."
        } elseif (-not $ngrok) {
            Escribir-Error "No se encontro ngrok. Instalalo con: winget install --id Ngrok.Ngrok -e"
        } elseif (Get-Process ngrok -ErrorAction SilentlyContinue) {
            Escribir-Aviso "ngrok ya esta corriendo. Asumo que el tunel ya esta abierto en https://$dominio"
        } else {
            # ngrok corre en su propia ventana; el registro queda en %TEMP%\nexo-ngrok.log por si falla.
            $logNgrok = Join-Path $env:TEMP "nexo-ngrok.log"
            Remove-Item $logNgrok -ErrorAction SilentlyContinue
            Start-Process -FilePath $ngrok.Source -ArgumentList "http", "--url=https://$dominio", "8000", "--log=`"$logNgrok`"", "--log-level=info"
            Start-Sleep -Seconds 6
            if (-not (Get-Process ngrok -ErrorAction SilentlyContinue)) {
                Escribir-Error "ngrok se cerro al iniciar. Ultimas lineas de $($logNgrok):"
                Get-Content $logNgrok -Tail 5 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "    $_" }
            }
            try {
                $respuesta = Invoke-WebRequest -Uri "https://$dominio/api/cuentas/login/" -Method Post -Body "{}" `
                    -ContentType "application/json" -Headers @{ "ngrok-skip-browser-warning" = "true" } `
                    -UseBasicParsing -ErrorAction Stop
                Escribir-Ok "Tunel activo: https://$dominio (codigo $($respuesta.StatusCode))."
            } catch {
                $codigo = $null
                if ($_.Exception.Response) { $codigo = [int]$_.Exception.Response.StatusCode }
                if ($codigo -eq 400) {
                    Escribir-Ok "Tunel activo: https://$dominio responde la API."
                } else {
                    Escribir-Aviso "No se pudo confirmar el tunel en https://$dominio ($($_.Exception.Message)). Revisa la ventana de ngrok."
                }
            }
            Write-Host "  Para apagarlo: cierra la ventana de ngrok (o Ctrl+C en ella)." -ForegroundColor Cyan
        }
    } catch {
        Escribir-Error $_.Exception.Message
    }
}

Write-Host "`nListo. Si la IP cambio, no olvides reinstalar la app con .\gradlew installDebug." -ForegroundColor Cyan
