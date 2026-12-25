
# Grafana Monitoring Stack — Complete Documentation

## 1. Project Overview

This project contains a complete monitoring and observability
stack built with Docker Compose.

Services:

- Grafana
- Prometheus
- Loki
- Grafana Alloy
- cAdvisor
- Nginx Prometheus Exporter
- PostgreSQL Exporter
- Blackbox Exporter

Main purposes:

- Monitor server resources.
- Monitor Docker containers.
- Monitor Nginx.
- Monitor PostgreSQL.
- Monitor HTTP/HTTPS endpoints.
- Collect and search application logs.
- Create alerts for critical problems.

---

## 2. Architecture

```text
                    SERVER
                      |
        +-------------+-------------+
        |             |             |
      Nginx        Docker        PostgreSQL
        |             |             |
        v             v             v
  Nginx Exporter   cAdvisor    Postgres Exporter
        |             |             |
        +-------------+-------------+
                      |
                      v
                 PROMETHEUS
                      |
                PromQL / Metrics
                      |
                      v
                   GRAFANA
                      |
             Dashboards / Alerts


 Docker Containers
        |
        v
      Alloy
        |
        v
       Loki
        |
        v
     Grafana


 External Website
        |
        v
  Blackbox Exporter
        |
        v
     Prometheus
```

---

## 3. Service Responsibilities

### Grafana

Purpose:
- Visualize metrics.
- Create dashboards.
- Configure alerts.
- Explore logs.

Port:
3005

Open:
http://localhost:3005

### Prometheus

Purpose:
- Collect metrics from exporters.
- Store time-series data.
- Execute PromQL queries.
- Evaluate alert rules.

Port:
9090

Open:
http://localhost:9090

Retention:
30 days.

### cAdvisor

Purpose:
Monitor Docker containers.

Metrics:
- CPU usage
- Memory usage
- Network traffic
- Container resource usage

### Nginx Exporter

Purpose:
Collect Nginx metrics.

Source:
http://host.docker.internal:8081/stub_status

### PostgreSQL Exporter

Purpose:
Monitor PostgreSQL.

Metrics:
- Connections
- Transactions
- Database activity
- Locks

### Blackbox Exporter

Purpose:
Monitor external endpoints.

Checks:
- HTTP
- HTTPS
- DNS
- TCP
- ICMP (if configured and permitted)

### Loki

Purpose:
Store and search logs.

### Alloy

Purpose:
Collect Docker logs and send them to Loki.

---

## 4. What Are P1, P2 and P3?

P1, P2 and P3 are incident priority levels.

They are not automatic Grafana defaults.
We define them through alert rules and labels.

### P1 — Critical

Highest priority.

Examples:
- Website is completely unavailable.
- Production application is down.
- Main database is unavailable.
- Critical service has stopped.
- Most users cannot access the application.

Action:
Investigate immediately.

### P2 — High

Serious degradation.

Examples:
- CPU usage is critically high.
- Memory usage is almost exhausted.
- API response time is very high.
- Database connections are close to the limit.
- Disk space is running low.

Action:
Investigate and resolve as soon as possible.

### P3 — Warning

Early warning.

Examples:
- Disk usage reaches 75%.
- CPU usage is above normal.
- Memory usage is increasing.
- SSL certificate is expiring soon.
- Non-critical errors are increasing.

Action:
Monitor and plan corrective maintenance.

### Priority Table

| Priority | Severity | Meaning |
|----------|----------|---------|
| P1 | Critical | Service unavailable |
| P2 | High | Serious degradation |
| P3 | Warning | Potential problem |

Priority definitions can differ between organizations.
Always define your team's incident response policy.

---

## 5. How Prometheus Works

Prometheus periodically scrapes exporter endpoints.

Example:

```text
Prometheus
    |
    +---- cAdvisor
    |
    +---- Nginx Exporter
    |
    +---- PostgreSQL Exporter
    |
    +---- Blackbox Exporter
```

Prometheus configuration file:

prometheus/prometheus.yml

Prometheus uses scrape_configs to define targets.

Example:

```yaml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: prometheus
    static_configs:
      - targets:
          - localhost:9090
```

Other targets must be configured according to
the actual Docker service names and exporter ports.

Check targets:

http://localhost:9090/targets

---

## 6. Useful PromQL Queries

### 6.1 Check All Targets

```promql
up
```

1 = UP
0 = DOWN

### 6.2 CPU Usage

Example for Docker containers:

```promql
rate(container_cpu_usage_seconds_total[5m])
```

This calculates CPU usage rate.

### 6.3 Memory Usage

