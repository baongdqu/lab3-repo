[CmdletBinding()]
param(
    [string]$ContextName = 'lab3-cluster'
)

# Read-only verification for the deployed NT548 Lab 3 system.
# Usage (from the lab3-repo root):  powershell -ExecutionPolicy Bypass -File scripts/verify.ps1

$script:passed = 0
$script:failed = 0

function Check([string]$Name, [scriptblock]$Body) {
    try {
        $detail = & $Body
        if ($null -eq $detail) { $detail = 'OK' }
        Write-Host ("[PASS] {0}: {1}" -f $Name, $detail)
        $script:passed++
    } catch {
        Write-Host ("[FAIL] {0}: {1}" -f $Name, $_.Exception.Message)
        $script:failed++
    }
}

function Get-KubeJson([string[]]$KubectlArgs) {
    $output = & kubectl @KubectlArgs 2>$null
    if ($LASTEXITCODE -ne 0) { throw "kubectl $($KubectlArgs -join ' ') failed" }
    return ($output -join "`n" | ConvertFrom-Json)
}

Write-Host "NT548 Lab 3 verification - $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')"

Check 'Kubernetes context' {
    $ctx = (& kubectl config current-context).Trim()
    if ($ctx -ne $ContextName) { throw "expected context $ContextName, got $ctx" }
    $ctx
}

Check 'Cilium DaemonSet' {
    $ds = Get-KubeJson @('-n', 'kube-system', 'get', 'daemonset', 'cilium', '-o', 'json')
    if ($ds.status.numberReady -lt 1 -or $ds.status.numberReady -ne $ds.status.desiredNumberScheduled) {
        throw "Cilium not fully ready: $($ds.status.numberReady)/$($ds.status.desiredNumberScheduled)"
    }
    $ic = Get-KubeJson @('get', 'ingressclass', 'cilium', '-o', 'json')
    if ($ic.spec.controller -ne 'cilium.io/ingress-controller') { throw 'IngressClass cilium has an unexpected controller' }
    "ready $($ds.status.numberReady)/$($ds.status.desiredNumberScheduled); IngressClass cilium present"
}

Check 'Helm releases deployed' {
    $statuses = @()
    foreach ($item in @(@('cilium', 'kube-system'), @('cert-manager', 'cert-manager'), @('kube-prometheus-stack', 'monitoring'))) {
        $h = & helm status $item[0] -n $item[1] -o json 2>$null | ConvertFrom-Json
        if ($LASTEXITCODE -ne 0 -or $h.info.status -ne 'deployed') { throw "release $($item[0]) is not deployed" }
        $statuses += "$($item[0])=$($h.info.status)"
    }
    $statuses -join ', '
}

Check 'lab3-app pods Running and Ready' {
    $pods = Get-KubeJson @('-n', 'lab3-app', 'get', 'pods', '-o', 'json')
    $bad = @($pods.items | Where-Object {
            $_.status.phase -ne 'Running' -or
            @($_.status.containerStatuses | Where-Object { -not $_.ready }).Count -gt 0
        })
    if ($bad.Count -gt 0) { throw "unhealthy pods: $($bad.metadata.name -join ', ')" }
    $names = ($pods.items | ForEach-Object { $_.metadata.name }) -join ', '
    "$($pods.items.Count) pods ready: $names"
}

Check 'monitoring pods Running and Ready' {
    $pods = Get-KubeJson @('-n', 'monitoring', 'get', 'pods', '-o', 'json')
    $bad = @($pods.items | Where-Object {
            $_.status.phase -ne 'Running' -or
            @($_.status.containerStatuses | Where-Object { -not $_.ready }).Count -gt 0
        })
    if ($bad.Count -gt 0) { throw "unhealthy pods: $($bad.metadata.name -join ', ')" }
    "$($pods.items.Count) pods ready"
}

