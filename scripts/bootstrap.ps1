[CmdletBinding()]
param(
    [string]$Profile = 'lab3-cluster',
    [switch]$SkipImages,
    [switch]$SkipStart
)

# Idempotent, from-scratch install for the NT548 Lab 3 platform.
# It intentionally does NOT handle Slack/SMTP credentials: run
# scripts/configure-alerting.ps1 separately (interactive or via LAB3_* env vars).
# Tested on Windows PowerShell 5.1 + Docker Desktop + minikube v1.39.

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot

function Assert-LastExit([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "Step failed ($LASTEXITCODE): $Step" }
}

foreach ($tool in @('docker', 'kubectl', 'helm', 'minikube', 'python')) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "Required tool not found on PATH: $tool"
    }
}

Write-Host '[1/7] Helm repositories and minikube cluster'
helm repo add cilium https://helm.cilium.io/ --force-update | Out-Host
Assert-LastExit 'helm repo add cilium'
helm repo add jetstack https://charts.jetstack.io --force-update | Out-Host
Assert-LastExit 'helm repo add jetstack'
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update | Out-Host
Assert-LastExit 'helm repo add prometheus-community'
helm repo update | Out-Host
Assert-LastExit 'helm repo update'

if (-not $SkipStart) {
    minikube status -p $Profile | Out-Host
    if ($LASTEXITCODE -ne 0) {
        minikube start -p $Profile --driver=docker --nodes=1 --cpus=4 --memory=5120mb `
            --disk-size=30000mb --kubernetes-version=v1.37.0 --container-runtime=docker `
            --cni=false --wait=all | Out-Host
        Assert-LastExit 'minikube start'
    }
    kubectl config use-context $Profile | Out-Host
    Assert-LastExit 'kubectl config use-context'
}

Write-Host '[2/7] Cilium CNI + Ingress controller (kube-proxy replacement enabled)'
# The k8sServiceHost value in platform/cilium-values.yaml is specific to the
# Docker-driver lab3-cluster node (usually 192.168.49.2). Update it if the
# minikube node has a different InternalIP (`minikube ip -p lab3-cluster`).
helm upgrade --install cilium cilium/cilium --version 1.20.6 --namespace kube-system `
    -f platform/cilium-values.yaml --wait --timeout 15m | Out-Host
Assert-LastExit 'helm cilium'
kubectl -n kube-system rollout status daemonset/cilium --timeout=300s | Out-Host
Assert-LastExit 'cilium rollout'

Write-Host '[3/7] cert-manager and self-signed ClusterIssuer'
helm upgrade --install cert-manager jetstack/cert-manager --version v1.22.0 `
    --namespace cert-manager --create-namespace -f platform/cert-manager-values.yaml `
    --wait --timeout 10m | Out-Host
Assert-LastExit 'helm cert-manager'
kubectl apply -f platform/cluster-issuer.yaml | Out-Host
Assert-LastExit 'apply ClusterIssuer'
kubectl wait --for=condition=Ready clusterissuer/lab3-selfsigned --timeout=90s | Out-Host
Assert-LastExit 'wait ClusterIssuer'

Write-Host '[4/7] Namespaces and secrets (values stay in the cluster, never in git)'
@'
apiVersion: v1
kind: Namespace
metadata:
  name: lab3-app
---
apiVersion: v1
kind: Namespace
metadata:
  name: monitoring
'@ | kubectl apply -f - | Out-Host
Assert-LastExit 'apply namespaces'

$grafanaExists = kubectl -n monitoring get secret lab3-grafana-admin --ignore-not-found -o name
if ([string]::IsNullOrWhiteSpace($grafanaExists)) {
    $adminPass = ([guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))
    @"
apiVersion: v1
kind: Secret
metadata:
  name: lab3-grafana-admin
  namespace: monitoring
  labels:
    app.kubernetes.io/part-of: nt548-lab3
type: Opaque
stringData:
  admin-user: admin
  admin-password: $adminPass
"@ | kubectl apply -f - | Out-Host
    Assert-LastExit 'create grafana admin secret'
    Write-Host 'Generated random Grafana admin password in Secret monitoring/lab3-grafana-admin (not printed).'
}

$alertmanagerExists = kubectl -n monitoring get secret lab3-alertmanager-config --ignore-not-found -o name
if ([string]::IsNullOrWhiteSpace($alertmanagerExists)) {
    # A valid no-op configuration so Alertmanager can start before the operator
    # supplies the real Slack/SMTP credentials with configure-alerting.ps1.
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('lab3-alertmanager-placeholder-{0}.yaml' -f ([guid]::NewGuid().ToString('N')))
    Copy-Item -LiteralPath 'monitoring/alertmanager/placeholder-config.yaml' -Destination $tmp
    try {
        kubectl -n monitoring create secret generic lab3-alertmanager-config `
            --from-file="alertmanager.yaml=$tmp" --dry-run=client -o yaml |
            kubectl apply -f - | Out-Host
        Assert-LastExit 'create placeholder Alertmanager secret'
    } finally {
        Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
    }
}

