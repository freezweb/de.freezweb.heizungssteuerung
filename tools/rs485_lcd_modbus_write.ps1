param(
    [string]$HostAddress = "10.1.20.197",
    [int]$Port = 26,
    [int[]]$UnitIds = @(1, 2, 3, 4, 5, 10, 16, 32, 64, 100, 247),
    [string]$Line1 = "Codex RS485 LCD",
    [string]$Line2 = "Bewasserung OK",
    [int]$DelayMs = 250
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
    param([byte[]]$Bytes, [int]$Length = -1)
    if ($Length -eq 0) { return "<none>" }
    if ($Length -lt 0) { $Length = $Bytes.Length }
    return (($Bytes[0..($Length - 1)] | ForEach-Object { $_.ToString("X2") }) -join " ")
}

function Get-LineBytes {
    param([string]$Text)
    $padded = ($Text.PadRight(20)).Substring(0, 20)
    return [System.Text.Encoding]::ASCII.GetBytes($padded)
}

function New-WriteLinePdu {
    param([int]$StartRegister, [string]$Text)
    $chars = Get-LineBytes $Text
    $registerCount = 10
    $byteCount = 20
    $pdu = New-Object System.Collections.Generic.List[byte]
    $pdu.Add(0x10)
    $pdu.Add([byte](($StartRegister -shr 8) -band 0xFF))
    $pdu.Add([byte]($StartRegister -band 0xFF))
    $pdu.Add(0x00)
    $pdu.Add([byte]$registerCount)
    $pdu.Add([byte]$byteCount)
    foreach ($b in $chars) {
        $pdu.Add([byte]$b)
    }
    return [byte[]]$pdu.ToArray()
}

foreach ($unit in $UnitIds) {
    foreach ($line in @(
        @{ Start = 0; Text = $Line1 },
        @{ Start = 10; Text = $Line2 }
    )) {
        $frame = New-Frame ([byte]$unit) (New-WriteLinePdu $line.Start $line.Text)
        $client = [System.Net.Sockets.TcpClient]::new()
        $client.ReceiveTimeout = 500
        $client.SendTimeout = 500
        try {
            $client.Connect($HostAddress, $Port)
            $stream = $client.GetStream()
            $stream.Write($frame, 0, $frame.Length)
            Start-Sleep -Milliseconds $DelayMs
            $buffer = New-Object byte[] 128
            $count = 0
            while ($stream.DataAvailable -and $count -lt $buffer.Length) {
                $count += $stream.Read($buffer, $count, $buffer.Length - $count)
            }
            Write-Output ("unit={0} lineReg={1} TX={2} RX={3}" -f $unit, $line.Start, (Format-Hex $frame), (Format-Hex $buffer $count))
        } catch {
            Write-Output ("unit={0} lineReg={1} ERR={2}" -f $unit, $line.Start, $_.Exception.Message)
        } finally {
            $client.Close()
        }
    }
}
