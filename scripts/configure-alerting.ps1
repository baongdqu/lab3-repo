[CmdletBinding()]
param(
    [string]$SlackWebhookUrl = $env:LAB3_SLACK_WEBHOOK_URL,
    [string]$SmtpHost = $env:LAB3_SMTP_HOST,
    [string]$SmtpPort = $env:LAB3_SMTP_PORT,
    [string]$SmtpUsername = $env:LAB3_SMTP_USERNAME,
    [string]$SmtpPassword = $env:LAB3_SMTP_PASSWORD,
    [string]$EmailFrom = $env:LAB3_EMAIL_FROM,
    [string]$EmailTo = $env:LAB3_EMAIL_TO
)

# Renders monitoring/alertmanager/alertmanager.yaml.template and stores the
# result in the Kubernetes Secret monitoring/lab3-alertmanager-config.
# Secrets are never written to the repository and are never printed.

$ErrorActionPreference = 'Stop'

function Read-SecretValue([string]$Prompt) {
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

if ([string]::IsNullOrWhiteSpace($SlackWebhookUrl)) { $SlackWebhookUrl = Read-SecretValue 'Slack Incoming Webhook URL' }
if ([string]::IsNullOrWhiteSpace($SmtpPassword)) { $SmtpPassword = Read-SecretValue 'SMTP password / app password' }
if ([string]::IsNullOrWhiteSpace($SmtpHost)) { $SmtpHost = Read-Host -Prompt 'SMTP host (e.g. smtp.gmail.com)' }
if ([string]::IsNullOrWhiteSpace($SmtpPort)) { $SmtpPort = '587' }
if ([string]::IsNullOrWhiteSpace($SmtpUsername)) { $SmtpUsername = Read-Host -Prompt 'SMTP username' }
if ([string]::IsNullOrWhiteSpace($EmailFrom)) { $EmailFrom = Read-Host -Prompt 'Email From address' }
if ([string]::IsNullOrWhiteSpace($EmailTo)) { $EmailTo = Read-Host -Prompt 'Email To address' }

foreach ($pair in @(
        @('SlackWebhookUrl', $SlackWebhookUrl), @('SmtpHost', $SmtpHost), @('SmtpPort', $SmtpPort),
        @('SmtpUsername', $SmtpUsername), @('SmtpPassword', $SmtpPassword), @('EmailFrom', $EmailFrom),
        @('EmailTo', $EmailTo))) {
    if ([string]::IsNullOrWhiteSpace($pair[1])) { throw "$($pair[0]) is required" }
    if ($pair[1] -match "[\r\n]") { throw "$($pair[0]) must not contain a newline" }
}
if ($SlackWebhookUrl -notmatch '^https://') { throw 'SlackWebhookUrl must be an https URL' }
if ($SmtpPort -notmatch '^\d+$') { throw 'SmtpPort must be numeric' }

$smartHost = if ($SmtpHost -match ':\d+$') { $SmtpHost } else { "${SmtpHost}:${SmtpPort}" }
$templatePath = Join-Path $PSScriptRoot '..\monitoring\alertmanager\alertmanager.yaml.template'
if (-not (Test-Path -LiteralPath $templatePath)) { throw "Template not found: $templatePath" }
$template = Get-Content -LiteralPath $templatePath -Raw -Encoding utf8

function ConvertTo-YamlSingleQuoted([string]$Value) { return $Value.Replace("'", "''") }

$rendered = $template
$rendered = $rendered.Replace('__SMTP_SMARTHOST__', (ConvertTo-YamlSingleQuoted $smartHost))
$rendered = $rendered.Replace('__EMAIL_FROM__', (ConvertTo-YamlSingleQuoted $EmailFrom))
$rendered = $rendered.Replace('__SMTP_USERNAME__', (ConvertTo-YamlSingleQuoted $SmtpUsername))
$rendered = $rendered.Replace('__SMTP_PASSWORD__', (ConvertTo-YamlSingleQuoted $SmtpPassword))
$rendered = $rendered.Replace('__SLACK_WEBHOOK_URL__', (ConvertTo-YamlSingleQuoted $SlackWebhookUrl))
$rendered = $rendered.Replace('__EMAIL_TO__', (ConvertTo-YamlSingleQuoted $EmailTo))
if ($rendered -match '__[A-Z_]+__') { throw 'Unresolved placeholder remains in rendered Alertmanager configuration' }

$tmp = Join-Path ([IO.Path]::GetTempPath()) ("lab3-alertmanager-{0}.yaml" -f ([guid]::NewGuid().ToString('N')))
try {
    [IO.File]::WriteAllText($tmp, $rendered, [Text.UTF8Encoding]::new($false))
    $manifest = kubectl -n monitoring create secret generic lab3-alertmanager-config `
        --from-file="alertmanager.yaml=$tmp" --dry-run=client -o yaml
    if ($LASTEXITCODE -ne 0) { throw 'kubectl could not build the Alertmanager Secret manifest' }
    $manifest | kubectl apply -f - | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'kubectl apply failed for lab3-alertmanager-config' }
    Write-Host 'Alertmanager configuration stored in Secret monitoring/lab3-alertmanager-config.'
} finally {
    Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
}

# Ask the operator to pick up the new Secret promptly, then restart Alertmanager
# so the new configuration is loaded even without waiting for a watch event.
$sts = kubectl -n monitoring get statefulset -l app.kubernetes.io/name=alertmanager -o jsonpath="{.items[0].metadata.name}" 2>$null
if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($sts)) {
    kubectl -n monitoring rollout restart "statefulset/$sts" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "kubectl rollout restart failed for statefulset/$sts" }
    kubectl -n monitoring rollout status "statefulset/$sts" --timeout=180s | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Alertmanager did not become ready after reloading the configuration" }
}
