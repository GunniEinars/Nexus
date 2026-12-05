# NEXUS capability broker client for agents (D76). Usage from the agent's PowerShell shell:
#   & "<path>\broker.ps1" <verb> [key=value ...]
# The pipe comes from ADCC_BROKER_PIPE. PowerShell (a normal system executable) stays inside the run's job, which the
# broker requires; a Store-Python client started from a shell does not (finding N6), so agents use this client.
param([Parameter(Mandatory = $true, Position = 0)][string]$Verb,
      [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)
$ErrorActionPreference = 'Stop'
$pipe = $env:ADCC_BROKER_PIPE
if (-not $pipe) { Write-Error 'ADCC_BROKER_PIPE is not set'; exit 2 }
$a = @{}
foreach ($kv in $Rest) {
    $i = $kv.IndexOf('=')
    if ($i -lt 1) { Write-Error "argument '$kv' is not key=value"; exit 2 }
    $a[$kv.Substring(0, $i)] = $kv.Substring($i + 1)
}
$name = $pipe -replace '^\\\\\.\\pipe\\', ''
$c = New-Object System.IO.Pipes.NamedPipeClientStream('.', $name, [System.IO.Pipes.PipeDirection]::InOut)
$c.Connect(10000)
$body = [System.Text.Encoding]::UTF8.GetBytes((@{ verb = $Verb; args = $a } | ConvertTo-Json -Compress))
$c.Write([BitConverter]::GetBytes([uint32]$body.Length), 0, 4)
$c.Write($body, 0, $body.Length)
$c.Flush()
function Read-Exact([int]$n) {
    $buf = New-Object byte[] $n; $got = 0
    while ($got -lt $n) { $r = $c.Read($buf, $got, $n - $got); if ($r -le 0) { break }; $got += $r }
    return ,$buf
}
$len = [BitConverter]::ToUInt32((Read-Exact 4), 0)
$out = [System.Text.Encoding]::UTF8.GetString((Read-Exact ([int]$len)))
$c.Close()
$out
