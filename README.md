# NT548 Lab 03 — Giám sát microservices trên Kubernetes

**Prometheus · Grafana · Alertmanager · ServiceMonitor · Cilium Ingress TLS · Slack + Email**

- **Môn học:** Công nghệ DevOps và ứng dụng (`NT548.R11`)
- **Giảng viên hướng dẫn:** ThS. Lê Anh Tuấn
- **Nhóm:** Nhóm 1
- **Trạng thái:** ✅ Đã triển khai, rà soát – vá lỗi, kiểm chứng end-to-end và cập nhật minh chứng (19/12/2026)

## Thành viên thực hiện

| STT | Họ và tên | MSSV | GitHub |
| :---: | :--- | :---: | :--- |
| 1 | Nguyễn Duy Quốc Bảo | 23520119 | [@baongdqu](https://github.com/baongdqu) |
| 2 | Nguyễn Hùng Cường | 23520201 | [@NguyenHungCuongg](https://github.com/NguyenHungCuongg) |
| 3 | Cao Văn Tài | 22521269 | [@gooderday1805](https://github.com/gooderday1805) |
| 4 | Hồ Minh Đạt | 23520246 | [@senkochi](https://github.com/senkochi) |

Báo cáo chi tiết: [`docs/report/NT548-Lab03-BaoCao.docx`](docs/report/NT548-Lab03-BaoCao.docx) ·
Minh chứng: [`docs/evidence/`](docs/evidence/) · Mã nguồn ứng dụng: [`apps/`](apps/) ·
Cấu hình giám sát: [`monitoring/`](monitoring/) · Nền tảng: [`platform/`](platform/).

## 1. Kết quả bàn giao

| Yêu cầu | Trạng thái | Tóm tắt kết quả |
| :--- | :---: | :--- |
| 1. Helm `kube-prometheus-stack` | ✅ | Chart **96.7.0** (app chart **v0.95.2**), release revision 4; Prometheus **v3.17.0**, Alertmanager **v0.35.1**, Grafana **13.4.0**, Prometheus Operator, kube-state-metrics, node-exporter đều Running; values không chứa secret, externalUrl trỏ hostname HTTPS lab |
| 2. cert-manager + Cilium Ingress TLS | ✅ | cert-manager **v1.22.0**, `ClusterIssuer/lab3-selfsigned` Ready; 3 Ingress class `cilium`, 3 Certificate Ready, SAN đúng hostname; `curl --cacert` trả HTTP 200 và `ssl_verify_result=0` cho cả 3 host |
| 3. ServiceMonitor | ✅ | `ServiceMonitor/lab3-app-monitor` được Prometheus chọn nhờ label `release: kube-prometheus-stack`; **4/4 target ứng dụng UP** (api-gateway ×2, catalog-service, orders-service) |
| 4. PrometheusRule + Alertmanager | ✅ | 4 rule tên riêng `NT548Lab3*`, đủ `expr`, `for`, `severity`, `summary`, `description`. Đã gây lỗi thật: rule chuyển **Firing** → Alertmanager gửi **Slack + Email**; reset → **RESOLVED**, có email resolved. `alertmanager_notifications_failed_total=0` cho cả email/slack |
| 5. Hai dashboard Grafana tự xây | ✅ | `NT548 Lab 3 - Namespace Overview` (4 panel: CPU, RAM, số Pod, trạng thái Pod theo namespace + biến `$namespace` multi/All) và `NT548 Lab 3 - Application Metrics` (5 panel: request rate, 5xx error %, p95 latency, replica available/desired, request rate theo HTTP status). Nạp qua 2 ConfigMap label `grafana_dashboard=1`; không dùng default dashboard của chart |

Tất cả kiểm tra tự động trong [`docs/evidence/verify-output.txt`](docs/evidence/verify-output.txt): **PASS=13 FAIL=0**. Bộ test gồm **25 passed** (14 unit test ứng dụng + 11 static test manifest/dashboard/template).

## 2. Kiến trúc đã triển khai

```mermaid
flowchart LR
    U[Trình duyệt / curl] -->|HTTPS 443 NodePort| ING[Cilium Ingress / Envoy]
    ING -->|prometheus.lab3.test| PROM[Prometheus]
    ING -->|alertmanager.lab3.test| AM[Alertmanager]
    ING -->|grafana.lab3.test| GRAF[Grafana]

    GRAF -->|datasource uid=prometheus| PROM
    PROM -->|ServiceMonitor lab3-monitor /metrics 15s| APP
    PROM -. node metrics .-> NE[node-exporter]
    PROM -. Kubernetes state .-> KSM[kube-state-metrics]
    PROM -->|rule evaluation 15s| RULES[4 × PrometheusRule]
    RULES -->|Firing / Resolved| AM
    AM -->|Incoming Webhook| SLACK[Slack channel]
    AM -->|SMTP smtp.gmail.com:587 TLS| MAIL[Email]

    subgraph NS[namespace lab3-app]
      GW[api-gateway ×2 :8000]
      CAT[catalog-service ×1 :8000]
      ORD[orders-service ×1 :8000]
      GW -->|http://catalog-service:8000| CAT
      GW -->|http://orders-service:8000| ORD
      ORD -->|http://catalog-service:8000| CAT
    end
    APP[[3 Service + 3 Deployment trong lab3-app]]
    GW --- APP
```

- **Ứng dụng:** FastAPI + Uvicorn, in-memory catalog/orders (phục vụ lab, không dùng DB ngoài), gateway proxy 3 nhóm API `/api/products`, `/api/products/{id}`, `/api/orders` (GET/POST). Mọi service có `/health`, `/ready`, `/metrics`.
- **Metrics:** `prometheus_client` với registry riêng từng tiến trình; `http_requests_total{method,route,status}`, `http_request_duration_seconds_bucket/sum/count{method,route}`, `app_info{service,version}=1`. Route label là template (ví dụ `/api/products/{product_id}`), tránh cardinality vô hạn.
- **Bảo mật container:** non-root UID/GID 10001, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, drop all capabilities, seccomp `RuntimeDefault`, không automount ServiceAccount token; có readiness `/ready`, liveness `/health`, request/limit CPU–RAM.
- **Bí mật:** Grafana admin password nằm trong Secret `monitoring/lab3-grafana-admin`; toàn bộ Alertmanager config (Slack webhook + SMTP app password) nằm trong Secret `monitoring/lab3-alertmanager-config` key `alertmanager.yaml`. Repo chỉ có template placeholder; **không có token/mật khẩu thật trong git**.
- **Lựa chọn có chủ đích:** `defaultRules.create: false` để tắt bộ rule mặc định của chart (Watchdog, rule control-plane…) vì minikube Docker không expose control-plane metrics. Nhờ vậy 4 rule Lab 3 là duy nhất, không bị lẫn cảnh báo mặc định. Các ServiceMonitor control-plane mặc định vẫn tồn tại và 3 target DOWN (etcd, scheduler, controller-manager) là **dự kiến** trên minikube; cảnh báo của lab chỉ lọc namespace `lab3-app`, và 4/4 app target đều UP.

## 3. Phiên bản đã kiểm chứng

| Thành phần | Phiên bản / ghi chú |
| :--- | :--- |
| Windows / Docker Desktop | Windows PowerShell 5.1; Docker Engine 29.7.2, 4 CPU / ~5 GiB cấp cho minikube |
| minikube / Kubernetes | minikube v1.39; profile `lab3-cluster`, Docker driver, 1 node; Kubernetes **v1.37.0**, container runtime `docker` |
| Cilium | Helm chart/app **1.20.6**, release revision 2, namespace `kube-system`; CNI + Envoy Ingress + kube-proxy replacement |
| cert-manager | chart/app **v1.22.0**, release revision 1, namespace `cert-manager` |
| kube-prometheus-stack | chart **96.7.0**, app chart metadata **v0.95.2**, release revision 4, namespace `monitoring` |
| Prometheus / Alertmanager / Grafana | Prometheus **v3.17.0-distroless**, Alertmanager **v0.35.1-distroless**, Grafana **13.4.0** |
| kube-state-metrics / node-exporter / operator | Đều Enabled và Running theo values; Operator chart app v0.95.2 |
| Python service | Python 3.12.9; FastAPI 0.136.3, Uvicorn 0.48.0, httpx 0.28.1, prometheus-client 0.26.0, pydantic 2.13.4 |
| Kiểm thử | pytest 8.3.5, PyYAML 6.0.3 (root dev requirements) |
| Ứng dụng | `lab3/catalog-service:1.0.0`, `lab3/orders-service:1.0.0`, `lab3/api-gateway:1.0.0` (~212 MB mỗi image) |

Chi tiết version trong code: [`apps/services/*/requirements.txt`](apps/services/), [`platform/*.yaml`](platform/),
[`monitoring/kube-prometheus-stack-values.yaml`](monitoring/kube-prometheus-stack-values.yaml).

## 4. Cấu trúc repo

```text
lab3-repo/
├── apps/
│   ├── lab3common/metrics.py              # middleware metrics, FAIL_RATE/SLOW_MS, request-id
│   ├── services/{catalog-service,orders-service,api-gateway}/
│   │   ├── app/main.py                    # FastAPI app
│   │   ├── tests/test_*.py                # unit tests
│   │   ├── Dockerfile, requirements*.txt
│   ├── manifests/                         # namespace + 3 Deployment/Service, Kustomize
│   └── scripts/load_test.py               # load generator có kiểm soát rps
├── monitoring/
│   ├── kube-prometheus-stack-values.yaml  # values sạch secret, chart 96.7.0
│   ├── servicemonitor-app.yaml            # ServiceMonitor lab3-app-monitor
│   ├── prometheus-rules.yaml              # 4 alert rule NT548Lab3*
│   ├── alertmanager/
│   │   ├── alertmanager.yaml.template     # template Slack + SMTP, placeholder
│   │   └── placeholder-config.yaml        # config no-op lúc Helm cài lần đầu
│   ├── dashboards/{namespace-overview,app-metrics}.json
│   └── dashboards-configmaps.yaml         # 2 ConfigMap cho Grafana sidecar
├── platform/
│   ├── cilium-values.yaml, cert-manager-values.yaml
│   ├── cluster-issuer.yaml                # ClusterIssuer/lab3-selfsigned
│   └── ingress/{prometheus,alertmanager,grafana}.yaml
├── scripts/
│   ├── bootstrap.ps1                      # cài idempotent từ đầu (không chứa secret)
│   ├── configure-alerting.ps1             # render template → Secret, không in secret
│   ├── verify.ps1                         # kiểm chứng read-only, PASS/FAIL từng mục
│   └── cleanup.ps1                        # xoá profile minikube (yêu cầu -Force)
├── tests/test_lab3_config.py              # static tests YAML/JSON/TLS/template
├── docs/evidence/                         # ảnh, JSON API, output verify, email thực
├── docs/report/NT548-Lab03-BaoCao.docx    # báo cáo Word đầy đủ
├── requirements-dev.txt
└── README.md
```

## 5. Chạy lại từ đầu

### 5.1. Điều kiện

- Docker Desktop đang chạy; `kubectl`, `helm` v3.22+, `minikube` v1.39+, Python 3.12, `gh` (chỉ cần khi push).
- Docker nên có tối thiểu ~4 CPU / 6 GiB trống; cấu hình đã dùng: 4 CPU / 5120 MiB cho minikube.
- Repo cần trường `hosts` hoặc cờ `--resolve` để phân giải 3 hostname về `127.0.0.1` (không bắt buộc sửa hosts).

### 5.2. Một lệnh bootstrap nền tảng

Từ thư mục gốc repo, trong PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
```

Script thực hiện các bước idempotent sau (cũng là tài liệu tham chiếu khi làm thủ công):

1. Thêm Helm repo `cilium`, `jetstack`, `prometheus-community`; tạo profile `lab3-cluster`:
   ```powershell
   minikube start -p lab3-cluster --driver=docker --nodes=1 --cpus=4 --memory=5120mb `
     --disk-size=30000mb --kubernetes-version=v1.37.0 --container-runtime=docker --cni=false --wait=all
   kubectl config use-context lab3-cluster
   ```
   `--cni=false` để Cilium tự cài CNI; minikube v1.39 không nhận `containerd` nilai đó nên dùng `--container-runtime=docker`.
2. Cài Cilium (phải bật kube-proxy replacement thì Envoy mới phục vụ Ingress):
   ```powershell
   helm upgrade --install cilium cilium/cilium --version 1.20.6 -n kube-system `
     -f platform/cilium-values.yaml --wait --timeout 15m
   ```
   **Quan trọng:** `k8sServiceHost` trong [`platform/cilium-values.yaml`](platform/cilium-values.yaml) phải bằng `minikube ip -p lab3-cluster` (ở lab này là `192.168.49.2`), `k8sServicePort: "8443"`. Ingress controller là Envoy, shared LB; Service `cilium-ingress` có cổng HTTP 80/HTTPS 443 dạng NodePort.
3. Cài cert-manager v1.22.0 bằng `platform/cert-manager-values.yaml`, sau đó:
   ```powershell
   kubectl apply -f platform/cluster-issuer.yaml
   ```
4. Tạo namespace `monitoring`, `lab3-app`; tạo Secret `lab3-grafana-admin` (random password, **không in ra log/repo**) và Secret placeholder `lab3-alertmanager-config` từ `placeholder-config.yaml` để Alertmanager khởi động được.
5. Cài `kube-prometheus-stack` chart 96.7.0 với values đã review:
   ```powershell
   helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack `
     --version 96.7.0 -n monitoring -f monitoring/kube-prometheus-stack-values.yaml --wait --timeout 15m
   ```
   Ghi chú kỹ thuật đã gặp: operator v0.95 hiểu `alertmanagerSpec.configSecret` là **Secret thường** có key `alertmanager.yaml`; không dùng `alertmanagerConfiguration.name` (trường đó trỏ tới CR `AlertmanagerConfig` và bản cài đầu lỗi “not found”).
6. Build image ứng dụng (context `apps`, từng Dockerfile riêng), nạp vào minikube và deploy:
   ```powershell
   docker build -t lab3/catalog-service:1.0.0 -f apps/services/catalog-service/Dockerfile apps
   docker build -t lab3/orders-service:1.0.0  -f apps/services/orders-service/Dockerfile apps
   docker build -t lab3/api-gateway:1.0.0    -f apps/services/api-gateway/Dockerfile apps
   minikube -p lab3-cluster image load lab3/catalog-service:1.0.0
   minikube -p lab3-cluster image load lab3/orders-service:1.0.0
   minikube -p lab3-cluster image load lab3/api-gateway:1.0.0
   kubectl apply -k apps/manifests
   kubectl apply -f monitoring/servicemonitor-app.yaml
   kubectl apply -f monitoring/prometheus-rules.yaml
   kubectl apply -f monitoring/dashboards-configmaps.yaml
   kubectl apply -f platform/ingress
   ```
   Thứ tự này tạo 3 Certificate và để Cilium Ingress/Envoy phục vụ HTTPS. Nếu đã có cluster khác, đổi `k8sServiceHost`, context và `minikube -p` cho phù hợp.
7. Chạy bộ test tĩnh/unit (nên cài từ root):
   ```powershell
   python -m pip install -r requirements-dev.txt
   python -m pytest apps/services tests -q
   ```

### 5.3. Cấu hình Slack + Email (bí mật chỉ nằm trong Secret)

Không đặt webhook/mật khẩu vào `values.yaml` hay bất kỳ file tracked nào. Dùng biến môi trường trong phiên PowerShell rồi gọi script; nếu bỏ trống script sẽ hỏi `Read-Host` (mật khẩu nhập ẩn):

```powershell
$env:LAB3_SLACK_WEBHOOK_URL = 'https://hooks.slack.com/services/...'  # Incoming Webhook thật
$env:LAB3_SMTP_HOST          = 'smtp.gmail.com'
$env:LAB3_SMTP_PORT          = '587'
$env:LAB3_SMTP_USERNAME      = '<gmail-address>'
$env:LAB3_SMTP_PASSWORD      = '<gmail-app-password, không dùng mật khẩu đăng nhập chính>'
$env:LAB3_EMAIL_FROM         = '<gmail-address>'
$env:LAB3_EMAIL_TO           = '<recipient-address>'
powershell -ExecutionPolicy Bypass -File scripts/configure-alerting.ps1
Remove-Item Env:LAB3_SLACK_WEBHOOK_URL,Env:LAB3_SMTP_PASSWORD -ErrorAction SilentlyContinue
```

- Script render [`monitoring/alertmanager/alertmanager.yaml.template`](monitoring/alertmanager/alertmanager.yaml.template), escape YAML single quote, ghi file tạm, `kubectl -n monitoring create secret ... --dry-run=client -o yaml | kubectl apply -f -`, xoá file tạm trong `finally`, rồi `rollout restart statefulset/alertmanager` và chờ sẵn sàng. Nó không in secret.
- Config hiện tại: global SMTP `smtp.gmail.com:587`, `smtp_require_tls: true`; route mặc định `receiver: "null"`; chỉ cảnh báo có `alertname =~ "NT548Lab3.*"` mới được gửi tới receiver `lab3-slack-email`. Receiver này đồng thời có `slack_configs` (Incoming Webhook) và `email_configs`; cả hai bật `send_resolved: true`. `group_by: [alertname, namespace, job]` (khớp label thực tế của rule ứng dụng; rule node không có các label này nên chỉ gom theo alertname), `group_wait: 10s`, `group_interval: 1m`, `repeat_interval: 4h`. Template Slack chỉ in dòng `Namespace` khi label tồn tại. `prometheusSpec.externalUrl` và `alertmanagerSpec.externalUrl` trỏ về hostname HTTPS chuẩn để link trong email không còn là DNS nội bộ cluster; khi truy cập qua tunnel port khác 443 cần override URL theo port đó hoặc dùng reverse proxy 443.
- Email/Slack thật đã được gửi và kiểm chứng trong buổi lab; xem mục 7. Repo không lưu webhook hay mật khẩu ứng dụng.

## 6. Truy cập và kiểm chứng thủ công

### 6.1. Ingress HTTPS qua Cilium

Mở cửa sổ PowerShell riêng, chạy tunnel đến Service Envoy do Cilium tạo (giữ cửa sổ mở):

```powershell
minikube -p lab3-cluster service cilium-ingress -n kube-system --url
```

Lệnh in ra **2 URL localhost** (một cổng HTTP bị redirect và một cổng HTTPS; cổng thay đổi mỗi lần chạy). Giả sử cổng HTTPS là `<HTTPS_PORT>`; 3 hostname đều resolve về loopback bằng `--resolve`. Container đã cấu hình TLS, không dùng `-k`:

```powershell
# Xuất certificate công khai do cert-manager cấp để làm trust anchor khi curl
$b64 = kubectl -n monitoring get secret lab3-prometheus-tls -o jsonpath='{.data.tls\.crt}'
[IO.File]::WriteAllBytes("$PWD\prometheus.crt", [Convert]::FromBase64String($b64))
curl.exe --cacert .\prometheus.crt --resolve "prometheus.lab3.test:<HTTPS_PORT>:127.0.0.1" `
  "https://prometheus.lab3.test:<HTTPS_PORT>/-/ready"

$b64 = kubectl -n monitoring get secret lab3-alertmanager-tls -o jsonpath='{.data.tls\.crt}'
[IO.File]::WriteAllBytes("$PWD\alertmanager.crt", [Convert]::FromBase64String($b64))
curl.exe --cacert .\alertmanager.crt --resolve "alertmanager.lab3.test:<HTTPS_PORT>:127.0.0.1" `
  "https://alertmanager.lab3.test:<HTTPS_PORT>/-/ready"

$b64 = kubectl -n monitoring get secret lab3-grafana-tls -o jsonpath='{.data.tls\.crt}'
[IO.File]::WriteAllBytes("$PWD\grafana.crt", [Convert]::FromBase64String($b64))
curl.exe --cacert .\grafana.crt --resolve "grafana.lab3.test:<HTTPS_PORT>:127.0.0.1" `
  "https://grafana.lab3.test:<HTTPS_PORT>/api/health"
```

Kết quả đã ghi nhận: lần lượt **HTTP 200** với body `Prometheus Server is Ready.`, `OK`, và JSON `{"database":"ok","version":"13.4.0",...}`; `ssl_verify_result=0`. Chi tiết SubjectAltName, hạn certificate và lệnh trong [`docs/evidence/tls-https-verification.txt`](docs/evidence/tls-https-verification.txt) + [`docs/evidence/certs/`](docs/evidence/certs/) (chỉ public certificate, không có private key). Cố ý không commit secret TLS `tls.key`.

Cách nhanh khi phát triển: có thể dùng `curl.exe -k` hoặc mở Chrome với cờ `--host-resolver-rules="MAP grafana.lab3.test 127.0.0.1, MAP prometheus.lab3.test 127.0.0.1, MAP alertmanager.lab3.test 127.0.0.1"` rồi truy cập `https://<host>:<HTTPS_PORT>/` (chấp nhận cảnh báo cert self-signed). Tài khoản Grafana: `admin` + mật khẩu **đọc từ Secret** (không in ra repo):
```powershell
$b64 = kubectl -n monitoring get secret lab3-grafana-admin -o jsonpath='{.data.admin-password}'
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b64))
```

### 6.2. Port-forward (không cần tunnel)

Mở terminal riêng cho mỗi cổng (port-forward sẽ dừng khi Pod được rollout lại; chạy lại nếu cần):

```powershell
kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 19090:9090
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 13000:80
kubectl -n monitoring port-forward svc/kube-prometheus-stack-alertmanager 19093:9093
kubectl -n lab3-app port-forward svc/api-gateway 18080:80
```

Sau đó: Prometheus `http://127.0.0.1:19090`, Grafana `http://127.0.0.1:13000`, Alertmanager `http://127.0.0.1:19093`, API gateway `http://127.0.0.1:18080` (`/health`, `/api/products`, `/api/orders`). Ví dụ:
```powershell
Invoke-WebRequest http://127.0.0.1:18080/api/products -UseBasicParsing | Select-Object StatusCode
Invoke-RestMethod http://127.0.0.1:19090/api/v1/targets | Select-Object -Expand data
```

### 6.3. Kiểm tra tự động

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1
```
Script read-only kiểm tra: context `lab3-cluster`, Cilium DaemonSet + IngressClass, 3 Helm release deployed, 4 pod lab3-app Running/Ready, 6 pod monitoring Ready, ClusterIssuer, 3 Certificate, 3 Ingress class Cilium + issuer, ≥3 app target UP (thực tế 4/4), đúng 4 rule `NT548Lab3*` health `ok`, 2 dashboard ConfigMap với JSON hợp lệ/panel, Grafana health, và sự tồn tại của 2 Secret mà **không đọc giá trị**. Kỳ vọng: `RESULT: PASS=13 FAIL=0`.

Các lệnh hữu ích khác:
```powershell
helm list -A
kubectl -n lab3-app get pods,deploy,svc -o wide
kubectl -n monitoring get pods,certificates,ingresses,prometheusrules,servicemonitors
kubectl get ingressclass
kubectl -n monitoring get secret lab3-alertmanager-config -o jsonpath="{.data['alertmanager\.yaml']}" | Out-Null  # không in secret
```

## 7. Kịch bản demo cảnh báo đã thực hiện

Rule chính: `NT548Lab3AppHighErrorRate`
```promql
sum by (namespace, job) (
  rate(http_requests_total{namespace="lab3-app",status=~"5..",route!~"/health|/ready"}[2m])
)
/
clamp_min(
  sum by (namespace, job) (
    rate(http_requests_total{namespace="lab3-app",route!~"/health|/ready"}[2m])
  ),
  1e-9
)
> 0.05
```
`for: 1m`, severity `warning`, annotations `summary`/`description` bằng tiếng Việt; label `team: nt548-lab3`. 3 rule còn lại: `NT548Lab3AppDown` (`kube_deployment_status_replicas_available{namespace="lab3-app"} == 0`, for 1m, critical — phát hiện Deployment mất toàn bộ replica kể cả khi series `up` biến mất), `NT548Lab3AppHighLatency` (p95 > 1s trong 3m, for 2m, warning, trên histogram), `NT548Lab3NodeCPUHigh` (>80%, for 2m, warning). Prometheus scrape/evaluation 15s.

Quy trình đã chạy:

1. Port-forward `svc/api-gateway` → `127.0.0.1:18080`; baseline `GET /api/products` trả 200.
2. Bơm lỗi có kiểm soát: `kubectl -n lab3-app set env deployment/api-gateway FAIL_RATE=1` (các endpoint `/api/*` trả 500 JSON `INJECTED_FAILURE`; `/health`, `/ready`, `/metrics` không bị ảnh hưởng để probe không restarts). Chờ rollout.
3. Sinh tải thật (client async httpx, 8 rps, 360 giây, các route products/orders):
   ```powershell
   python apps/scripts/load_test.py --base-url http://127.0.0.1:18080 --duration 360 --rps 8 --interval 30
   ```
   Kết quả lần demo cuối: **2.880 request, tất cả HTTP 500**. Khoảng ~2 phút sau, Prometheus rule chuyển `pending` → **`firing`**; Alertmanager active alerts hiển thị `NT548Lab3AppHighErrorRate`, group receiver `lab3-slack-email`.
4. Quan sát (các lệnh dùng port-forward 19090/19093):
   ```powershell
   $rules = Invoke-RestMethod http://127.0.0.1:19090/api/v1/rules
   $rules.data.groups.rules | Where-Object name -eq 'NT548Lab3AppHighErrorRate' | Select-Object name,state,health
   Invoke-RestMethod 'http://127.0.0.1:19093/api/v2/alerts?active=true&silenced=false&inhibited=false' |
     ForEach-Object { $_.labels.alertname + ' ' + $_.status.state }
   ```
   Alertmanager `/metrics` khi firing: `notifications_total{integration="slack"} 3`, `notifications_total{integration="email"} 3`; toàn bộ `notifications_failed_total{integration="slack"}` và `...email` = **0**.
5. Chứng kiến thông báo thật: email `[FIRING] NT548Lab3AppHighErrorRate (warning)` gửi từ `baongdqu@gmail.com` tới hộp thư cùng địa chỉ lúc 17:11:35 UTC ngày 18/12/2026 (00:11:35 ngày 19/12 giờ Việt Nam); nội dung HTML do Alertmanager render có đủ label `job=api-gateway`, `namespace=lab3-app`, `severity=warning`, `team=nt548-lab3`, annotation mô tả tỷ lệ 5xx **100%** (khớp dashboard), các link dùng `https://alertmanager.lab3.test` / `https://prometheus.lab3.test`. Ảnh: [`email-firing.png`](docs/evidence/email-firing.png), raw `.eml` được giữ trong evidence. Slack nhận thông báo tương ứng cùng thời điểm (Incoming Webhook không cung cấp API đọc lại tin nhắn nên minh chứng Slack là phản hồi HTTP 200 `ok` khi kiểm tra webhook + counter Alertmanager không lỗi; không thể chụp lại nội dung channel bằng API webhook).
6. Phục hồi: `kubectl -n lab3-app set env deployment/api-gateway FAIL_RATE=0`; chờ rollout; rule trở lại `inactive`, Alertmanager active alerts rỗng. Alertmanager gửi `[RESOLVED] NT548Lab3AppHighErrorRate (warning)` lúc 17:18:14 UTC (00:18:14 ngày 19/12 giờ Việt Nam) tới email; ảnh [`email-resolved.png`](docs/evidence/email-resolved.png). Với tiến trình Alertmanager hiện tại sau lần nạp cấu hình cuối, metric lúc Firing là `notifications_total{integration="email"} 1`, `...slack 1`, sau resolved tăng lên 2 mỗi integration, toàn bộ failures = 0. Đã kiểm tra cuối cùng app trở lại khỏe: `GET /api/products` = 200, 4/4 app target UP, mọi rule inactive. Ngoài ra đã thử scale `catalog-service` về 0: `NT548Lab3AppDown` chuyển `pending` → `firing` với label `deployment=catalog-service`, `namespace=lab3-app`, value=0; scale lại 1 thì rule inactive.
7. Trước khi kết thúc, chạy lại tải lành mạnh 6 rps × 180 giây (1.080 request, 864 HTTP 200 + 216 HTTP 201) để chụp dashboard trạng thái bình thường; `FAIL_RATE=0`, `SLOW_MS=0`, mọi deployment available.

**Ghi chú về `FAIL_RATE`:** đây là cơ chế fault-injection có chủ đích trong ứng dụng mẫu (env mặc định 0), chỉ phục vụ kiểm thử cảnh báo. Không phải lỗi phát sinh ngoài ý muốn; probe tách biệt để Kubernetes không restart Pod và metric `up` vẫn 1 trong khi rule error-rate phát hiện lỗi nghiệp vụ. `SLOW_MS` tương tự dùng cho kịch bản latency nếu muốn diễn tập rule p95.

## 8. Danh mục minh chứng

Toàn bộ nằm trong [`docs/evidence/`](docs/evidence/); ảnh PNG đã được chụp trực tiếp từ Prometheus/Grafana/Alertmanager thật qua HTTPS hoặc render từ nội dung email thật nhận qua IMAP (không chỉnh sửa nội dung).

| Câu | File minh chứng chính | Nội dung |
| :---: | :--- | :--- |
| 1 | [`verify-output.txt`](docs/evidence/verify-output.txt) | 13 PASS; Helm releases, pod Ready, versions; values file ([`monitoring/kube-prometheus-stack-values.yaml`](monitoring/kube-prometheus-stack-values.yaml)) không chứa token/mật khẩu |
| 2 | [`tls-https-verification.txt`](docs/evidence/tls-https-verification.txt), [`certs/`](docs/evidence/certs/), 3 ảnh Grafana/Prometheus/Alertmanager UI | SAN từng host, hạn 18/03/2027, curl tin cert `ssl_verify_result=0`, HTTP 200 cho `/-/ready` Prometheus/Alertmanager và `/api/health` Grafana |
| 3 | [`prometheus-targets-app-up.png`](docs/evidence/prometheus-targets-app-up.png), [`prometheus-app-targets.json`](docs/evidence/prometheus-app-targets.json) | Nhóm `serviceMonitor/monitoring/lab3-app-monitor/0` hiển thị 4/4 UP: `api-gateway` ×2, `catalog-service`, `orders-service`, namespace `lab3-app`, endpoint `http-metrics`, Job lấy từ label `app.kubernetes.io/name`; ServiceMonitor ([`monitoring/servicemonitor-app.yaml`](monitoring/servicemonitor-app.yaml)) có label `release` |
| 4 | [`prometheus-alerts-firing.png`](docs/evidence/prometheus-alerts-firing.png) (rule Firing), [`alertmanager-firing.png`](docs/evidence/alertmanager-firing.png) (receiver `lab3-slack-email`, active alert), [`grafana-app-metrics-firing.png`](docs/evidence/grafana-app-metrics-firing.png) (5xx 100%, HTTP 500), [`email-firing.png`](docs/evidence/email-firing.png), [`email-resolved.png`](docs/evidence/email-resolved.png), [`alertmanager-delivery-metrics.txt`](docs/evidence/alertmanager-delivery-metrics.txt), [`alertmanager-delivery-metrics-resolved.txt`](docs/evidence/alertmanager-delivery-metrics-resolved.txt), raw `.eml`/`.json`/`.html` | Firing → Alertmanager → Slack/Email, zero failures; resolved gửi tiếp; rule definition [`monitoring/prometheus-rules.yaml`](monitoring/prometheus-rules.yaml); raw API [`prometheus-rules-firing.json`](docs/evidence/prometheus-rules-firing.json), [`alertmanager-alerts-firing.json`](docs/evidence/alertmanager-alerts-firing.json) |
| 5 | [`grafana-namespace-overview.png`](docs/evidence/grafana-namespace-overview.png), [`grafana-app-metrics-normal.png`](docs/evidence/grafana-app-metrics-normal.png) | 4 panel namespace với biến lọc All; 5 panel app với traffic lành mạnh, error 0%, replica available = desired; JSON + ConfigMap trong [`monitoring/dashboards/`](monitoring/dashboards/) và [`monitoring/dashboards-configmaps.yaml`](monitoring/dashboards-configmaps.yaml) |

Lưu ý bằng chứng Slack: do Incoming Webhook chỉ cho gửi (không đọc lại lịch sử), không có ảnh chụp channel được tạo tự động. Bằng chứng khách quan đã lưu là phản hồi HTTP 200 `ok` của Slack webhook khi kiểm tra kết nối, `alertmanager_notifications_total{integration="slack"}` tăng từ 1 lúc Firing lên 2 sau resolved (tiến trình Alertmanager hiện tại) và toàn bộ `alertmanager_notifications_failed_total{integration="slack",reason=...}` đều 0. Email có thể đọc lại qua IMAP nên có cả ảnh nội dung, header và file `.eml` thực tế. Người dùng có thể mở channel Slack để xem trực tiếp các tin đã gửi.

## 9. Kiểm thử tự động và bảo mật

```powershell
python -m pytest apps/services tests -q
# 25 passed, 1 warning (StarletteDeprecationWarning từ dependency upstream)
```

- **14 unit tests:** catalog trả sản phẩm/lọc, orders validate product & tạo đơn, gateway proxy & trạng thái, metrics route/status, failure injection, `/health` `/ready` độc lập khỏi `FAIL_RATE`; unhandled exception trả 500 `INTERNAL_ERROR` và vẫn được ghi `http_requests_total{status="500"}` kèm histogram.
- **11 static tests:** values an toàn, đúng selector `release`, externalUrl HTTPS, đủ 3 Ingress khác hostname + cert-manager annotation, Cilium bật Ingress/kube-proxy replacement, 4 alert rule tên duy nhất đủ trường, AppDown dùng replicas_available + rule error/latency loại probe `/health|/ready`, template Alertmanager group_by/equal theo namespace/job và chỉ in Namespace khi có, dashboard JSON có panel/không dùng default + ConfigMap khớp nội dung, script không hardcode secret.
- **Quét bí mật:** đã kiểm tra toàn bộ file repo không chứa Slack webhook token hay SMTP app-password thật; `.gitignore` chặn `.env`, `.secrets/`, `*.rendered.yaml`, `*.log`, `.venv`. Secret thật chỉ tạo bằng `kubectl` từ biến môi trường/Read-Host; không có trong lịch sử commit. Các file evidence `.eml/.json` chỉ là nội dung alert (không chứa credential); certificate trong `docs/evidence/certs` là **public cert**, không có `tls.key`.

## 10. Khắc phục sự cố / giới hạn đã biết

- **Cilium Ingress trả 503/không có địa chỉ hoặc Envoy log `kube-proxy-replacement` disabled:** phải `kubeProxyReplacement: "true"` và `k8sServiceHost` đúng Node InternalIP; sau khi sửa values cần `helm upgrade` (bản cài đầu đã gặp lỗi này). Kiểm tra `kubectl -n kube-system get pods` (cilium, cilium-envoy, cilium-operator), `kubectl -n kube-system logs ds/cilium --since=10m`.
- **Alertmanager Pod CrashLoop sau khi cài:** operator v0.95 không nhận `alertmanagerSpec.alertmanagerConfiguration.name` trỏ tới Secret thường. Dùng `alertmanagerSpec.configSecret: lab3-alertmanager-config` (Secret thường, key `alertmanager.yaml`), đúng như values hiện tại.
- **`kube-prometheus-stack` có các target control-plane DOWN (etcd/scheduler/controller-manager):** do minikube chạy control plane dạng static Pod trên Docker không expose các port metrics đó. Đây không phải lỗi của app; app targets 4/4 UP. Đã tắt `defaultRules.create` để không produce cảnh báo Watchdog/TargetDown không liên quan; rule Lab 3 lọc `namespace="lab3-app"`.
- **Port-forward chết sau `kubectl set env`/rollout:** kubectl port-forward gắn với Pod; sau rollout hãy chạy lại lệnh. Trong lúc làm lab đã gặp và khởi động lại các port-forward gateway/Alertmanager.
- **Grafana panel trống vài giây ngay sau đăng nhập:** frontend Grafana 13 cần thêm thời gian tải datasource/panel; chờ legend hiện hoặc refresh. Đây là delay hiển thị, không phải lỗi query; API/log `status=ok` và dữ liệu trả về bình thường (ảnh evidence chụp sau khi legend hiện).
- **Dashboard namespace dùng tên label cũ `container`:** cAdvisor trên Kubernetes 1.37 không phát label `container` cho các series này; query đã bỏ lọc `container!=""` và dùng `namespace=~"$namespace"`; các series CPU/RAM/pod/phase đã trả dữ liệu thực tế. Khi nâng cấp cluster cần rà lại tên label.
- **Không xoá kube-proxy DaemonSet mặc định của minikube:** Cilium vẫn chạy kubeProxyReplacement true và Envoy phục vụ Ingress; giữ kube-proxy để tránh ảnh hưởng hệ thống minikube. Đây là lựa chọn phạm vi lab, không ảnh hưởng yêu cầu.
- **Slack không có ảnh read-back:** xem mục 8; nếu cần screenshot channel, mở Slack sau khi chạy lại kịch bản demo ở mục 7 và chụp tin nhắn.
- **Bảo mật phạm vi lab:** Prometheus/Alertmanager/Grafana đang được publish qua Cilium Ingress không có lớp xác thực phía trước; Kubernetes Secret là base64 thường, chưa bật KMS, chưa có NetworkPolicy/CiliumNetworkPolicy cho `lab3-app`/`monitoring`. Đây là các giới hạn có chủ đích của môi trường học tập local (TLS self-signed theo yêu cầu đề), **không dùng nguyên trạng cho production**. Khi nâng cấp: đặt auth/OIDC hoặc IP allowlist ở Ingress, không expose NodePort ra ngoài, thêm NetworkPolicy, dùng External Secrets/Sealed Secrets/Vault + mã hoá at rest, pin image theo digest và quét lỗ hổng.
- **Link cảnh báo trong email:** `externalUrl` đã đặt canonical `https://prometheus.lab3.test` / `https://alertmanager.lab3.test`, không còn là DNS nội bộ cluster. Khi chạy local qua tunnel minikube ở cổng ngẫu nhiên, cần map hostname về 127.0.0.1 và dùng đúng cổng (override `externalUrl` theo cổng hoặc đưa về 443 bằng reverse proxy) thì link mới mở được; đây là giới hạn của tên miền lab, không phải lỗi hệ thống.
- **Credential cá nhân:** mọi webhook Slack/app password Gmail từng được gửi qua chat hoặc kênh không được mã hoá phải được thu hồi và xoay vòng; repo chỉ chứa placeholder và không chứa secret thật.

## 11. Dọn dẹp

Chỉ xoá profile minikube của Lab 3, không đụng Docker container khác:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/cleanup.ps1 -Force
```
(`minikube delete -p lab3-cluster`). Image host `lab3/*` và Helm repo cache còn lại có thể xoá thủ công nếu muốn. Không chạy lệnh này trước khi cần xem lại minh chứng/ghi hình báo cáo.

## 12. Tài liệu tham khảo

- Đề bài: `NT548-BaiTapThucHanh-03.pdf` — Bài tập thực hành 03, Khoa Mạng máy tính và Truyền thông, Trường Đại học Công nghệ Thông tin.
- [Prometheus Operator — kube-prometheus-stack chart](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack)
- [Prometheus alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/) và [PromQL](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Alertmanager configuration](https://prometheus.io/docs/alerting/latest/configuration/) — Slack / email receivers, templates, `send_resolved`
- [cert-manager documentation](https://cert-manager.io/docs/) — SelfSigned ClusterIssuer, Ingress `cert-manager.io/cluster-issuer`
- [Cilium Ingress Controller](https://docs.cilium.io/en/stable/network/servicemesh/ingress/) — Envoy Ingress, kube-proxy replacement, NodePort/loadbalancer
- [Grafana provisioning dashboards via ConfigMap sidecar](https://grafana.com/docs/grafana/latest/administration/provisioning/#dashboards)
- [FastAPI](https://fastapi.tiangolo.com/), [prometheus-client](https://github.com/prometheus/client_python)