```promql
container_memory_working_set_bytes
```

Shows memory usage in bytes.

Convert to GB:

```promql
container_memory_working_set_bytes / 1024 / 1024 / 1024
```

### 6.4 Network Receive

```promql
rate(container_network_receive_bytes_total[5m])
```

### 6.5 Network Transmit

```promql
rate(container_network_transmit_bytes_total[5m])
```

### 6.6 HTTP Availability

When Blackbox Exporter is configured:

```promql
probe_success
```

1 = successful probe
0 = failed probe

### 6.7 HTTP Response Time

```promql
probe_duration_seconds
```

### 6.8 PostgreSQL Connections

```promql
pg_stat_activity_count
```

The exact available metric depends on exporter configuration.

---

## 7. Alert Rules

Prometheus alert rules are written in YAML.

Create directory:

```bash
mkdir -p prometheus
mkdir -p prometheus/rules
```

Create file:

```bash
nano prometheus/rules/alerts.yml
```

Example rules:

```yaml
groups:
  - name: infrastructure-alerts
    rules:

      # P1: Monitoring target is down
      - alert: MonitoringTargetDown
        expr: up == 0
        for: 2m
        labels:
          priority: P1
          severity: critical
        annotations:
          summary: "Monitoring target is down"
          description: "A Prometheus target is unavailable."

      # P2: Container memory usage is high
      - alert: ContainerMemoryHigh
        expr: |
          (
            container_memory_working_set_bytes
            /
            container_spec_memory_limit_bytes
          ) > 0.90
          and
          container_spec_memory_limit_bytes > 0
        for: 5m
        labels:
          priority: P2
          severity: high
        annotations:
          summary: "Container memory usage is high"
          description: "Container memory usage is above 90%."

      # P3: Container CPU usage is elevated
      - alert: ContainerCPUWarning
        expr: |
          sum by (name) (
            rate(container_cpu_usage_seconds_total[5m])
          ) > 0.70
        for: 10m
        labels:
          priority: P3
          severity: warning
        annotations:
          summary: "Container CPU usage is elevated"
          description: "Container CPU usage needs investigation."
```

IMPORTANT:

These are example rules, not universal production thresholds.

The P2 memory expression requires valid container memory limits.
The P3 CPU threshold is an example and must be adjusted
for your CPU count and workload.

The P1 rule above treats every down target as critical.
In production, distinguish critical services from optional targets.

---

## 8. Connect Alert Rules to Prometheus

Open:

prometheus/prometheus.yml

Add:

```yaml
rule_files:
  - /etc/prometheus/rules/*.yml
```

Mount the rules directory in docker-compose.yml:

```yaml
volumes:
  - ./prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro
  - ./prometheus/targets:/etc/prometheus/targets:ro
  - ./prometheus/rules:/etc/prometheus/rules:ro
  - prometheus_data:/prometheus
```

Restart Prometheus:

```bash
docker compose restart prometheus
```

Check:

http://localhost:9090/alerts

---

## 9. Grafana Datasources

Open Grafana:

http://localhost:3005

Login with credentials from .env.

Add Prometheus datasource:

1. Open Connections.
2. Open Data sources.
3. Click Add data source.
4. Select Prometheus.
5. Set URL:

```text
http://prometheus:9090
```

6. Click Save & Test.

Important:

Inside Docker, use the service name and internal port.
Do not use localhost:9090 from the Grafana container.

Add Loki datasource:

1. Open Connections.
2. Open Data sources.
3. Select Loki.
4. Set URL:

```text
http://loki:3100
```

5. Click Save & Test.

---

## 10. Grafana Dashboards

Recommended dashboards:

### Infrastructure Dashboard

Panels:
- CPU Usage
- Memory Usage
- Disk Usage
- Network Traffic
- Server Availability

### Docker Dashboard

Panels:
- Container CPU
- Container Memory
- Container Network
- Container Status

### Nginx Dashboard

Panels:
- Active Connections
- Requests
- Reading Connections
- Writing Connections
- Waiting Connections

### PostgreSQL Dashboard

Panels:
- Active Connections
- Database Activity
- Transactions
- Locks

### Blackbox Dashboard

Panels:
- HTTP Availability
- Response Time
- SSL Certificate Expiration
- DNS Availability

### Logs Dashboard

Use Loki datasource.

Example LogQL:

```logql
{container="nginx"}
```

---

## 11. Alerting in Grafana

Grafana Alerting can manage notification policies
and alert destinations.

Steps:

1. Open Alerting.
2. Open Alert rules.
3. Review available rules.
4. Open Contact points.
5. Configure notification destination.
6. Open Notification policies.
7. Route alerts by priority.

