param(
    [string]$PortName = "COM6",
    [int]$BaudRate = 9600,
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
$serial = [System.IO.Ports.SerialPort]::new($PortName, $BaudRate, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
$serial.ReadTimeout = 800
$serial.WriteTimeout = 800
$serial.Open()
$serial.DiscardInBuffer()
$serial.DiscardOutBuffer()
$serial.Write($bytes, 0, $bytes.Length)
Start-Sleep -Milliseconds $DelayMs

$buffer = New-Object byte[] 128
$count = 0
while ($serial.BytesToRead -gt 0 -and $count -lt $buffer.Length) {
    $count += $serial.Read($buffer, $count, [Math]::Min($buffer.Length - $count, $serial.BytesToRead))
}

Write-Output ("PORT: {0} {1} 8N1" -f $PortName, $BaudRate)
Write-Output ("TX: " + (($bytes | ForEach-Object { $_.ToString("X2") }) -join " "))
Write-Output ("RX: " + (Convert-BytesToHex $buffer $count))
$serial.Close()
