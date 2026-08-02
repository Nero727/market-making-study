[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$repositoryRoot = Split-Path -Parent $PSScriptRoot

$papers = @(
    @{
        Url = 'https://web.stanford.edu/~milgrom/publishedarticles/Bid%20Ask%20and%20Transaction%20Prices.pdf'
        RelativePath = '02_Microstructure\02_Glosten_Milgrom_1985_Bid_Ask_and_Transaction_Prices.pdf'
    },
    @{
        Url = 'https://people.orie.cornell.edu/sfs33/LimitOrderBook.pdf'
        RelativePath = '03_Market_Making\05_Avellaneda_Stoikov_2008_High_Frequency_Trading_in_a_LOB.pdf'
    },
    @{
        Url = 'https://arxiv.org/pdf/1105.3115'
        RelativePath = '03_Market_Making\06_Gueant_Lehalle_Fernandez_Tapia_2011_Dealing_with_Inventory_Risk.pdf'
    },
    @{
        Url = 'https://arxiv.org/pdf/1011.6402'
        RelativePath = '04_Empirical_LOB\07_Cont_Kukanov_Stoikov_2014_Price_Impact_of_Order_Book_Events.pdf'
    },
    @{
        Url = 'https://arxiv.org/pdf/1312.0563'
        RelativePath = '04_Empirical_LOB\08_Huang_Lehalle_Rosenbaum_2015_Queue_Reactive_Model.pdf'
    },
    @{
        Url = 'https://arxiv.org/pdf/2607.17991'
        RelativePath = '05_Prediction_Markets\10_Feil_Nendel_2026_Optimal_Market_Making_in_Prediction_Markets.pdf'
    },
    @{
        Url = 'https://www.stanford.edu/~boyd/cvxbook/bv_cvxbook.pdf'
        RelativePath = '06_Mathematics\11_Boyd_Vandenberghe_Convex_Optimization.pdf'
    }
)

foreach ($paper in $papers) {
    $destination = Join-Path $repositoryRoot $paper.RelativePath
    $destinationDirectory = Split-Path -Parent $destination

    if ((Test-Path -LiteralPath $destination) -and -not $Force) {
        Write-Host "Already present: $($paper.RelativePath)"
        continue
    }

    New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
    $temporaryFile = Join-Path $destinationDirectory ([System.IO.Path]::GetRandomFileName())

    try {
        Write-Host "Downloading: $($paper.RelativePath)"
        Invoke-WebRequest -Uri $paper.Url -OutFile $temporaryFile -UseBasicParsing -Headers @{
            'User-Agent' = 'quant-market-making-study/1.0 (personal research)'
        }

        $stream = [System.IO.File]::OpenRead($temporaryFile)
        try {
            $signatureBytes = New-Object byte[] 5
            [void]$stream.Read($signatureBytes, 0, 5)
            $signature = [System.Text.Encoding]::ASCII.GetString($signatureBytes)
        }
        finally {
            $stream.Dispose()
        }

        if ($signature -ne '%PDF-') {
            throw "The downloaded response is not a PDF."
        }

        Move-Item -LiteralPath $temporaryFile -Destination $destination -Force
    }
    finally {
        if (Test-Path -LiteralPath $temporaryFile) {
            Remove-Item -LiteralPath $temporaryFile -Force
        }
    }
}

Write-Host 'Openly hosted paper download complete.'
