# Starts Mistral 5 Nano with Strata on the Windows PC with two RTX 5060 Ti.
#   .\pc\start.ps1            both cards
#   .\pc\start.ps1 -Single    GPU 0 alone, for comparison
# Everything else is passed on to "strata launch", for example:
#   .\pc\start.ps1 --set vram-gib=13.5
param(
    [switch]$Single,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Extra
)

if (-not (Get-Command strata -ErrorAction SilentlyContinue)) {
    Write-Error 'strata was not found. Install it as described in pc/README.md and open a new window.'
    exit 1
}

$launch = @(
    'launch', '--family', 'nemochonk', '--model', 'compact', '--context', '128k', '--vision', 'off',
    '--access', 'tailscale', '--port', '8080', '--no-tui', '--yes', '--restart'
)
if ($Single) {
    $launch += '--gpu', '0'
} else {
    # Strata lists "main" last, but this engine computes on the first card. GPU 0 has the
    # faster slot, so it must come first and is named "helper" here.
    # Strata does not turn on the shared expert pool by itself when the model needs RAM as well.
    $launch += '--gpu-roles', '0=helper,1=main', '--set', 'peer-device=1', '--set', 'peer-pool=on'
}

& strata @launch @Extra
exit $LASTEXITCODE
