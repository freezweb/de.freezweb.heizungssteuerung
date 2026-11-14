param(
    [string]$PortName = "COM6",
    [int[]]$BaudRates = @(1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200),
    [string]$Text = "Codex RS485 LCD Test",
    [int]$DelayMs = 900
)

foreach ($baud in $BaudRates) {
    $serial = [System.IO.Ports.SerialPort]::new($PortName, $baud, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
    $serial.ReadTimeout = 250
    $serial.WriteTimeout = 250
    try {
        $serial.Open()
        $payloads = @(
            [byte[]]([System.Text.Encoding]::ASCII.GetBytes("`f$Text`r`n")),
            [byte[]]([System.Text.Encoding]::ASCII.GetBytes("$Text`r`n")),
            [byte[]](0xFE, 0x01) + [byte[]]([System.Text.Encoding]::ASCII.GetBytes($Text)),
            [byte[]](0x7C, 0x2D) + [byte[]]([System.Text.Encoding]::ASCII.GetBytes($Text))
        )
        $idx = 0
        foreach ($payload in $payloads) {
            $idx++
            $serial.DiscardInBuffer()
            $serial.Write($payload, 0, $payload.Length)
            Write-Output ("sent baud={0} variant={1} bytes={2}" -f $baud, $idx, $payload.Length)
            Start-Sleep -Milliseconds $DelayMs
        }
    } catch {
        Write-Output ("baud={0} failed: {1}" -f $baud, $_.Exception.Message)
    } finally {
        if ($serial.IsOpen) { $serial.Close() }
    }
}
