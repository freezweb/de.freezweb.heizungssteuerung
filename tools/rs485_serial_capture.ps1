param(
    [string]$PortName = "COM6",
    [int]$BaudRate = 9600,
    [int]$Seconds = 8
)

function Format-ByteHex {
    param([byte[]]$Bytes, [int]$Length)
    if ($Length -le 0) { return "<none>" }
    return (($Bytes[0..($Length - 1)] | ForEach-Object { $_.ToString("X2") }) -join " ")
}

$serial = [System.IO.Ports.SerialPort]::new($PortName, $BaudRate, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
$serial.ReadTimeout = 200
$serial.Open()
$serial.DiscardInBuffer()
$deadline = (Get-Date).AddSeconds($Seconds)
$buffer = New-Object byte[] 256
$count = 0
while ((Get-Date) -lt $deadline) {
    while ($serial.BytesToRead -gt 0 -and $count -lt $buffer.Length) {
        $count += $serial.Read($buffer, $count, [Math]::Min($buffer.Length - $count, $serial.BytesToRead))
    }
    Start-Sleep -Milliseconds 50
}
Write-Output ("PORT: {0} {1} 8N1, {2}s" -f $PortName, $BaudRate, $Seconds)
Write-Output ("RX: " + (Format-ByteHex $buffer $count))
$serial.Close()
