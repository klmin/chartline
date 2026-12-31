locals {
  security_headers = ["X-Content-Type-Options:nosniff", "X-Frame-Options:DENY"]
}

# 화면
resource "google_storage_bucket" "web" {
  name                        = "${var.project}-chartline-web"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true # 내용은 언제든 다시 빌드한다
  website {
    main_page_suffix = "index.html"
    not_found_page   = "404.html"
  }
}

resource "google_storage_bucket_iam_member" "web_public" {
  bucket = google_storage_bucket.web.name
  role   = "roles/storage.objectViewer" # 목록 권한이 없으면 없는 주소에 404 가 아니라 403 이 나온다
  member = "allUsers"
}

resource "google_compute_backend_bucket" "web" {
  name                    = "chartline-web"
  bucket_name             = google_storage_bucket.web.name
  custom_response_headers = local.security_headers

  # 구글 엣지의 캐시(Cloud CDN, ADR 0044). upload-web.sh 가 붙인 Cache-Control 을 따른다: 이름에 해시가 있는 파일만 오래 두고,
  # HTML 은 늘 버킷에 물어 배포 뒤에 캐시를 비우지 않아도 된다
  enable_cdn = true
  cdn_policy {
    cache_mode        = "USE_ORIGIN_HEADERS"
    negative_caching  = false # 올리는 사이의 404 를 남기지 않는다
    serve_while_stale = 0     # 배포 전의 HTML 을 보이지 않는다
  }
}

# API. NEG 는 한 IP 를 한 번만 담을 수 있어 blue 와 green 이 하나씩 갖는다. 담고 빼는 것은 release.sh 가 한다
resource "google_compute_network_endpoint_group" "api" {
  for_each              = local.slots
  name                  = "chartline-${each.key}"
  network               = data.google_compute_network.default.id
  subnetwork            = "default"
  network_endpoint_type = "GCE_VM_IP_PORT"
  default_port          = each.value
}

resource "google_compute_health_check" "api" {
  name                = "chartline-api"
  check_interval_sec  = 5
  timeout_sec         = 5
  healthy_threshold   = 2
  unhealthy_threshold = 3
  http_health_check {
    port_specification = "USE_SERVING_PORT"
    request_path       = "/health"
  }
}

resource "google_compute_backend_service" "api" {
  name                            = "chartline-api"
  load_balancing_scheme           = "EXTERNAL_MANAGED"
  protocol                        = "HTTP"
  health_checks                   = [google_compute_health_check.api.id]
  timeout_sec                     = 60
  connection_draining_timeout_sec = 30 # release.sh 가 옛 컨테이너를 내리기 전에 기다리는 시간보다 길지 않게
  custom_response_headers         = local.security_headers

  # 로드 밸런서는 방문자가 보낸 값 뒤에 덧붙인다. 앞에 가짜 IP 를 넣어 요청 수 제한을 피하지 못하게 실제 IP 로 덮어쓴다
  # 나라도 같은 방법으로 받는다(ADR 0045). 모르면 빈 값이 온다
  custom_request_headers = ["X-Forwarded-For:{client_ip_address}", "X-Client-Region:{client_region}"]

  dynamic "backend" {
    for_each = google_compute_network_endpoint_group.api
    content {
      group                 = backend.value.id
      balancing_mode        = "RATE"
      max_rate_per_endpoint = 100
    }
  }
}

resource "google_compute_url_map" "https" {
  name            = "chartline"
  default_service = google_compute_backend_bucket.web.id
  host_rule {
    hosts        = ["*"]
    path_matcher = "main"
  }
  path_matcher {
    name            = "main"
    default_service = google_compute_backend_bucket.web.id
    path_rule {
      paths   = ["/api/*"]
      service = google_compute_backend_service.api.id
    }
  }
}

resource "google_compute_url_map" "http" {
  name = "chartline-http"
  default_url_redirect {
    https_redirect = true
    strip_query    = false
  }
}

# DNS 인증이라 주소를 로드 밸런서로 옮기기 전에 발급된다
resource "google_certificate_manager_dns_authorization" "this" {
  name       = "chartline"
  domain     = var.domain
  depends_on = [google_project_service.this]
}

resource "google_certificate_manager_certificate" "this" {
  name = "chartline"
  managed {
    domains            = [var.domain]
    dns_authorizations = [google_certificate_manager_dns_authorization.this.id]
  }
}

resource "google_certificate_manager_certificate_map" "this" {
  name       = "chartline"
  depends_on = [google_project_service.this]
}

resource "google_certificate_manager_certificate_map_entry" "this" {
  name         = "chartline"
  map          = google_certificate_manager_certificate_map.this.name
  hostname     = var.domain
  certificates = [google_certificate_manager_certificate.this.id]
}

resource "google_compute_global_address" "this" {
  name = "chartline"
}

resource "google_compute_target_https_proxy" "this" {
  name            = "chartline"
  url_map         = google_compute_url_map.https.id
  certificate_map = "//certificatemanager.googleapis.com/${google_certificate_manager_certificate_map.this.id}"
}

resource "google_compute_target_http_proxy" "this" {
  name    = "chartline"
  url_map = google_compute_url_map.http.id
}

resource "google_compute_global_forwarding_rule" "https" {
  name                  = "chartline-https"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  ip_address            = google_compute_global_address.this.id
  port_range            = "443"
  target                = google_compute_target_https_proxy.this.id
}

resource "google_compute_global_forwarding_rule" "http" {
  name                  = "chartline-http"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  ip_address            = google_compute_global_address.this.id
  port_range            = "80"
  target                = google_compute_target_http_proxy.this.id
}
