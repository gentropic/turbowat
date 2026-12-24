# Run with a trusted compiler and a stable source tree. Keep Wasm bytes
# out of PowerShell's text pipeline, including on Windows PowerShell 5.1.
param(
    [Parameter(Mandatory, Position=0)][string] $Compiler,
    [Parameter(Mandatory, Position=1)][string] $Destination,
    [switch] $Tw,
    [switch] $TwMake
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$twc = (Get-Item -LiteralPath $Compiler).FullName
$bundle = [IO.Path]::GetTempFileName()
$object = $null
try {
    $object = [IO.Path]::GetTempFileName()
    $stream = [IO.File]::OpenWrite($bundle)
    try {
        $manifest = 'twc.units'
        if ($TwMake) {
            if ($Tw) { throw 'Choose only one driver' }
            $manifest = 'twmake-windows.units'
            $stream.Write([Text.Encoding]::ASCII.GetBytes("MK`n"), 0, 3)
        }
        if ($Tw) {
            $manifest = 'tw.units'
            $stream.Write([Text.Encoding]::ASCII.GetBytes("TW`n"), 0, 3)
        }
        foreach ($line in [IO.File]::ReadAllLines("$PSScriptRoot/$manifest")) {
            $name, $source = $line.Split('=')
            if (!$Tw -and !$TwMake -and $name -eq 'HOST') { $source = 'compiler/backend/win64.tw' }
            & $twc "$root/$source" -o $object
            if ($LASTEXITCODE) { throw "Compilation of $source failed ($LASTEXITCODE)" }
            $label = [Text.Encoding]::ASCII.GetBytes("$name`n")
            $stream.Write($label, 0, $label.Length)
            $wasm = [IO.File]::OpenRead($object)
            try { $wasm.CopyTo($stream) }
            finally { $wasm.Dispose() }
        }
        $stream.Write([Text.Encoding]::ASCII.GetBytes("END`n"), 0, 4)
    }
    finally { $stream.Dispose() }
    & $twc --link $bundle -o $Destination
    if ($LASTEXITCODE) { throw "Compiler link failed ($LASTEXITCODE)" }
}
finally {
    [IO.File]::Delete($bundle)
    if ($object) { [IO.File]::Delete($object) }
}
