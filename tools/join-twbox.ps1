# Assemble the multicall source in the same order as the cross-builder.
param([Parameter(Mandatory, Position=0)][string] $Destination)
$ErrorActionPreference = 'Stop'
$src = Join-Path (Split-Path -Parent $PSScriptRoot) 'src'
$parts = @('frames area32 auto') + @(foreach ($name in [IO.File]::ReadAllLines("$src/twbox/sources.txt")) {
    [IO.File]::ReadAllText("$src/$name.tw")
})
[IO.File]::WriteAllText($Destination, ($parts -join "`n") + "`n", [Text.UTF8Encoding]::new($false))
