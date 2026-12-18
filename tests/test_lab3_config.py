"""Static checks for the Lab 3 Kubernetes manifests, dashboards and templates."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
MONITORING = ROOT / "monitoring"
PLATFORM = ROOT / "platform"


def load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_yaml_docs(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [doc for doc in yaml.safe_load_all(handle) if doc]


def test_helm_values_are_safe_and_meet_lab3_contracts() -> None:
    raw = (MONITORING / "kube-prometheus-stack-values.yaml").read_text(encoding="utf-8")
    values = load_yaml(MONITORING / "kube-prometheus-stack-values.yaml")

    assert values["prometheus"]["enabled"] is True
    assert values["alertmanager"]["enabled"] is True
    assert values["grafana"]["enabled"] is True
    assert values["kube-state-metrics"]["enabled"] is True
    assert values["prometheus-node-exporter"]["enabled"] is True
    assert values["prometheusOperator"]["enabled"] is True
    assert values["prometheus"]["prometheusSpec"]["serviceMonitorSelectorNilUsesHelmValues"] is True
    assert values["prometheus"]["prometheusSpec"]["ruleSelectorNilUsesHelmValues"] is True
    assert values["prometheus"]["prometheusSpec"]["externalUrl"] == "https://prometheus.lab3.test"
    assert values["grafana"]["defaultDashboardsEnabled"] is False
    assert values["grafana"]["sidecar"]["dashboards"]["enabled"] is True
    assert values["grafana"]["admin"]["existingSecret"] == "lab3-grafana-admin"
    assert values["alertmanager"]["alertmanagerSpec"]["configSecret"] == "lab3-alertmanager-config"
    assert values["alertmanager"]["alertmanagerSpec"]["externalUrl"] == "https://alertmanager.lab3.test"
    assert "password" not in values["grafana"]["admin"]
    assert "adminPassword" not in values["grafana"]
    # The rendered values must not contain a real webhook URL or credential key.
    assert "hooks.slack.com" not in raw
    assert not re.search(r"^\s*(api_url|auth_password|smtp_auth_password|password)\s*:", raw, re.M)


def test_three_app_services_have_named_metrics_ports_and_probes() -> None:
    docs = load_yaml_docs(ROOT / "apps/manifests/api-gateway.yaml")
    docs += load_yaml_docs(ROOT / "apps/manifests/catalog-service.yaml")
    docs += load_yaml_docs(ROOT / "apps/manifests/orders-service.yaml")
    deployments = {d["metadata"]["name"]: d for d in docs if d["kind"] == "Deployment"}
    services = {d["metadata"]["name"]: d for d in docs if d["kind"] == "Service"}

    assert set(deployments) == {"api-gateway", "catalog-service", "orders-service"}
    assert set(services) == set(deployments)
    for name, deployment in deployments.items():
        assert deployment["metadata"]["namespace"] == "lab3-app"
        assert deployment["spec"]["replicas"] >= 1
        container = deployment["spec"]["template"]["spec"]["containers"][0]
        assert container["readinessProbe"]["httpGet"]["path"] == "/ready"
        assert container["livenessProbe"]["httpGet"]["path"] == "/health"
        assert container["resources"]["requests"]["cpu"]
        assert container["resources"]["limits"]["memory"]
        assert container["securityContext"]["allowPrivilegeEscalation"] is False
        service = services[name]
        port_names = {port["name"]: port for port in service["spec"]["ports"]}
        assert "http-metrics" in port_names
        assert port_names["http-metrics"]["targetPort"] == "http"
        assert service["metadata"]["labels"]["monitoring.lab3/scrape"] == "true"
        assert service["spec"]["selector"] == {"app.kubernetes.io/name": name}
    assert deployments["api-gateway"]["spec"]["replicas"] == 2


def test_servicemonitor_selects_all_three_services_via_release_label() -> None:
    monitor = load_yaml(MONITORING / "servicemonitor-app.yaml")
    assert monitor["kind"] == "ServiceMonitor"
    assert monitor["metadata"]["namespace"] == "monitoring"
    assert monitor["metadata"]["labels"]["release"] == "kube-prometheus-stack"
    assert monitor["spec"]["namespaceSelector"]["matchNames"] == ["lab3-app"]
    assert monitor["spec"]["selector"]["matchLabels"] == {"monitoring.lab3/scrape": "true"}
    endpoints = monitor["spec"]["endpoints"]
    assert len(endpoints) == 1
    assert endpoints[0]["port"] == "http-metrics"
    assert endpoints[0]["path"] == "/metrics"
    assert endpoints[0]["interval"] == "15s"
    assert monitor["spec"]["jobLabel"] == "app.kubernetes.io/name"


def test_prometheus_rule_contract_and_unique_names() -> None:
    rule_doc = load_yaml(MONITORING / "prometheus-rules.yaml")
    assert rule_doc["kind"] == "PrometheusRule"
    assert rule_doc["metadata"]["labels"]["release"] == "kube-prometheus-stack"
    rules = [rule for group in rule_doc["spec"]["groups"] for rule in group["rules"]]
    names = [rule["alert"] for rule in rules]
    assert len(rules) >= 3
    assert len(names) == len(set(names))
    assert set(names) == {
        "NT548Lab3AppDown",
        "NT548Lab3AppHighErrorRate",
        "NT548Lab3AppHighLatency",
        "NT548Lab3NodeCPUHigh",
    }
    for rule in rules:
        assert rule["expr"].strip()
        assert rule["for"]
        assert rule["labels"]["severity"] in {"warning", "critical"}
        assert rule["annotations"]["summary"].strip()
        assert rule["annotations"]["description"].strip()
    # At least one app-level rule and one node-level rule exist.
    assert any("http_requests_total" in rule["expr"] for rule in rules)
    assert any("node_cpu_seconds_total" in rule["expr"] for rule in rules)

    by_name = {rule["alert"]: rule for rule in rules}
    # Application availability must not rely only on `up == 0`: a Deployment
    # scaled to zero has no up series at all. kube-state-metrics keeps exposing
    # replicas_available == 0 with namespace/deployment labels.
    down_expr = by_name["NT548Lab3AppDown"]["expr"]
    assert "kube_deployment_status_replicas_available" in down_expr
    assert 'namespace="lab3-app"' in down_expr
    assert "by (namespace, deployment)" in down_expr
    assert "{{ $labels.deployment }}" in by_name["NT548Lab3AppDown"]["annotations"]["summary"]
    assert "{{ $labels.namespace }}" in by_name["NT548Lab3AppDown"]["annotations"]["summary"]
    # Probes (/health, /ready) are successful 200s and must not dilute the
    # error-rate numerator/denominator or the latency histogram.
    error_expr = by_name["NT548Lab3AppHighErrorRate"]["expr"]
    assert error_expr.count('route!~"/health|/ready"') == 2
    assert "by (namespace, job)" in error_expr
    latency_expr = by_name["NT548Lab3AppHighLatency"]["expr"]
    assert 'route!~"/health|/ready"' in latency_expr
    assert "by (le, namespace, job)" in latency_expr


def test_three_distinct_tls_ingresses_use_cilium_and_selfsigned_issuer() -> None:
    docs: list[dict[str, Any]] = []
    for path in sorted((PLATFORM / "ingress").glob("*.yaml")):
        docs.extend(load_yaml_docs(path))
    assert len(docs) == 3
    assert {d["kind"] for d in docs} == {"Ingress"}
    hosts: set[str] = set()
    for ingress in docs:
        assert ingress["spec"]["ingressClassName"] == "cilium"
        assert ingress["metadata"]["annotations"]["cert-manager.io/cluster-issuer"] == "lab3-selfsigned"
        tls = ingress["spec"]["tls"]
        assert len(tls) == 1
        host = tls[0]["hosts"][0]
        assert ingress["spec"]["rules"][0]["host"] == host
        assert tls[0]["secretName"].endswith("-tls")
        hosts.add(host)
        backend = ingress["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]
        assert backend["name"].startswith("kube-prometheus-stack-")
        assert backend["port"]["number"] in {80, 9090, 9093}
    assert hosts == {"prometheus.lab3.test", "alertmanager.lab3.test", "grafana.lab3.test"}
    issuer = load_yaml(PLATFORM / "cluster-issuer.yaml")
    assert issuer["kind"] == "ClusterIssuer"
    assert issuer["metadata"]["name"] == "lab3-selfsigned"
    assert issuer["spec"]["selfSigned"] == {}


def test_cilium_enables_cni_ingress_and_kube_proxy_replacement() -> None:
    values = load_yaml(PLATFORM / "cilium-values.yaml")
    assert values["ingressController"]["enabled"] is True
    assert values["ingressController"]["loadbalancerMode"] == "shared"
    assert values["ingressController"]["service"]["type"] == "NodePort"
    assert values["kubeProxyReplacement"] == "true"
    assert values["k8sServiceHost"]
    assert values["hubble"]["enabled"] is False
    assert values["ipam"]["operator"]["clusterPoolIPv4PodCIDRList"] == ["10.245.0.0/16"]


def _dashboard(filename: str) -> dict[str, Any]:
    return json.loads((MONITORING / "dashboards" / filename).read_text(encoding="utf-8"))


def test_namespace_dashboard_has_required_panels_and_variable_filter() -> None:
    dashboard = _dashboard("namespace-overview.json")
    assert dashboard["uid"] == "nt548-lab3-namespace-overview"
    assert len(dashboard["panels"]) >= 4
    titles = " | ".join(panel["title"].lower() for panel in dashboard["panels"])
    assert "cpu" in titles and "ram" in titles and "pod" in titles and "trạng thái" in titles
    variables = {v["name"]: v for v in dashboard["templating"]["list"]}
    assert "namespace" in variables
    assert variables["namespace"]["type"] == "query"
    assert variables["namespace"]["includeAll"] is True
    assert variables["namespace"]["multi"] is True
    assert "kube_pod_info" in variables["namespace"]["query"]
    for panel in dashboard["panels"]:
        assert panel["datasource"]["uid"] == "prometheus"
        assert panel["targets"]
        for target in panel["targets"]:
            assert target["expr"]
            assert "$namespace" in target["expr"], panel["title"]
    all_expr = "\n".join(t["expr"] for p in dashboard["panels"] for t in p["targets"])
    assert "container_cpu_usage_seconds_total" in all_expr
    assert "container_memory_working_set_bytes" in all_expr
    assert "kube_pod_info" in all_expr
    assert "kube_pod_status_phase" in all_expr


def test_app_dashboard_has_at_least_four_required_panels() -> None:
    dashboard = _dashboard("app-metrics.json")
    assert dashboard["uid"] == "nt548-lab3-app-metrics"
    assert len(dashboard["panels"]) >= 4
    titles = " | ".join(panel["title"].lower() for panel in dashboard["panels"])
    assert "request rate" in titles
    assert "5xx" in titles
    assert "latency" in titles
    assert "replica" in titles
    for panel in dashboard["panels"]:
        assert panel["datasource"]["uid"] == "prometheus"
        assert panel["targets"]
        for target in panel["targets"]:
            assert target["expr"]
    all_expr = "\n".join(t["expr"] for p in dashboard["panels"] for t in p["targets"])
    assert "http_requests_total" in all_expr
    assert "http_request_duration_seconds_bucket" in all_expr
    assert "kube_deployment_status_replicas_available" in all_expr
    # These dashboards are authored for Lab 3, not copied from the chart.
    assert dashboard["uid"] != "namespace-overview"
    assert "defaultDashboardsEnabled" not in json.dumps(dashboard)


def test_dashboard_configmaps_embed_exact_json_and_sidecar_label() -> None:
    docs = load_yaml_docs(MONITORING / "dashboards-configmaps.yaml")
    assert len(docs) == 2
    by_name = {doc["metadata"]["name"]: doc for doc in docs}
    assert set(by_name) == {"lab3-dashboard-namespace-overview", "lab3-dashboard-app-metrics"}
    for filename in ("namespace-overview.json", "app-metrics.json"):
        text = (MONITORING / "dashboards" / filename).read_text(encoding="utf-8")
        cm = by_name["lab3-dashboard-" + filename.removesuffix(".json")]
        assert cm["kind"] == "ConfigMap"
        assert cm["metadata"]["namespace"] == "monitoring"
        assert cm["metadata"]["labels"]["grafana_dashboard"] == "1"
        assert cm["data"][filename] == text
        assert json.loads(cm["data"][filename])["uid"].startswith("nt548-lab3-")


def test_alertmanager_template_routes_only_lab3_alerts_to_slack_and_email() -> None:
    template = (MONITORING / "alertmanager/alertmanager.yaml.template").read_text(encoding="utf-8")
    for placeholder in (
        "__SMTP_SMARTHOST__",
        "__EMAIL_FROM__",
        "__SMTP_USERNAME__",
        "__SMTP_PASSWORD__",
        "__SLACK_WEBHOOK_URL__",
        "__EMAIL_TO__",
    ):
        assert placeholder in template
    rendered = template
    for placeholder in (
        "__SMTP_SMARTHOST__",
        "__EMAIL_FROM__",
        "__SMTP_USERNAME__",
        "__SMTP_PASSWORD__",
        "__SLACK_WEBHOOK_URL__",
        "__EMAIL_TO__",
    ):
        rendered = rendered.replace(placeholder, "placeholder-value")
    config = yaml.safe_load(rendered)
    assert config["route"]["receiver"] == "null"
    assert config["route"]["group_by"] == ["alertname", "namespace", "job"]
    lab3_route = config["route"]["routes"][0]
    assert "NT548Lab3" in lab3_route["matchers"][0]
    assert lab3_route["receiver"] == "lab3-slack-email"
    receivers = {receiver["name"]: receiver for receiver in config["receivers"]}
    notify = receivers["lab3-slack-email"]
    assert notify["slack_configs"][0]["send_resolved"] is True
    assert notify["email_configs"][0]["send_resolved"] is True
    slack_text = notify["slack_configs"][0]["text"]
    assert "{{ with .Labels.namespace }}" in slack_text
    assert ".Labels.service" not in slack_text
    assert config["inhibit_rules"][0]["equal"] == ["alertname", "namespace", "job"]
    assert "hooks.slack.com" not in template
    # Source repo must not have accidentally committed a real webhook or SMTP password.
    assert not re.search(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+", template)


def test_alert_template_script_does_not_hardcode_credentials() -> None:
    script = (ROOT / "scripts/configure-alerting.ps1").read_text(encoding="utf-8")
    assert "Read-Host" in script
    assert "lab3-alertmanager-config" in script
    assert not re.search(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+", script)
