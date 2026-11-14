[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Probe', 'InstallKey', 'DeployBrauchwasserRegler')]
    [string] $Mode
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$vaultItemId = '377b65a3-51bc-4343-8202-b46b016b87e8'
$plink = 'C:\key\plink.exe'
$pscp = 'C:\key\pscp.exe'
$hostName = '10.1.25.10'
$hostKey = 'ssh-ed25519 255 SHA256:ni2XcV1tR/5P+/Wc46gHxV7/MxM/bKsYXzGYq2Z3iHs'

if (-not ('CodexRevPiCredentialNative' -as [type])) {
    Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class CodexRevPiCredentialNative
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct CREDENTIAL
    {
        public UInt32 Flags; public UInt32 Type; public string TargetName; public string Comment;
        public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;
        public UInt32 CredentialBlobSize; public IntPtr CredentialBlob; public UInt32 Persist;
        public UInt32 AttributeCount; public IntPtr Attributes; public string TargetAlias; public string UserName;
    }
    [DllImport("Advapi32.dll", EntryPoint = "CredReadW", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool CredRead(string target, UInt32 type, UInt32 reservedFlag, out IntPtr credentialPtr);
    [DllImport("Advapi32.dll", SetLastError = true)]
    public static extern void CredFree(IntPtr buffer);
}
'@
}

function Invoke-PuttyWithPasswordPipe {
    param(
        [Parameter(Mandatory)]
        [string] $FilePath,
        [Parameter(Mandatory)]
        [string[]] $Arguments,
        [Parameter(Mandatory)]
        [string] $Password
    )

    $pipeName = 'codex-putty-' + [guid]::NewGuid().ToString('N')
    $pipePath = '\\.\pipe\' + $pipeName
    $pipe = [System.IO.Pipes.NamedPipeServerStream]::new(
        $pipeName,
        [System.IO.Pipes.PipeDirection]::Out,
        1,
        [System.IO.Pipes.PipeTransmissionMode]::Byte,
        [System.IO.Pipes.PipeOptions]::Asynchronous
    )
    $startInfo = [Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $FilePath
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    foreach ($argument in @('-pwfile', $pipePath) + $Arguments) {
        $null = $startInfo.ArgumentList.Add($argument)
    }

    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $startInfo
    try {
        $null = $process.Start()
        $connected = $pipe.WaitForConnectionAsync()
        if (-not $connected.Wait([TimeSpan]::FromSeconds(15))) {
            throw 'PuTTY hat den geschuetzten Kennwortkanal nicht rechtzeitig geoeffnet.'
        }
        $writer = [System.IO.StreamWriter]::new($pipe, [System.Text.UTF8Encoding]::new($false), 1024, $true)
        try {
            $writer.WriteLine($Password)
            $writer.Flush()
        }
        finally {
            $writer.Dispose()
        }
        $pipe.Dispose()

        $stdout = $process.StandardOutput.ReadToEnd()
        $stderr = $process.StandardError.ReadToEnd()
        $process.WaitForExit()
        return [pscustomobject]@{
            ExitCode = $process.ExitCode
            Stdout = $stdout.TrimEnd()
            Stderr = $stderr.TrimEnd()
        }
    }
    finally {
        if (-not $process.HasExited) { $process.Kill() }
        $process.Dispose()
        $pipe.Dispose()
    }
}

$pointer = [IntPtr]::Zero
$masterPassword = $null
$session = $null
$userName = $null
$password = $null
$previousBwPassword = [Environment]::GetEnvironmentVariable('BW_PASSWORD', 'Process')
$mutex = [Threading.Mutex]::new($false, 'AnesdaNordBitwardenCli')
$mutexHeld = $false
try {
    $mutexHeld = $mutex.WaitOne([TimeSpan]::FromMinutes(2))
    if (-not $mutexHeld) { throw 'Bitwarden-CLI ist noch durch einen anderen Lauf belegt.' }
    if (-not [CodexRevPiCredentialNative]::CredRead(
        'Codex-Bitwarden-Freezweb-Master', 1, 0, [ref]$pointer
    )) {
        throw 'Bitwarden-Entsperrgeheimnis fehlt im Windows Credential Manager.'
    }
    $credential = [Runtime.InteropServices.Marshal]::PtrToStructure(
        $pointer, [type][CodexRevPiCredentialNative+CREDENTIAL]
    )
    $masterPassword = [Runtime.InteropServices.Marshal]::PtrToStringUni(
        $credential.CredentialBlob, [int]($credential.CredentialBlobSize / 2)
    )
    [Environment]::SetEnvironmentVariable('BW_PASSWORD', $masterPassword, 'Process')
    $session = ((bw --nointeraction unlock --passwordenv BW_PASSWORD --raw 2>$null | Select-Object -Last 1) -as [string]).Trim()
    if (-not $session) { throw 'Bitwarden konnte nicht entsperrt werden.' }
    bw --nointeraction --session $session sync 2>$null | Out-Null

    $item = bw --nointeraction --session $session get item $vaultItemId 2>$null | ConvertFrom-Json
    $userName = ([string]$item.login.username).Trim()
    $password = [string]$item.login.password
    if (-not $userName -or -not $password) { throw 'RevPi-Zugang ist in Bitwarden unvollstaendig.' }

    $common = @('-batch', '-hostkey', $hostKey)
    if ($Mode -eq 'InstallKey') {
        $sourceKey = 'C:\key\heizungssteuerung\ssh-private'
        $keyText = Get-Content $sourceKey -Raw
        $begin = '-----BEGIN RSA PRIVATE KEY-----'
        $end = '-----END RSA PRIVATE KEY-----'
        $body = $keyText.Replace($begin, '').Replace($end, '').Trim()
        if (-not $body) { throw 'Der Heizungs-Schluessel hat kein lesbares PEM-Format.' }
        $keyTemp = Join-Path $env:TEMP ('codex-heizung-' + [guid]::NewGuid().ToString('N'))
        try {
            $lines = [regex]::Matches($body, '.{1,64}') | ForEach-Object Value
            [IO.File]::WriteAllText(
                $keyTemp,
                $begin + "`n" + ($lines -join "`n") + "`n" + $end + "`n",
                [Text.UTF8Encoding]::new($false)
            )
            icacls $keyTemp /inheritance:r /grant:r ($env:USERNAME + ':(R)') | Out-Null
            $publicKey = (& ssh-keygen -y -f $keyTemp | Out-String).Trim()
        }
        finally {
            Remove-Item -LiteralPath $keyTemp -Force -ErrorAction SilentlyContinue
        }
        if ($LASTEXITCODE -ne 0 -or $publicKey -notmatch '^ssh-') {
            throw 'Der vorhandene Heizungs-Schluessel konnte nicht gelesen werden.'
        }
        $keyBase64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($publicKey))
        $remote = @'
set -eu
umask 077
mkdir -p ~/.ssh
touch ~/.ssh/authorized_keys
key=$(printf '%s' '__KEY_BASE64__' | base64 -d)
grep -qxF "$key" ~/.ssh/authorized_keys || printf '%s\n' "$key" >> ~/.ssh/authorized_keys
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys
grep -cxF "$key" ~/.ssh/authorized_keys
'@.Replace('__KEY_BASE64__', $keyBase64)
        $result = Invoke-PuttyWithPasswordPipe -FilePath $plink -Password $password -Arguments (
            @('-ssh') + $common + @(($userName + '@' + $hostName), $remote)
        )
        if ($result.Stdout) { Write-Output $result.Stdout }
        if ($result.Stderr) { Write-Error $result.Stderr -ErrorAction Continue }
        if ($result.ExitCode -ne 0) { throw 'SSH-Schluessel konnte auf dem RevPi nicht eingetragen werden.' }
        return
    }

    if ($Mode -eq 'Probe') {
        $result = Invoke-PuttyWithPasswordPipe -FilePath $plink -Password $password -Arguments (
            @('-ssh') + $common + @(
                ($userName + '@' + $hostName),
                "hostname; systemctl is-active heizung.service; test -f /opt/heizung/src/heizung/__main__.py; grep -n 'oelbrenner_brauchwasser_hysterese_k' /opt/heizung/src/heizung/__main__.py /opt/heizung/config/settings.yaml 2>/dev/null || true"
            )
        )
        if ($result.Stdout) { Write-Output $result.Stdout }
        if ($result.Stderr) { Write-Error $result.Stderr -ErrorAction Continue }
        if ($result.ExitCode -ne 0) { throw 'RevPi-Pruefung fehlgeschlagen.' }
        return
    }

    $source = Join-Path $root 'src\heizung\__main__.py'
    $target = $userName + '@' + $hostName + ':/tmp/heizung-main.py.new'
    $result = Invoke-PuttyWithPasswordPipe -FilePath $pscp -Password $password -Arguments (
        $common + @($source, $target)
    )
    if ($result.Stdout) { Write-Output $result.Stdout }
    if ($result.Stderr) { Write-Error $result.Stderr -ErrorAction Continue }
    if ($result.ExitCode -ne 0) { throw 'Upload des Brennerreglers fehlgeschlagen.' }

    $remote = @'
set -eu
stamp=$(date +%Y%m%d-%H%M%S)
install -m 0644 /opt/heizung/src/heizung/__main__.py "/opt/heizung/src/heizung/__main__.py.before-pool-$stamp"
install -m 0644 /tmp/heizung-main.py.new /opt/heizung/src/heizung/__main__.py
/opt/heizung/.venv/bin/python -m py_compile /opt/heizung/src/heizung/__main__.py
systemctl restart heizung.service
sleep 3
systemctl is-active heizung.service
journalctl -u heizung.service --since '-10 seconds' --no-pager -n 40
'@
    $result = Invoke-PuttyWithPasswordPipe -FilePath $plink -Password $password -Arguments (
        @('-ssh') + $common + @(($userName + '@' + $hostName), $remote)
    )
    if ($result.Stdout) { Write-Output $result.Stdout }
    if ($result.Stderr) { Write-Error $result.Stderr -ErrorAction Continue }
    if ($result.ExitCode -ne 0) { throw 'Einspielen oder Neustart des Brennerreglers fehlgeschlagen.' }
}
finally {
    $password = $null
    $userName = $null
    $session = $null
    $masterPassword = $null
    [Environment]::SetEnvironmentVariable('BW_PASSWORD', $previousBwPassword, 'Process')
    if ($pointer -ne [IntPtr]::Zero) { [CodexRevPiCredentialNative]::CredFree($pointer) }
    if ($mutexHeld) {
        bw --nointeraction lock 2>$null | Out-Null
        $mutex.ReleaseMutex()
    }
    $mutex.Dispose()
}
