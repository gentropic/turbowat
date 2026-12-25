# Assemble the multicall source in the same order as the cross-builder.
param([Parameter(Mandatory, Position=0)][string] $Destination, [switch] $Linked)
$ErrorActionPreference = 'Stop'
$src = Join-Path (Split-Path -Parent $PSScriptRoot) 'src'
$prefix = if ($Linked) {
    'memory 1 1 frames area32 auto'
    [IO.File]::ReadAllText("$src/libwat/stdio-imports.tw")
} else {
    [IO.File]::ReadAllText("$src/libwat/stdio.tw")
}
$parts = @($prefix) + @(foreach ($name in [IO.File]::ReadAllLines("$src/twbox/sources.txt")) {
    [IO.File]::ReadAllText("$src/$name.tw")
})
[IO.File]::WriteAllText($Destination, ($parts -join "`n") + "`n", [Text.UTF8Encoding]::new($false))
