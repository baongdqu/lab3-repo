# Lab 3 - NT548

**Xây dựng hệ thống giám sát cho ứng dụng microservices trên Kubernetes với Prometheus, Grafana và Alertmanager**

- **Môn học:** Công nghệ DevOps và ứng dụng (`NT548.R11` — HK1, 2026–2027)
- **Giảng viên hướng dẫn:** ThS. Lê Anh Tuấn
- **Nhóm:** Nhóm 1
- **Trạng thái:** 🚧 Đang triển khai — repo mới được khởi tạo

## Thành viên thực hiện

| STT | Họ và tên | MSSV | GitHub |
| :---: | :--- | :---: | :--- |
| 1 | Nguyễn Duy Quốc Bảo | 23520119 | [@baongdqu](https://github.com/baongdqu) |
| 2 | Nguyễn Hùng Cường | 23520201 | [@NguyenHungCuongg](https://github.com/NguyenHungCuongg) |
| 3 | Cao Văn Tài | 22521269 | [@gooderday1805](https://github.com/gooderday1805) |
| 4 | Hồ Minh Đạt | 23520246 | [@senkochi](https://github.com/senkochi) |

## Mục tiêu

Xây dựng hệ thống giám sát cho ứng dụng microservices chạy trên Kubernetes, sử dụng
**Prometheus**, **Grafana** và **Alertmanager**. Ứng dụng gồm tối thiểu 3 dịch vụ, có ít nhất
1 dịch vụ expose metrics tại `/metrics` (số lượng request, mã trạng thái HTTP, độ trễ).

## Yêu cầu thực hành

- [ ] **1. Helm — `kube-prometheus-stack`:** triển khai Prometheus, Alertmanager, Grafana, Node Exporter
  và kube-state-metrics vào namespace `monitoring`; lưu cấu hình trong `values.yaml` (không chứa
  token/mật khẩu), ghi rõ phiên bản chart.
- [ ] **2. cert-manager + Ingress TLS:** cài cert-manager, tạo `ClusterIssuer` self-signed; tạo
  Ingress dùng ingress controller Cilium (`ingressClassName: cilium`) cho Prometheus, Alertmanager
  và Grafana qua HTTPS, mỗi giao diện một hostname.
- [ ] **3. ServiceMonitor:** Prometheus thu thập metrics từ ứng dụng; ServiceMonitor được Prometheus
  chọn (qua label `release`); Service của ứng dụng có port được đặt tên; target ở trạng thái `UP`.
- [ ] **4. Alert rules + Alertmanager:** tối thiểu 3 `PrometheusRule` (tên riêng, không trùng rule có sẵn
  của chart; ít nhất 1 rule cho ứng dụng), mỗi rule có `expr`, `for`, `labels.severity`, `annotations`
  (`summary`, `description`). Alertmanager gửi cảnh báo qua **Slack** và **Email**; token/mật khẩu lưu
  trong Kubernetes Secret, không ghi vào `values.yaml`. Minh chứng alert chuyển `Firing` và gửi được
  thông báo.
- [ ] **5. Grafana dashboards:** tự xây dựng dashboard Grafana (không dùng lại dashboard có sẵn của chart)
  hiển thị CPU, RAM, số lượng Pod và trạng thái Pod theo namespace, có biến lọc namespace; bổ sung
  dashboard riêng cho ứng dụng với tối thiểu 4 panel (request rate, error rate, latency, số replica).
  Lưu cả hai dashboard dạng JSON và nạp vào Grafana qua ConfigMap.

## Cấu trúc dự kiến

```
.
├── README.md
├── apps/                 # Ứng dụng microservices (tối thiểu 3 dịch vụ)
├── monitoring/
│   ├── values.yaml       # Helm values cho kube-prometheus-stack
│   ├── dashboards/       # Dashboard Grafana dạng JSON
│   ├── configmaps/       # ConfigMap nạp dashboard vào Grafana
│   ├── rules/            # PrometheusRule
│   ├── servicemonitor/   # ServiceMonitor
│   └── alertmanager/     # Cấu hình Alertmanager (Slack + Email)
├── platform/
│   ├── cert-manager/     # ClusterIssuer self-signed
│   ├── ingress/          # Ingress TLS (Cilium) cho Prometheus, Alertmanager, Grafana
│   └── secrets/          # Mẫu Secret (không chứa giá trị thật)
├── scripts/              # Script cài đặt và kiểm thử
└── docs/                 # Báo cáo và hình ảnh minh chứng triển khai
```

## Nguyên tắc bảo mật

- Không commit token Slack, mật khẩu SMTP/Email hay bất kỳ secret nào vào repository.
- Secret chỉ được tạo trực tiếp trên cluster (Kubernetes Secret) hoặc mã hoá bằng công cụ phù hợp.
- Các file mẫu trong repo chỉ chứa placeholder, không chứa giá trị thật.

## Tài liệu tham khảo

- Đề bài: `NT548-BaiTapThucHanh-03.pdf` — Bài tập thực hành 03, Khoa Mạng máy tính và Truyền thông,
  Trường Đại học Công nghệ Thông tin.
- [Prometheus Operator — kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack)
- [cert-manager documentation](https://cert-manager.io/docs/)
- [Cilium Ingress Controller](https://docs.cilium.io/en/stable/network/servicemesh/ingress/)
