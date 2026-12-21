# Monitoring stack: Grafana + Prometheus + Loki + Telegram alert

Bu qo'llanma production serverda monitoring tizimini **0 dan qayta sozlash** uchun.
Bir marta tushuntirilgan narsa keyingi bo'limlarda "yuqoridagidek" deb yoziladi.

---

## 0. Umumiy tuzilma

```
[Server / DB / Konteyner / Sayt] -> [Exporter] -> [Prometheus] -> [Grafana] -> [Telegram]
                    loglar -> [Alloy] -> [Loki] ----------------^
```

| Komponent | Vazifasi |
|---|---|
| node_exporter | Server: CPU, RAM, disk, tarmoq |
| postgres_exporter | PostgreSQL metrikalari |
| cAdvisor | Docker konteyner CPU/RAM/restart (muammo bor, 14-bo'limga qarang) |
| blackbox_exporter | Saytlar: ishlayaptimi, tezlik, SSL |
| Prometheus | Metrikalarni yig'ib saqlaydi (30 kun) |
| Loki + Alloy | Konteyner loglari |
| Grafana | Dashboard va alert |

Papka tuzilmasi:

```
~/monitoring/
├── docker-compose.yml
├── .env
├── prometheus/
│   ├── prometheus.yml
│   └── targets/
│       └── sites.yml
├── loki/loki.yml
└── alloy/config.alloy
```

---

## 1. Docker o'rnatish

```bash
sudo apt update && sudo apt install -y ca-certificates curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
# logout/login qiling, keyin:
docker compose version
```

```bash
mkdir -p ~/monitoring/{prometheus/targets,loki,alloy} && cd ~/monitoring
```

---

## 2. PostgreSQL'da monitoring user

`sudo -u postgres psql` ichida:

```sql
CREATE USER monitor WITH PASSWORD 'KUCHLI_PAROL';
GRANT pg_monitor TO monitor;
```

`pg_monitor` faqat o'qish huquqi beradi (least privilege).

PostgreSQL **xostda** (Docker'siz) bo'lsa:
- `postgresql.conf`: `listen_addresses` ga Docker bridge IP'ni qo'shing (`172.17.0.1`)
- `pg_hba.conf`: `host all monitor 172.16.0.0/12 scram-sha-256`
- `sudo systemctl restart postgresql`
- Portni internetga **ochmang**.

Parol generatsiya qilish (maxsus belgilarsiz):

```bash
openssl rand -base64 24 | tr -d '/+='
```

---

## 3. `.env` fayli

Parol `CREATE USER` dagi bilan **bir xil** bo'lishi kerak.

```bash
cat > .env <<'EOF'
GF_SECURITY_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=BU_YERGA_KUCHLI_PAROL
PG_MONITOR_PASSWORD=KUCHLI_PAROL
GF_SERVER_ROOT_URL=https://grafana.domen.uz
EOF
chmod 600 .env
```

`.env` ni Git'ga **qo'shmang**. Bo'sh o'zgaruvchi jim holda bo'sh qiymat bo'ladi, shuning uchun tekshiring:

```bash
docker compose config | grep -E "GF_|DATA_SOURCE"
```

---

## 4. `docker-compose.yml`

```yaml
services:
  prometheus:
    image: prom/prometheus:v2.55.1
    restart: unless-stopped
    ports:
      - "127.0.0.1:9090:9090"
    volumes:
      - ./prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - ./prometheus/targets:/etc/prometheus/targets:ro
      - prometheus_data:/prometheus
    command:
      - --config.file=/etc/prometheus/prometheus.yml
      - --storage.tsdb.retention.time=30d
    networks: [monitoring]

  node_exporter:
    image: prom/node-exporter:v1.8.2
    restart: unless-stopped
    pid: host
    volumes:
      - /:/host:ro,rslave
    command:
      - --path.rootfs=/host
    networks: [monitoring]

  cadvisor:
    image: gcr.io/cadvisor/cadvisor:v0.52.1   # 14-bo'limga qarang
    restart: unless-stopped
    privileged: true
    devices:
      - /dev/kmsg
    volumes:
      - /:/rootfs:ro
      - /var/run:/var/run:ro
      - /sys:/sys:ro
      - /var/lib/docker/:/var/lib/docker:ro
    networks: [monitoring]

  blackbox:
    image: prom/blackbox-exporter:v0.25.0
    restart: unless-stopped
    networks: [monitoring]

  postgres_exporter:
    image: prometheuscommunity/postgres-exporter:v0.15.0
    restart: unless-stopped
    environment:
      DATA_SOURCE_NAME: "postgresql://monitor:${PG_MONITOR_PASSWORD}@host.docker.internal:5432/postgres?sslmode=disable"
    extra_hosts:
      - "host.docker.internal:host-gateway"
    networks: [monitoring]

  loki:
    image: grafana/loki:3.3.2
    restart: unless-stopped
    command: -config.file=/etc/loki/loki.yml
    volumes:
      - ./loki/loki.yml:/etc/loki/loki.yml:ro
      - loki_data:/loki
    networks: [monitoring]

  alloy:
    image: grafana/alloy:v1.5.1
    restart: unless-stopped
    command: run --server.http.listen-addr=0.0.0.0:12345 --storage.path=/var/lib/alloy/data /etc/alloy/config.alloy
    volumes:
      - ./alloy/config.alloy:/etc/alloy/config.alloy:ro
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - alloy_data:/var/lib/alloy/data
    networks: [monitoring]

  grafana:
    image: grafana/grafana:11.3.0
    restart: unless-stopped
    ports:
      - "127.0.0.1:3005:3000"      # faqat serverning o'zidan; domen Nginx orqali
    environment:
      GF_SECURITY_ADMIN_USER: ${GF_SECURITY_ADMIN_USER}
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_ADMIN_PASSWORD}
      GF_USERS_ALLOW_SIGN_UP: "false"
      GF_SERVER_ROOT_URL: ${GF_SERVER_ROOT_URL}
    volumes:
      - grafana_data:/var/lib/grafana
    networks: [monitoring]

volumes:
  prometheus_data:
  grafana_data:
  loki_data:
  alloy_data:

networks:
  monitoring:
```

**Port qoidasi:** `"127.0.0.1:3005:3000"` = `[IP]:[xost porti]:[konteyner porti]`. Faqat chap raqamni o'zgartirasiz.
Hamma portni `127.0.0.1` ga bog'lang. `"3000:3000"` yozilsa, Docker UFW'ni aylanib o'tib portni internetga ochadi.

---

## 5. `prometheus/prometheus.yml`

```yaml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: prometheus
    static_configs:
      - targets: ['localhost:9090']

  - job_name: node
    static_configs:
      - targets: ['node_exporter:9100']

  - job_name: postgres
    static_configs:
      - targets: ['postgres_exporter:9187']

  - job_name: cadvisor
    static_configs:
      - targets: ['cadvisor:8080']

  - job_name: loki
    static_configs:
      - targets: ['loki:3100']

  - job_name: alloy
    static_configs:
      - targets: ['alloy:12345']

  - job_name: sites
    metrics_path: /probe
    params:
      module: [http_2xx]
    file_sd_configs:
      - files:
          - /etc/prometheus/targets/sites.yml
        refresh_interval: 1m
    relabel_configs:
      - source_labels: [__address__]
        target_label: __param_target
      - source_labels: [__param_target]
        target_label: instance
      - target_label: __address__
        replacement: blackbox:9115
```

**Yo'llar haqida:** `prometheus.yml` ni konteyner o'qiydi, shuning uchun u yerda **konteyner ichidagi** yo'l (`/etc/prometheus/...`) yoziladi. Terminalda esa serverdagi yo'l (`~/monitoring/...`). Ikkalasi volume orqali bog'langan.

### `prometheus/targets/sites.yml` (saytlar ro'yxati)

```yaml
- targets:
    - https://domen1.uz
    - https://api.domen1.uz
  labels:
    env: prod
```

Yangi sayt qo'shish: faqat shu faylga qator qo'shing. 1 daqiqada Prometheus o'zi ko'radi, restart kerak emas.

---

## 6. Loki va Alloy

### `loki/loki.yml`

```yaml
auth_enabled: false

server:
  http_listen_port: 3100

common:
  instance_addr: 127.0.0.1
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory

schema_config:
  configs:
    - from: 2024-01-01
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h

limits_config:
  retention_period: 336h        # loglar 14 kun

compactor:
  working_directory: /loki/retention
  retention_enabled: true
  delete_request_store: filesystem
```

### `alloy/config.alloy`

```
discovery.docker "containers" {
  host = "unix:///var/run/docker.sock"
}

discovery.relabel "containers" {
  targets = []

  rule {
    source_labels = ["__meta_docker_container_name"]
    regex         = "/(.*)"
    target_label  = "container"
  }
  rule {
    source_labels = ["__meta_docker_container_name"]
    regex         = "/(.*)"
    target_label  = "container_name"
  }
  rule {
    source_labels = ["__meta_docker_container_label_com_docker_compose_service"]
    target_label  = "service"
  }
  rule {
    target_label = "application"
    replacement  = "docker"
  }
  rule {
    target_label = "instance"
    replacement  = constants.hostname
  }
}

loki.source.docker "containers" {
  host          = "unix:///var/run/docker.sock"
  targets       = discovery.docker.containers.targets
  relabel_rules = discovery.relabel.containers.rules
  forward_to    = [loki.write.default.receiver]
}

loki.write "default" {
  endpoint {
    url = "http://loki:3100/loki/api/v1/push"
  }
}
```

Loki va Alloy portlari ochilmaydi (faqat ichki tarmoq).

---

## 7. Ishga tushirish va tekshirish

```bash
cd ~/monitoring
docker compose config -q && echo "YAML to'g'ri"
docker compose up -d
docker compose ps
docker compose logs --tail=30 postgres_exporter loki alloy
```

Prometheus target'larini ko'rish (kompyuteringizdan):

```bash
ssh -L 9090:localhost:9090 user@SERVER_IP
```

Brauzerda `http://localhost:9090/targets`: hamma job **UP** bo'lishi kerak.
Qoida: **exporter -> target UP -> Explore'da metrika ko'rinadi -> alert yoziladi.** Metrika Explore'da chiqmasa, alert hech qachon ishlamaydi.

---

## 8. Domen va HTTPS (Nginx)

DNS'da: `grafana.domen.uz  A  SERVER_IP`

```bash
sudo apt install -y nginx certbot python3-certbot-nginx
```

`/etc/nginx/sites-available/grafana`:

```nginx
server {
    listen 80;
    server_name grafana.domen.uz;

    location / {
        proxy_pass http://127.0.0.1:3005;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/grafana /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d grafana.domen.uz
sudo ufw allow 80,443/tcp
```

`proxy_pass` dagi port compose'dagi **xost porti** (3005) bilan bir xil bo'lsin. Boshqa portlarni (3005, 9090) UFW'da ochmang.
`.env` dagi `GF_SERVER_ROOT_URL` domen bilan bir xil bo'lsin, aks holda Telegram'dagi Dashboard/Silence linklari `localhost` bo'lib chiqadi. O'zgartirgach: `docker compose up -d grafana` (`restart` emas).

---

## 9. Grafana: data source'lar

**Connections -> Data sources -> Add data source**

| Tur | URL |
|---|---|
| Prometheus | `http://prometheus:9090` |
| Loki | `http://loki:3100` |

Har biri uchun **Save & test**: yashil xabar chiqishi kerak.
Nomlar sifatida `prometheus` va `loki` qoldiring (dashboard'lar shularni tanlaydi).

---

## 10. Dashboard'lar (Import)

**Dashboards -> New -> Import -> ID kiriting -> Load -> data source tanlang -> Import**

Oldin folder'lar yarating: `Server`, `Databases`, `Containers`, `Sites`, `Logs`, `SRE`.

| Nima | ID | Data source | Holat |
|---|---|---|---|
| PostgreSQL Database | `9628` | Prometheus | Sinalgan, ishlaydi |
| Docker konteyner loglari va metrikalar | `22535` | Prometheus + Loki | Grafana.com'da tekshirilgan (Alloy label'lari kerak, 6-bo'lim) |
| Server (Node Exporter Full) | `1860` | Prometheus | Xotiradan, ishlatishdan oldin tekshiring |
| Docker konteynerlar (cAdvisor) | `14282` | Prometheus | Xotiradan, tekshiring |
| Saytlar (blackbox) | `13659` yoki `7587` | Prometheus | Xotiradan, tekshiring |
| Nginx | `12708` | Prometheus | Xotiradan, tekshiring |
| Redis | `763` | Prometheus | Xotiradan, tekshiring |
| MySQL | `7362` | Prometheus | Xotiradan, tekshiring |

"Xotiradan" belgilanganlarni men grafana.com'da qayta tekshirmaganman, ular eskirgan yoki o'chirilgan bo'lishi mumkin.

**ID ni o'zingiz topish:** grafana.com/grafana/dashboards -> qidiruvga `node exporter` -> filtrdan **Data source: Prometheus** -> eng ko'p yuklangan va yangi yangilanganini tanlang -> **Copy ID**. URL'dagi raqam ham ID: `.../dashboards/1860-node-exporter-full/`.

Import oynasida oxirgi maydon (`DS_PROMETHEUS`) bo'sh qolmasin: `prometheus` ni tanlang.
Grafiklarda **No data** bo'lsa, `/targets` da tegishli job UP ekanini tekshiring.
Import internetsiz ishlamasa: grafana.com'dan **Download JSON** -> **Upload dashboard JSON file**.

---

## 11. Telegram sozlash

### 11.1 Bot va guruh

1. **@BotFather** -> `/newbot` -> token oling
2. Guruh yarating, **Topics** ni yoqing, topic'lar: `SRE`, `Containers`, `Logs`, `Sites`, `Server`, `Deploys`
3. Botni guruhga qo'shing va **admin** qiling
4. Guruhga xabar yozing, keyin brauzerda: `https://api.telegram.org/bot<TOKEN>/getUpdates`
5. `"chat":{"id":-100...}` = **chat ID**; topic ichidagi xabarda `"message_thread_id"` = **thread ID**

Token'ni hech kimga ko'rsatmang va skrinshotga tushirmang.

### 11.2 Contact point'lar (6 ta)

**Alerting -> Contact points -> Add contact point**

| Nom | Topic |
|---|---|
| `telegram-sre` | SRE |
| `telegram-server` | Server |
| `telegram-sites` | Sites |
| `telegram-containers` | Containers |
| `telegram-logs` | Logs |
| `telegram-deploys` | Deploys |

Har birida: Integration **Telegram**, BOT API Token, Chat ID, **Message Thread ID** (shu topic'niki).
Optional Telegram settings: Message `{{ template "tg.message" . }}`, Parse mode `HTML`. **Test** -> **Save**.
(Template 11.3 da yaratiladi, shuning uchun Message qatorini keyin ham to'ldirishingiz mumkin.)
`grafana-default-email` ishlatmang: SMTP yo'q bo'lsa xabar yo'qoladi.

### 11.3 Xabar shabloni

**Alerting -> Contact points -> Notification Templates -> Add**, nomi `telegram`:

```
{{ define "tg.env" -}}
{{ if eq .Labels.env "prod" }}🟥 PROD{{ else if eq .Labels.env "dev" }}🟦 DEV{{ else }}⬜ {{ .Labels.env }}{{ end }}
{{- end }}

{{ define "tg.sev" -}}
{{ if eq .Labels.severity "P1" }}🔴 P1{{ else if eq .Labels.severity "P2" }}🟠 P2{{ else }}🟡 {{ .Labels.severity }}{{ end }}
{{- end }}

{{ define "tg.alert" -}}
{{ template "tg.env" . }} · {{ template "tg.sev" . }} · {{ if eq .Status "firing" }}FIRING{{ else }}✅ RESOLVED{{ end }}
<b>{{ .Annotations.summary }}</b>
🔔 {{ .Labels.alertname }} · {{ .Labels.category }}
📝 {{ .Annotations.description }}
🖥️ <code>{{ .Labels.instance }}</code>
🕒 {{ (tz "Asia/Tashkent" .StartsAt).Format "2006-01-02 15:04" }}
{{ if .DashboardURL }}📊 <a href="{{ .DashboardURL }}">Dashboard</a>{{ end }}{{ if .SilenceURL }} · 🔕 <a href="{{ .SilenceURL }}">Silence</a>{{ end }}
{{ if .Labels.owner }}📣 {{ .Labels.owner }}{{ end }}
{{- end }}

{{ define "tg.message" -}}
{{ range $i, $a := .Alerts }}{{ if lt $i 5 }}{{ template "tg.alert" $a }}

{{ end }}{{ end }}
{{- if gt (len .Alerts) 5 }}… showing 5 of {{ len .Alerts }} alerts. All of them: <a href="{{ .ExternalURL }}/alerting/list">Grafana Alerting</a>{{ end }}
{{- end }}
```

- `tz` ishlamasa: shu qatorni `{{ .StartsAt.Format "2006-01-02 15:04" }}` ga almashtiring (UTC chiqadi).
- Telegram bir xabarda 4096 belgidan ortig'ini qabul qilmaydi, shuning uchun 5 ta alert bilan cheklangan.
- Annotation matnida `<` yoki `>` bo'lmasin (HTML buziladi).
- Template'ni **6 ta contact point'ning hammasiga** ulang (11.2). Bittasi unutilsa, o'sha topic'ga standart ko'rinish keladi.

---

## 12. Notification policy (marshrutlash)

**Alerting -> Notification policies**

**Default policy** (hech qaysi category'ga tushmagan alert shu yerga):
- Contact point: `telegram-sre`
- Group by: `alertname`, `category` (`grafana_folder` ni olib tashlang)
- Group wait `30s`, Group interval `5m`, Repeat interval `4h`

**5 ta alohida child policy** (har birida **bitta** matcher):

| Matcher | Contact point |
|---|---|
| `category = server` | `telegram-server` |
| `category = sites` | `telegram-sites` |
| `category = containers` | `telegram-containers` |
| `category = logs` | `telegram-logs` |
| `category = deploys` | `telegram-deploys` |

Bir policy ichiga bir nechta matcher qo'ymang: ular **VA** bilan ishlaydi va hech qaysi alert mos kelmaydi.
`Continue matching` o'chiq bo'lsin (dublikat yuborilmasin).
`SRE` uchun child policy kerak emas: u default policy orqali boradi.

Ixtiyoriy: hamma P1 alert SRE'ga ham nusxa bo'lishi uchun eng yuqorida child policy: `severity = P1` -> `telegram-sre`, **Continue matching: ON**.

`Repeated every 4h` sababli bir alert bir marta keladi, muammo hal bo'lmasa 4 soatda eslatadi. Bu xato emas.

---

## 13. Alert rule'lar

### 13.1 Bitta rule yaratish shabloni (hammasi shunday)

**Alerting -> Alert rules -> New alert rule**

1. **Name**
2. **Query A:** data source `prometheus`, **Code**, PromQL, **Options -> Type: Instant**, **Run queries**. Natija chiqmasa to'xtang.
3. **B (Reduce):** Input `A`, Function `Last` (sariq "Reduce not needed" ogohlantirishi zararsiz)
4. **C (Threshold):** Input `B`, `IS ABOVE` yoki `IS BELOW` + raqam, **Set as alert condition**
5. **Folder** va **Evaluation group** (interval `1m`)
6. **Pending period**
7. **No data = Alerting** (faqat "tushdi" turidagi rule'larda)
8. **Labels:** `category`, `severity`, `env=prod` (uchalasi shart)
9. **Notifications: Use notification policy** (Select contact point emas). "Muting, grouping and timings" ga tegmang.
10. **Annotations:** `summary`, `description`
11. **Save rule and exit**

Keyingi rule'lar: **More -> Duplicate** va faqat nom, PromQL, raqam, `category`, `severity`, pending, annotation'ni o'zgartiring. `env=prod` ko'chadi.

**Qoida:** `up`, `pg_up`, `probe_success` (0/1) uchun **IS BELOW 1**. Foiz va sonlar uchun **IS ABOVE**.
Description'da raqam uchun `{{ printf "%.0f" $values.B.Value }}`, obyekt nomi uchun `{{ $labels.instance }}` yoki `{{ $labels.name }}`.

### 13.2 Label'lar

| Label | Qiymat | Ma'nosi |
|---|---|---|
| `category` | `server`, `sites`, `containers`, `logs`, `deploys` | Qaysi topic'ga boradi (aniq shu yozuv, kichik harf) |
| `severity` | `P1` halokat, `P2` jiddiy, `P3` ogohlantirish | Xabardagi rang |
| `env` | `prod` | 🟥 PROD belgisi |
| `owner` | `@username` (ixtiyoriy) | Mas'ul odam tag qilinadi |

### 13.3 Hamma rule'lar

Hammasida: `env = prod`, Type Instant. Folder / Group har bo'limda bir xil.

**Server** (folder `Server`, group `server-1m`, category `server`)

```
Target tushdi      P1   BELOW 1    pending 2m   No data: Alerting
up{job!~"prometheus|loki|alloy"}

Disk to'lyapti     P2   ABOVE 85   pending 5m
100 - (node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"} * 100)

RAM band           P2   ABOVE 90   pending 5m
100 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes * 100)

CPU band           P3   ABOVE 85   pending 10m
100 - (avg by (instance)(rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)
```

**Databases** (folder `Databases`, group `db-1m`, category `server`)

```
PostgreSQL tushdi          P1   BELOW 1    pending 1m   No data: Alerting
pg_up

PostgreSQL ulanishlar ko'p P2   ABOVE 80   pending 5m
sum(pg_stat_activity_count) / max(pg_settings_max_connections) * 100
```

**Sites** (folder `Sites`, group `sites-1m`, category `sites`)

```
Sayt tushdi        P1   BELOW 1    pending 2m   No data: Alerting
probe_success

SSL tugayapti      P2   BELOW 14   pending 0s
(probe_ssl_earliest_cert_expiry - time()) / 86400

Sayt sekin         P3   ABOVE 2    pending 5m
probe_duration_seconds
```

**Containers** (folder `Containers`, group `containers-1m`, category `containers`). Faqat cAdvisor tuzalgach (14-bo'lim):

```
Konteyner yo'qoldi P1   ABOVE 120  pending 1m
time() - container_last_seen{name!=""}

Konteyner OOM      P1   ABOVE 0    pending 0s
increase(container_oom_events_total{name!=""}[10m])

Konteyner restart  P2   ABOVE 0    pending 0s
changes(container_start_time_seconds{name!=""}[10m])

Konteyner CPU      P3   ABOVE 80   pending 10m
sum by (name)(rate(container_cpu_usage_seconds_total{name!=""}[5m])) * 100
```

**Logs** (folder `Logs`, group `logs-1m`, category `logs`, datasource **loki**)

```
Kritik xato        P2   ABOVE 0    pending 0s
sum by (container) (count_over_time({container=~".+"} |~ "(?i)(fatal|panic|out of memory)" [5m]))

Loglarda xato ko'p P3   ABOVE 20   pending 2m
sum by (container) (count_over_time({container=~".+"} |~ "(?i)(error|exception)" [5m]))
```

`20` chegarasini birinchi hafta konteynerlaringizning haqiqiy xato miqdoriga qarab sozlang.

**SRE** (folder `SRE`, group `sre-1m`, category `sre`)

```
Monitoring komponenti tushdi   P1   BELOW 1   pending 2m   No data: Alerting
up{job=~"prometheus|loki|alloy"}
```

**Annotation'lar**

| Rule | summary | description |
|---|---|---|
| Target tushdi | `Target ishlamayapti` | `{{ $labels.job }} ({{ $labels.instance }}) javob bermayapti` |
| Disk | `Disk to'lmoqda` | `{{ $labels.instance }}: disk {{ printf "%.0f" $values.B.Value }}% band` |
| RAM | `RAM to'ldi` | `{{ $labels.instance }}: RAM {{ printf "%.0f" $values.B.Value }}% band` |
| CPU | `CPU band` | `{{ $labels.instance }}: CPU {{ printf "%.0f" $values.B.Value }}% band` |
| PostgreSQL tushdi | `PostgreSQL ishlamayapti` | `{{ $labels.instance }} bazasiga ulanib bo'lmayapti` |
| PostgreSQL ulanish | `PostgreSQL ulanishlari to'lmoqda` | `Ulanishlar limitning {{ printf "%.0f" $values.B.Value }}% i egallandi` |
| Sayt tushdi | `Sayt ochilmayapti` | `{{ $labels.instance }} javob bermayapti` |
| Sayt sekin | `Sayt sekin javob beryapti` | `{{ $labels.instance }} javobi {{ printf "%.1f" $values.B.Value }} soniya` |
| SSL | `SSL sertifikat tugayapti` | `{{ $labels.instance }} sertifikati {{ printf "%.0f" $values.B.Value }} kundan keyin tugaydi` |
| Konteyner restart | `Konteyner qayta ishga tushdi` | `{{ $labels.name }} oxirgi 10 daqiqada restart bo'ldi` |
| Konteyner yo'qoldi | `Konteyner ko'rinmayapti` | `{{ $labels.name }} konteyneri to'xtagan bo'lishi mumkin` |
| Konteyner CPU | `Konteyner CPU band` | `{{ $labels.name }}: CPU {{ printf "%.0f" $values.B.Value }}%` |
| Konteyner OOM | `Konteyner xotira yetmay o'ldi` | `{{ $labels.name }} OOM sababli to'xtatildi` |
| Kritik xato | `Kritik xato logda` | `{{ $labels.container }} logida fatal/panic/OOM topildi` |
| Xato ko'p | `Loglarda xatolar ko'paydi` | `{{ $labels.container }}: 5 daqiqada {{ printf "%.0f" $values.B.Value }} ta xato` |
| Monitoring | `Monitoring komponenti ishlamayapti` | `{{ $labels.job }} ({{ $labels.instance }}) javob bermayapti` |

Dashboard link chiqishi uchun rule annotation'iga `dashboard_uid` (dashboard URL'idagi `/d/<UID>/...`) va `panel_id` qo'shing.

### 13.4 Sinash va qaytarish

Sinov uchun threshold'ni shartni buzadigan qiling, pending `0s`:

| Asl | Sinov |
|---|---|
| BELOW 1 | BELOW **2** |
| ABOVE 85 | ABOVE **5** |
| ABOVE 0 | ABOVE **-1** |

Telegram'da to'g'ri topic'ga kelganini ko'ring, so'ng **asl qiymatga va pending'ga qaytaring**. Production'da eng ko'p unutiladigan joy shu: test qiymatida qolgan rule yolg'on alert beraveradi.

---

## 14. cAdvisor + Docker muammosi

Docker yangi versiyalarida containerd image store ishlatadi (`docker info` da `driver-type: io.containerd.snapshotter.v1`). Eski cAdvisor Docker konteynerlarini ro'yxatga olmaydi. Belgi: logda `failed to identify the read-write layer ID`, Explore'da `container_last_seen{name!=""}` bo'sh.

Sinab ko'rish:

```bash
docker pull ghcr.io/google/cadvisor:0.61.1     # topilmasa: v0.61.1
```

Ishlasa `image:` ni shunga almashtiring (`ghcr.io`, eski `gcr.io` emas). Ishlashi kafolatlanmagan: logda xato yo'qolishi va Explore'da natija chiqishi kerak.
Hal bo'lmasa: konteyner kuzatuvini Docker API'ga asoslangan boshqa exporter bilan qiling. `containerd-snapshotter` ni o'chirish production'da xavfli (image'lar yo'qolishi mumkin), faqat rejalashtirilgan vaqtda.
Hal bo'lguncha Containers alert'larini yaratmang: ular "Normal" ko'rinadi, lekin aslida ma'lumot yo'q.

---

## 15. Deploys (CI/CD'dan Telegram'ga)

Deploy metrika emas, voqea. Pipeline'dan to'g'ridan-to'g'ri yuboriladi. CI/CD Secrets: `TG_TOKEN`, `TG_CHAT_ID`, `TG_DEPLOYS_THREAD`.

Qo'lda sinash:

```bash
curl -s -X POST "https://api.telegram.org/bot<TOKEN>/sendMessage" \
  -d chat_id="<CHAT_ID>" -d message_thread_id="<THREAD_ID>" \
  -d parse_mode=HTML --data-urlencode text="🚀 <b>Test deploy xabari</b>"
```

Javobda `"ok":true` bo'lishi kerak. Commit matnini xabarga qo'shmang (`<`, `>` HTML'ni buzadi).

---

## 16. Yangi tool qo'shish (har safar bir xil 6 qadam)

Masalan Nginx, Redis, MySQL, yangi server:

1. **Exporter ko'taring** (`docker-compose.yml` ga servis, portni ochmang)
2. **`prometheus.yml` ga job** qo'shing, `docker compose restart prometheus`
3. `/targets` da job **UP** ekanini tekshiring
4. Grafana **Explore** da asosiy metrikani (`redis_up`) tekshiring
5. **Dashboard** import qiling (10-bo'lim)
6. **Alert rule** yarating (13-bo'lim): "tushdi" (P1, BELOW 1, No data Alerting) va kerak bo'lsa "resurs" (P2) rule'i, label'lar to'liq, `category` mavjud topic'dan

| Tool | Exporter image | Port | Asosiy metrika | Dashboard ID |
|---|---|---|---|---|
| Boshqa server | `prom/node-exporter` (o'sha serverda) | 9100 | `up` | `1860` |
| Nginx | `nginx/nginx-prometheus-exporter` | 9113 | `nginx_up` | `12708` |
| Redis | `oliver006/redis_exporter` | 9121 | `redis_up` | `763` |
| MySQL | `prom/mysqld-exporter` | 9104 | `mysql_up` | `7362` |

Dashboard ID'lar yuqoridagi "xotiradan" qoidasiga bo'ysunadi: import qilishdan oldin tekshiring. Exporter versiyalari va sozlamalari (Nginx `stub_status`, MySQL user, Redis parol) alohida sozlanadi: ulardan oldin `host.docker.internal` ishlashi uchun compose'da `extra_hosts: ["host.docker.internal:host-gateway"]` bo'lsin.

**Boshqa serverni** ulash: o'sha serverda node_exporter, UFW'da `9100` ni faqat monitoring server IP'siga oching:

```bash
sudo ufw allow from MONITORING_SERVER_IP to any port 9100 proto tcp
```

Prometheus'ga: `job_name: other-server`, `targets: ['10.0.0.5:9100']`.

---

## 17. Muammolar jadvali

| Belgi | Sabab | Yechim |
|---|---|---|
| `You appear to have no compatible data sources` | Prometheus data source yo'q | 9-bo'lim |
| `expression 'A' cannot reference itself` | Data source tanlanmagan yoki Input noto'g'ri | Data source tanlang; B Input=A, C Input=B |
| Rule **No data** | PromQL yoki exporter muammosi | Explore'da query, `/targets` da job |
| Xabar kelmadi, Pending ham yo'q | Shart bajarilmayapti | ABOVE/BELOW va raqamni tekshiring |
| Xabar noto'g'ri topic'ga | `category` xato yoki "Select contact point" rejimi | Label yozuvi, **Use notification policy** |
| Policy'da `0 instances` | Label mos kelmaydi | Matcher bilan rule label'i bir xil bo'lsin |
| Standart ko'rinish (`Value: A=...`) | Template ulanmagan | Contact point -> Message `{{ template "tg.message" . }}` |
| Linklar `localhost` | `GF_SERVER_ROOT_URL` bo'sh | `.env` to'g'rilab `docker compose up -d grafana` |
| Alert bir marta keldi, boshqa kelmayapti | `Repeat interval 4h` | Normal; qayta ko'rish uchun holatni o'zgartiring |
| Nginx 502 | `proxy_pass` porti compose bilan mos emas | 3005 ni tekshiring |
| `password authentication failed` | `.env` va `CREATE USER` parollari farqli | Ikkalasini tenglang |
| `can't parse entities` | Annotation'da `<` yoki `>` | Olib tashlang |

---

## 18. Production tekshiruv ro'yxati

- [ ] `/targets` da hamma job UP
- [ ] Prometheus va Loki data source'lari yashil
- [ ] Dashboard'lar import qilingan, grafiklar ma'lumot ko'rsatadi
- [ ] 6 ta contact point, hammasida template, `HTML`, to'g'ri thread ID, **Test** o'tgan
- [ ] Default policy -> `telegram-sre`, 5 ta alohida child policy
- [ ] Har rule'da `category`, `severity`, `env=prod`, **Use notification policy**
- [ ] "Tushdi" rule'larida **No data = Alerting**
- [ ] Sinov qiymatlari (`-1`, `2`, `5`, `0s`) asl holatga qaytarilgan
- [ ] Telegram'dagi linklar domen bilan (localhost emas)
- [ ] `3005`, `9090`, `8081`, `9100` internetga ochiq emas
- [ ] `.env` `chmod 600`, Git'da yo'q
- [ ] Deploys: CI/CD'dan test xabar kelgan
- [ ] Bot token va server IP skrinshotda ochiq qolmagan
