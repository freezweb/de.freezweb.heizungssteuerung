param(
    [string]$PortName = "COM6",
    [int[]]$BaudRates = @(1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200),
    [int[]]$UnitIds = @(0, 1, 2, 3, 4, 5, 8, 16, 32, 254, 255),
    [int]$DelayMs = 180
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

function New-Frame {
    param([byte]$Unit, [byte[]]$Pdu)
    $body = [byte[]](@($Unit) + $Pdu)
    $crc = Get-ModbusCrc $body
    return [byte[]]($body + $crc)
}

function Format-ByteHex {
    param([byte[]]$Bytes, [int]$Length = -1)
    if ($Length -eq 0) { return "<none>" }
    if ($Length -lt 0) { $Length = $Bytes.Length }
    return (($Bytes[0..($Length - 1)] | ForEach-Object { $_.ToString("X2") }) -join " ")
}

$probes = @(
    @{ Name = "ReadAddr"; Pdu = [byte[]](0x03, 0x00, 0x00, 0x00, 0x01) },
    @{ Name = "ReadCoils0"; Pdu = [byte[]](0x01, 0x00, 0x00, 0x00, 0x08) },
    @{ Name = "ReadInputs0"; Pdu = [byte[]](0x02, 0x00, 0x00, 0x00, 0x08) },
    @{ Name = "ReadHolding1000"; Pdu = [byte[]](0x03, 0x03, 0xE8, 0x00, 0x01) }
)

foreach ($baud in $BaudRates) {
    Write-Output ("BAUD {0}" -f $baud)
    $serial = [System.IO.Ports.SerialPort]::new($PortName, $baud, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
    $serial.ReadTimeout = 250
    $serial.WriteTimeout = 250
    try {
        $serial.Open()
        foreach ($unit in $UnitIds) {
            foreach ($probe in $probes) {
                $frame = New-Frame ([byte]$unit) $probe.Pdu
                $serial.DiscardInBuffer()
                $serial.Write($frame, 0, $frame.Length)
                Start-Sleep -Milliseconds $DelayMs
                $buffer = New-Object byte[] 128
                $count = 0
                while ($serial.BytesToRead -gt 0 -and $count -lt $buffer.Length) {
                    $count += $serial.Read($buffer, $count, [Math]::Min($buffer.Length - $count, $serial.BytesToRead))
                }
                if ($count -gt 0) {
                    Write-Output ("  unit {0} {1}: TX {2} RX {3}" -f $unit, $probe.Name, (Format-ByteHex $frame), (Format-ByteHex $buffer $count))
                }
            }
        }
    } catch {
        Write-Output ("  open/test failed: " + $_.Exception.Message)
    } finally {
        if ($serial.IsOpen) { $serial.Close() }
    }
}
