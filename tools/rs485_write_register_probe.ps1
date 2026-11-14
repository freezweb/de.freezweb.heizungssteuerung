param(
    [byte]$UnitId = 1,
    [int]$Address = 1,
    [int]$Value = 1,
    [string]$HostAddress = "10.1.20.197",
    [int]$Port = 26
)

function Get-ModbusCrc {
    param([byte[]]$Data)
    [int]$crc = 0xFFFF
    foreach ($b in $Data) {
        $crc = $crc -bxor [int]$b
        for ($i = 0; $i -lt 8; $i++) {
            if (($crc -band 1) -ne 0) {
                $crc = ($crc -shr 1) -bxor 0xA001
            } else {
                $crc = $crc -shr 1
            }
        }
    }
    return [byte[]](($crc -band 0xFF), (($crc -shr 8) -band 0xFF))
}

function Format-ByteHex {
    param([byte[]]$Bytes, [int]$Length)
    if ($Length -le 0) { return "<no response>" }
    return (($Bytes[0..($Length - 1)] | ForEach-Object { $_.ToString("X2") }) -join " ")
}

$body = [byte[]](
    $UnitId,
    0x06,
    (($Address -shr 8) -band 0xFF),
    ($Address -band 0xFF),
    (($Value -shr 8) -band 0xFF),
    ($Value -band 0xFF)
)
$crc = Get-ModbusCrc $body
$frame = [byte[]]($body + $crc)

$client = [System.Net.Sockets.TcpClient]::new()
$client.ReceiveTimeout = 800
$client.SendTimeout = 800
$client.Connect($HostAddress, $Port)
$stream = $client.GetStream()
$stream.Write($frame, 0, $frame.Length)
Start-Sleep -Milliseconds 350

$buffer = New-Object byte[] 128
$count = 0
while ($stream.DataAvailable -and $count -lt $buffer.Length) {
    $count += $stream.Read($buffer, $count, $buffer.Length - $count)
}

Write-Output ("WRITE unit={0} addr={1} value={2}" -f $UnitId, $Address, $Value)
Write-Output ("TX: " + (Format-ByteHex $frame $frame.Length))
Write-Output ("RX: " + (Format-ByteHex $buffer $count))
$client.Close()
