[CmdletBinding()]
param(
    [string]$Profile = 'lab3-cluster',
    [switch]$Force
)

# Removes the isolated Lab 3 minikube profile and its Helm releases.
# It never touches Docker Desktop containers unrelated to this profile.

$ErrorActionPreference = 'Stop'
if (-not $Force) {
    throw 'Refusing to delete the Lab 3 cluster without -Force. Example: powershell -ExecutionPolicy Bypass -File scripts/cleanup.ps1 -Force'
}

Write-Host "Deleting minikube profile '$Profile' (Helm releases, volumes and images inside the profile only)..."
minikube delete -p $Profile
if ($LASTEXITCODE -ne 0) { throw "minikube delete failed ($LASTEXITCODE)" }
Write-Host 'Lab 3 cluster deleted. The host Docker images tagged lab3/* and Helm repo cache remain; remove them separately if desired.'
