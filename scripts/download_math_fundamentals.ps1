[CmdletBinding()]
param(
    [string]$Destination
)

$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($Destination)) {
    $Destination = Join-Path $PSScriptRoot '..\00_Math_Fundamentals'
}

$destinationPath = [System.IO.Path]::GetFullPath($Destination)
New-Item -ItemType Directory -Path $destinationPath -Force | Out-Null

$files = @(
    @{
        Name = '01_Etheridge_Elementary_Probability.pdf'
        Url  = 'https://www.stats.ox.ac.uk/~etheridg/finmath/2yprobn.pdf'
    },
    @{
        Name = '02_Grinstead_Snell_Introduction_to_Probability.pdf'
        Url  = 'https://chance.dartmouth.edu/teaching_aids/books_articles/probability_book/chapters1-12.pdf'
    },
    @{
        Name = '03_MIT_6.041SC_Poisson_Process_I.pdf'
        Url  = 'https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/9135c378ced3fd5f2709ab80d7d67818_MIT6_041SCF13_L14.pdf'
    },
    @{
        Name = '04_MIT_6.041SC_Poisson_Process_II.pdf'
        Url  = 'https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/92100e282f5ebf4991bb732cdf9d6902_MIT6_041SCF13_L15.pdf'
    },
    @{
        Name = '05_MIT_6.041SC_Markov_Chains_I.pdf'
        Url  = 'https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/290daad9889bbffb3b9c1c29f5028f98_MIT6_041SCF13_L16.pdf'
    },
    @{
        Name = '06_MIT_6.041SC_Markov_Chains_II.pdf'
        Url  = 'https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/0c0f13321d15596341420d11ce07fcc7_MIT6_041SCF13_L17.pdf'
    },
    @{
        Name = '07_MIT_6.041SC_Markov_Chains_III.pdf'
        Url  = 'https://www.ocw.mit.edu/courses/6-041sc-probabilistic-systems-analysis-and-applied-probability-fall-2013/3dd39ef98a1da35dbe78dfbd702a4748_MIT6_041SCF13_L18.pdf'
    },
    @{
        Name = '08_Etheridge_Brownian_Motion.pdf'
        Url  = 'https://www.stats.ox.ac.uk/~etheridg/finmath/finan45.pdf'
    },
    @{
        Name = '09_Etheridge_Martingales_and_Ito.pdf'
        Url  = 'https://www.stats.ox.ac.uk/~etheridg/finmath/finan67.pdf'
    },
    @{
        Name = '10_Etheridge_Problem_Sheets.pdf'
        Url  = 'https://www.stats.ox.ac.uk/~etheridg/finmath/finanq.pdf'
    }
)

function Test-PdfSignature {
    param([Parameter(Mandatory)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $false
    }

    $stream = [System.IO.File]::OpenRead($Path)
    try {
        if ($stream.Length -lt 5) {
            return $false
        }

        $bytes = New-Object byte[] 5
        [void]$stream.Read($bytes, 0, 5)
        return ([System.Text.Encoding]::ASCII.GetString($bytes) -eq '%PDF-')
    }
    finally {
        $stream.Dispose()
    }
}

foreach ($file in $files) {
    $outputPath = Join-Path $destinationPath $file.Name

    if (Test-PdfSignature -Path $outputPath) {
        Write-Host "Already present: $($file.Name)"
        continue
    }

    $temporaryPath = "$outputPath.download"
    if (Test-Path -LiteralPath $temporaryPath) {
        Remove-Item -LiteralPath $temporaryPath -Force
    }

    Write-Host "Downloading: $($file.Name)"
    Invoke-WebRequest -Uri $file.Url -OutFile $temporaryPath -UseBasicParsing

    if (-not (Test-PdfSignature -Path $temporaryPath)) {
        Remove-Item -LiteralPath $temporaryPath -Force
        throw "Downloaded file is not a valid PDF: $($file.Name)"
    }

    Move-Item -LiteralPath $temporaryPath -Destination $outputPath -Force
}

Write-Host "Math fundamentals PDFs are available in: $destinationPath"
