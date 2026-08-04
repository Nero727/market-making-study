# Launches a dedicated Codex CLI window for the Fable research session,
# working in the separate Git worktree so it never shares a checkout with
# the review copy or another agent.
#
# Usage:  powershell -ExecutionPolicy Bypass -File .\scripts\Start-Fable.ps1
# Resume: run `codex resume --last` inside the worktree instead.

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$worktree = Join-Path (Split-Path -Parent $repoRoot) 'Quant_Market_Making_Study_Fable'

if (-not (Test-Path $worktree)) {
    Write-Error ("Fable worktree not found at '$worktree'. Create it from the main checkout with:`n" +
        "  git worktree add ..\Quant_Market_Making_Study_Fable fable/phase-1-market-factsheet")
}

Write-Host "Starting Fable session in $worktree"
Write-Host "Inside the session: use /rename Fable, and set the objective from FABLE_GOAL.md via /goal."

Start-Process -FilePath 'codex' -WorkingDirectory $worktree