Write-Host '[5/7] kube-prometheus-stack 96.7.0 (Prometheus/Alertmanager/Grafana)'
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack `
    --version 96.7.0 --namespace monitoring -f monitoring/kube-prometheus-stack-values.yaml `
    --wait --timeout 15m | Out-Host
Assert-LastExit 'helm kube-prometheus-stack'

Write-Host '[6/7] App images + manifests, ServiceMonitor, rules, dashboards, TLS Ingress'
if (-not $SkipImages) {
    docker build -t lab3/catalog-service:1.0.0 -f apps/services/catalog-service/Dockerfile apps | Out-Host
    Assert-LastExit 'docker build catalog-service'
    docker build -t lab3/orders-service:1.0.0 -f apps/services/orders-service/Dockerfile apps | Out-Host
    Assert-LastExit 'docker build orders-service'
    docker build -t lab3/api-gateway:1.0.0 -f apps/services/api-gateway/Dockerfile apps | Out-Host
    Assert-LastExit 'docker build api-gateway'
    foreach ($image in @('lab3/catalog-service:1.0.0', 'lab3/orders-service:1.0.0', 'lab3/api-gateway:1.0.0')) {
        minikube -p $Profile image load $image | Out-Host
        Assert-LastExit "minikube image load $image"
    }
}

kubectl apply -k apps/manifests | Out-Host
Assert-LastExit 'apply apps kustomization'
kubectl apply -f monitoring/servicemonitor-app.yaml | Out-Host
Assert-LastExit 'apply ServiceMonitor'
kubectl apply -f monitoring/prometheus-rules.yaml | Out-Host
Assert-LastExit 'apply PrometheusRule'
kubectl apply -f monitoring/dashboards-configmaps.yaml | Out-Host
Assert-LastExit 'apply dashboard ConfigMaps'
kubectl apply -f platform/ingress | Out-Host
Assert-LastExit 'apply Ingress manifests'
kubectl -n lab3-app rollout status deployment/api-gateway --timeout=180s | Out-Host
Assert-LastExit 'rollout api-gateway'
kubectl -n lab3-app rollout status deployment/catalog-service --timeout=180s | Out-Host
Assert-LastExit 'rollout catalog-service'
kubectl -n lab3-app rollout status deployment/orders-service --timeout=180s | Out-Host
Assert-LastExit 'rollout orders-service'

Write-Host '[7/7] Done. Next steps:'
Write-Host '  1) powershell -ExecutionPolicy Bypass -File scripts/configure-alerting.ps1'
Write-Host '     (it prompts for Slack webhook and SMTP credentials; values stay in a Secret)'
Write-Host '  2) powershell -ExecutionPolicy Bypass -File scripts/verify.ps1'
Write-Host '  3) minikube -p lab3-cluster service cilium-ingress -n kube-system --url'
Write-Host '     maps localhost tunnel ports to HTTP/HTTPS for the three lab3.test hosts; see README.'