Example routing logic:

```text
P1 -> Immediate notification
P2 -> High priority notification
P3 -> Warning notification
```

Possible notification channels:

- Email
- Telegram (through an appropriate integration)
- Slack
- Webhook

Important:

Prometheus rule evaluation and Grafana-managed alert rules
are separate alerting approaches.

Avoid creating duplicate alerts without a clear reason.

---

## 12. Docker Management Commands

Start all services:

```bash
docker compose up -d
```

Stop all services:

```bash
docker compose down
```

Restart a service:

```bash
docker compose restart grafana
```

View running containers:

```bash
docker compose ps
```

View all logs:

```bash
docker compose logs -f
```

View Grafana logs:

```bash
docker compose logs -f grafana
```

View Prometheus logs:

```bash
docker compose logs -f prometheus
```

View Loki logs:

```bash
docker compose logs -f loki
```

Check container resources:

```bash
docker stats
```

Validate Compose:

```bash
docker compose config
```

---

## 13. Troubleshooting

### Grafana is not opening

Check:

```bash
docker compose ps
docker compose logs grafana
```

### Prometheus target is DOWN

Open:

http://localhost:9090/targets

Check:
- Target address
- Exporter status
- Docker network
- Exporter logs

### Loki logs are not appearing

Check:

```bash
docker compose logs alloy
docker compose logs loki
```

Verify:
- Alloy configuration
- Loki URL
- Docker socket access
- Log labels

### PostgreSQL metrics are missing

Check:

```bash
docker compose logs postgres_exporter
```

Verify:
- PostgreSQL connectivity
- Monitor user permissions
- Password
- PostgreSQL exporter configuration

### Nginx metrics are missing

Check:

```bash
curl http://localhost:8081/stub_status
```

Verify:
- Nginx stub_status configuration
- Exporter scrape URI
- Host connectivity

---

## 14. Important Security Notes

1. Do not expose Prometheus publicly without authentication
   and network restrictions.

2. Do not expose Grafana directly without proper security.

3. Store passwords in .env.

4. Never commit .env to Git.

5. Use a dedicated PostgreSQL monitoring user.

6. Restrict Docker socket access.

7. Review cAdvisor privileged permissions.

8. Configure backups for persistent volumes.

9. Configure retention policies for metrics and logs.

---

## 15. Complete Rebuild Procedure

Clone or enter the project directory.

Check files:

```bash
ls -la
```

Validate Docker Compose:

```bash
docker compose config
```

Start the stack:

```bash
docker compose up -d
```

Check containers:

```bash
docker compose ps
```

Check logs:

```bash
docker compose logs -f
```

Open:

Grafana:
http://localhost:3005

Prometheus:
http://localhost:9090

Check Prometheus targets:

http://localhost:9090/targets

Add datasources in Grafana.

Import or create dashboards.

Configure alert rules.

Test alerts.

Verify that notifications work.

---

## 16. Final Checklist

- [ ] Docker Compose is valid.
- [ ] All containers are running.
- [ ] Prometheus is accessible.
- [ ] All required targets are UP.
- [ ] Grafana is accessible.
- [ ] Prometheus datasource works.
- [ ] Loki datasource works.
- [ ] Docker metrics are visible.
- [ ] Nginx metrics are visible.
- [ ] PostgreSQL metrics are visible.
- [ ] Blackbox probes work.
- [ ] Alloy collects logs.
- [ ] Loki receives logs.
- [ ] P1 alerts are configured.
- [ ] P2 alerts are configured.
- [ ] P3 alerts are configured.
- [ ] Notification channels work.
- [ ] Persistent volumes are configured.
- [ ] Secrets are not committed to Git.

---

## 17. Key Concepts to Remember

Prometheus = Metrics collection and storage.

Grafana = Visualization and alert management.

Loki = Log storage.

Alloy = Log collection and forwarding.

cAdvisor = Docker container metrics.

Nginx Exporter = Nginx metrics.

Postgres Exporter = PostgreSQL metrics.

Blackbox Exporter = Endpoint availability checks.

PromQL = Query language for metrics.

LogQL = Query language for logs.

Alert Rules = Conditions that trigger alerts.

P1 = Critical incident.

P2 = High priority incident.

P3 = Warning / Medium priority incident.

---

## 18. Project Goal

The final goal is to build a monitoring system that can:

1. Detect service failures.
2. Detect resource problems.
3. Monitor application availability.
4. Collect application logs.
5. Visualize infrastructure metrics.
6. Send notifications when incidents occur.
7. Help engineers identify and resolve problems.
