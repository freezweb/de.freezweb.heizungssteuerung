param(
  [string]$HostName = "10.1.20.197",
  [int]$Port = 26,
  [byte]$UnitId = 1,
  [byte]$Function = 6,
  [UInt16]$Address = 1,
  [UInt16]$Value = 1,
  [int]$TimeoutMs = 1000
)

function Format-HexBytes([byte[]]$bytes) {
  if (-not $bytes -or $bytes.Length -eq 0) { return "<none>" }
  return (($bytes | ForEach-Object { $_.ToString("X2") }) -join " ")
}

$client = [System.Net.Sockets.TcpClient]::new()
$client.ReceiveTimeout = $TimeoutMs
$client.SendTimeout = $TimeoutMs
$client.Connect($HostName, $Port)
$stream = $client.GetStream()

$transactionId = Get-Random -Minimum 1 -Maximum 65535
$pdu = [byte[]]@(
  $Function,
  [byte](($Address -shr 8) -band 0xff), [byte]($Address -band 0xff),
  [byte](($Value -shr 8) -band 0xff), [byte]($Value -band 0xff)
)
$length = [UInt16](1 + $pdu.Length)
$frame = [byte[]]@(
  [byte](($transactionId -shr 8) -band 0xff), [byte]($transactionId -band 0xff),
  0, 0,
  [byte](($length -shr 8) -band 0xff), [byte]($length -band 0xff),
  $UnitId
) + $pdu

$stream.Write($frame, 0, $frame.Length)
Start-Sleep -Milliseconds 120

$buf = New-Object byte[] 256
$rx = @()
try {
  while ($stream.DataAvailable -or $rx.Count -eq 0) {
    $n = $stream.Read($buf, 0, $buf.Length)
    if ($n -le 0) { break }
    $rx += $buf[0..($n - 1)]
    Start-Sleep -Milliseconds 50
    if (-not $stream.DataAvailable) { break }
  }
} catch {
}

$client.Close()
"TX: $(Format-HexBytes $frame)"
"RX: $(Format-HexBytes ([byte[]]$rx))"
