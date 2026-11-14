param(
    [string]$PortName = "COM6",
    [int[]]$BaudRates = @(1200, 2400, 4800, 9600, 19200, 38400),
    [string[]]$Parities = @("None", "Even"),
    [int[]]$UnitIds = @(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 16, 32, 64, 100, 247, 254, 255),
    [int]$DelayMs = 120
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
    return [byte[]]($body + (Get-ModbusCrc $body))
}

function Format-Hex {
    param([byte[]]$Bytes, [int]$Length)
    if ($Length -le 0) { return "<none>" }
    return (($Bytes[0..($Length - 1)] | ForEach-Object { $_.ToString("X2") }) -join " ")
}

$probes = @(
    @{ Name = "fc03_0000_1"; Pdu = [byte[]](0x03, 0x00, 0x00, 0x00, 0x01) },
    @{ Name = "fc04_0000_1"; Pdu = [byte[]](0x04, 0x00, 0x00, 0x00, 0x01) },
    @{ Name = "fc03_0000_4"; Pdu = [byte[]](0x03, 0x00, 0x00, 0x00, 0x04) },
    @{ Name = "fc04_0000_4"; Pdu = [byte[]](0x04, 0x00, 0x00, 0x00, 0x04) },
    @{ Name = "fc03_0100_4"; Pdu = [byte[]](0x03, 0x01, 0x00, 0x00, 0x04) },
    @{ Name = "fc04_0100_4"; Pdu = [byte[]](0x04, 0x01, 0x00, 0x00, 0x04) }
)

foreach ($baud in $BaudRates) {
    foreach ($parityName in $Parities) {
        $parity = [System.IO.Ports.Parity]::$parityName
        Write-Output ("SCAN baud={0} parity={1}" -f $baud, $parityName)
        $serial = [System.IO.Ports.SerialPort]::new($PortName, $baud, $parity, 8, [System.IO.Ports.StopBits]::One)
        $serial.Handshake = [System.IO.Ports.Handshake]::None
        $serial.ReadTimeout = 120
        $serial.WriteTimeout = 120
        try {
            $serial.Open()
            foreach ($unit in $UnitIds) {
                foreach ($probe in $probes) {
                    $frame = New-Frame ([byte]$unit) $probe.Pdu
                    $serial.DiscardInBuffer()
                    $serial.Write($frame, 0, $frame.Length)
                    Start-Sleep -Milliseconds $DelayMs
                    $buffer = New-Object byte[] 256
                    $count = 0
                    while ($serial.BytesToRead -gt 0 -and $count -lt $buffer.Length) {
                        $count += $serial.Read($buffer, $count, [Math]::Min($buffer.Length - $count, $serial.BytesToRead))
                    }
                    if ($count -gt 0) {
                        Write-Output ("  unit={0} {1} RX={2}" -f $unit, $probe.Name, (Format-Hex $buffer $count))
                    }
                }
            }
        } catch {
            Write-Output ("  ERR {0}" -f $_.Exception.Message)
        } finally {
            if ($serial.IsOpen) {
                $serial.Close()
            }
        }
    }
}
