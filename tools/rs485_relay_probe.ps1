param(
    [string]$HostAddress = "10.1.20.197",
    [int]$Port = 26,
    [string]$Hex,
    [int]$DelayMs = 300
)

function Convert-HexToBytes {
    param([string]$Value)
    return [byte[]]($Value -split "\s+" | Where-Object { $_ } | ForEach-Object {
        [Convert]::ToByte($_, 16)
    })
}

function Convert-BytesToHex {
    param([byte[]]$Bytes, [int]$Length)
    if ($Length -le 0) {
        return "<no response>"
    }
    return (($Bytes[0..($Length - 1)] | ForEach-Object { $_.ToString("X2") }) -join " ")
}

if (-not $Hex) {
    throw "Hex is required, for example: -Hex 'FF 01 00 00 00 08 28 12'"
}

$bytes = Convert-HexToBytes $Hex
$client = [System.Net.Sockets.TcpClient]::new()
$client.ReceiveTimeout = 800
$client.SendTimeout = 800
$client.Connect($HostAddress, $Port)
$stream = $client.GetStream()
$stream.Write($bytes, 0, $bytes.Length)
Start-Sleep -Milliseconds $DelayMs

$buffer = New-Object byte[] 128
$count = 0
while ($stream.DataAvailable -and $count -lt $buffer.Length) {
    $count += $stream.Read($buffer, $count, $buffer.Length - $count)
}

Write-Output ("TX: " + (($bytes | ForEach-Object { $_.ToString("X2") }) -join " "))
Write-Output ("RX: " + (Convert-BytesToHex $buffer $count))
$client.Close()
