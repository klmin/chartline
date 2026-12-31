data "google_compute_network" "default" {
  name = "default"
}

# 로드 밸런서와 상태 확인만 앱에 닿는다
resource "google_compute_firewall" "lb" {
  name          = "chartline-lb"
  network       = data.google_compute_network.default.name
  source_ranges = ["35.191.0.0/16", "130.211.0.0/22"]
  target_tags   = [var.vm]
  allow {
    protocol = "tcp"
    ports    = values(local.slots)
  }
}

resource "google_compute_firewall" "iap_ssh" {
  name          = "chartline-iap-ssh"
  network       = data.google_compute_network.default.name
  source_ranges = ["35.235.240.0/20"]
  target_tags   = [var.vm]
  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# 공인 IP 가 없는 서버가 야후와 GHCR 로 나가는 길
resource "google_compute_router" "this" {
  name    = "chartline"
  network = data.google_compute_network.default.name
}

resource "google_compute_router_nat" "this" {
  name                               = "chartline"
  router                             = google_compute_router.this.name
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}
