param(
    [string]$PortName = "COM6",
    [int]$BaudRate = 9600,
    [string]$HostAddress = "10.1.20.197",
    [int]$TcpPort = 26,
    [string]$Hex = "01 05 00 00 FF 00 8C 3A",
    [int]$DelayMs = 500
)

function Convert-HexToBytes {
    param([string]$Value)
    return [byte[]]($Value -split "\s+" | Where-Object { $_ } | ForEach-Object {
        [Convert]::ToByte($_, 16)
    })
}

function Format-ByteHex {
    param([byte[]]$Bytes, [int]$Length)
    if ($Length -le 0) { return "<none>" }
    return (($Bytes[0..($Length - 1)] | ForEach-Object { $_.ToString("X2") }) -join " ")
}

$serial = [System.IO.Ports.SerialPort]::new($PortName, $BaudRate, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
$serial.ReadTimeout = 800
$serial.Open()
$serial.DiscardInBuffer()

$bytes = Convert-HexToBytes $Hex
$client = [System.Net.Sockets.TcpClient]::new($HostAddress, $TcpPort)
$stream = $client.GetStream()
$stream.Write($bytes, 0, $bytes.Length)
Start-Sleep -Milliseconds $DelayMs

$buffer = New-Object byte[] 256
$count = 0
while ($serial.BytesToRead -gt 0 -and $count -lt $buffer.Length) {
    $count += $serial.Read($buffer, $count, [Math]::Min($buffer.Length - $count, $serial.BytesToRead))
}

Write-Output ("TCP TX: " + (Format-ByteHex $bytes $bytes.Length))
Write-Output ("COM RX: " + (Format-ByteHex $buffer $count))
$client.Close()
$serial.Close()
