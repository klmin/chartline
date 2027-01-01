# DB 의 백업(ADR 0038). 서버의 디스크를 통째로 뜬다. 되살리는 방법은 docs/deploy.md
resource "google_compute_resource_policy" "backup" {
  name = "chartline-backup"
  snapshot_schedule_policy {
    schedule {
      daily_schedule {
        days_in_cycle = 1
        start_time    = "19:00" # UTC. 한국 새벽 4시
      }
    }
    retention_policy {
      max_retention_days    = 7
      on_source_disk_delete = "KEEP_AUTO_SNAPSHOTS" # 서버를 실수로 지워도 남는다. 대신 손으로 지워야 한다
    }
    snapshot_properties {
      storage_locations = [var.region]
    }
  }
}

resource "google_compute_disk_resource_policy_attachment" "backup" {
  name = google_compute_resource_policy.backup.name
  disk = var.vm # 부팅 디스크의 이름은 서버와 같다
}