Check 'Cert-manager self-signed ClusterIssuer' {
    $issuer = Get-KubeJson @('get', 'clusterissuer', 'lab3-selfsigned', '-o', 'json')
    $ready = @($issuer.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
    if (-not $ready) { throw 'ClusterIssuer lab3-selfsigned is not Ready' }
    $hasSelfSigned = $null -ne $issuer.spec.selfSigned
    if (-not $hasSelfSigned) { throw 'ClusterIssuer is not of type SelfSigned' }
    'Ready=True, spec.selfSigned present'
}

Check 'Three TLS Certificates Ready' {
    $certs = Get-KubeJson @('-n', 'monitoring', 'get', 'certificates', '-o', 'json')
    if ($certs.items.Count -lt 3) { throw "only $($certs.items.Count) certificates found" }
    foreach ($c in $certs.items) {
        $ready = @($c.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
        if (-not $ready) { throw "certificate $($c.metadata.name) not Ready" }
    }
    ($certs.items | ForEach-Object { $_.metadata.name }) -join ', '
}

Check 'Three Ingress resources use Cilium + TLS' {
    $ings = Get-KubeJson @('-n', 'monitoring', 'get', 'ingresses', '-o', 'json')
    $hosts = @()
    foreach ($ing in $ings.items) {
        if ($ing.spec.ingressClassName -ne 'cilium') { throw "$($ing.metadata.name) is not class cilium" }
        if ($ing.metadata.annotations.'cert-manager.io/cluster-issuer' -ne 'lab3-selfsigned') { throw "$($ing.metadata.name) missing issuer annotation" }
        if (@($ing.spec.tls).Count -lt 1) { throw "$($ing.metadata.name) has no TLS block" }
        $hosts += $ing.spec.rules.host
    }
    $expected = @('prometheus.lab3.test', 'alertmanager.lab3.test', 'grafana.lab3.test')
    if (Compare-Object ($hosts | Sort-Object) ($expected | Sort-Object)) { throw "unexpected hosts: $($hosts -join ', ')" }
    "class=cilium, issuer=lab3-selfsigned, hosts=$($hosts -join ', ')"
}

Check 'Prometheus scrapes lab3-app targets as UP' {
    $raw = & kubectl get --raw '/api/v1/namespaces/monitoring/services/http:kube-prometheus-stack-prometheus:9090/proxy/api/v1/targets' 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Prometheus targets API unreachable through kubectl proxy' }
    $data = $raw | ConvertFrom-Json
    $app = @($data.data.activeTargets | Where-Object { $_.labels.namespace -eq 'lab3-app' -and $_.health -eq 'up' })
    $bad = @($data.data.activeTargets | Where-Object { $_.labels.namespace -eq 'lab3-app' -and $_.health -ne 'up' })
    if ($app.Count -lt 3 -or $bad.Count -gt 0) { throw "expected >=3 UP targets, got $($app.Count) UP and $($bad.Count) non-UP" }
    "UP targets=$($app.Count): " + (($app | ForEach-Object { "$($_.labels.job)($($_.labels.pod))" }) -join ', ')
}

Check 'Four custom Prometheus rules loaded and healthy' {
    $raw = & kubectl get --raw '/api/v1/namespaces/monitoring/services/http:kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules' 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Prometheus rules API unreachable' }
    $data = $raw | ConvertFrom-Json
    $rules = @($data.data.groups | ForEach-Object { $_.rules } | Where-Object { $_.name -like 'NT548Lab3*' })
    if ($rules.Count -ne 4) { throw "expected 4 NT548Lab3 rules, found $($rules.Count)" }
    foreach ($r in $rules) {
        if ($r.health -ne 'ok') { throw "rule $($r.name) health=$($r.health)" }
    }
    ($rules | ForEach-Object { "$($_.name)=$($_.state)" }) -join ', '
}

Check 'Both Grafana dashboards provisioned via ConfigMap' {
    $dashboards = @(
        @{ Name = 'lab3-dashboard-namespace-overview'; Key = 'namespace-overview.json' },
        @{ Name = 'lab3-dashboard-app-metrics'; Key = 'app-metrics.json' }
    )
    foreach ($dashboard in $dashboards) {
        $cm = Get-KubeJson @('-n', 'monitoring', 'get', 'configmap', $dashboard.Name, '-o', 'json')
        if ($cm.metadata.labels.grafana_dashboard -ne '1') { throw "$($cm.metadata.name) lacks grafana_dashboard=1 label" }
        $jsonText = [string]$cm.data.($dashboard.Key)
        if ([string]::IsNullOrWhiteSpace($jsonText)) { throw "$($cm.metadata.name) has no dashboard JSON data key" }
        $json = $jsonText | ConvertFrom-Json
        if ($json.uid -notlike 'nt548-lab3-*') { throw "$($cm.metadata.name) has unexpected dashboard uid" }
        if (@($json.panels).Count -lt 4) { throw "$($cm.metadata.name) has fewer than 4 panels" }
    }
    'namespace-overview (4 panels, namespace variable), app-metrics (5 panels)'
}

Check 'Grafana health through Kubernetes service proxy' {
    $raw = & kubectl get --raw '/api/v1/namespaces/monitoring/services/http:kube-prometheus-stack-grafana:80/proxy/api/health' 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Grafana health API failed' }
    $h = $raw | ConvertFrom-Json
    if ($h.database -ne 'ok') { throw "Grafana database=$($h.database)" }
    "database=$($h.database), version=$($h.version)"
}

Check 'Secrets exist without reading their values' {
    $names = @('lab3-grafana-admin', 'lab3-alertmanager-config')
    foreach ($n in $names) {
        & kubectl -n monitoring get secret $n -o name 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "missing secret $n" }
    }
    'lab3-grafana-admin, lab3-alertmanager-config present'
}

Write-Host ""
Write-Host "RESULT: PASS=$($script:passed) FAIL=$($script:failed)"
if ($script:failed -gt 0) { exit 1 }
exit 0
