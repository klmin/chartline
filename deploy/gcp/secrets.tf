# 서버의 설정(.env 의 내용 그대로). 값은 여기에 적지 않고 사람이 넣는다. 적으면 tfstate 에 남는다(ADR 0052)
resource "google_secret_manager_secret" "env" {
  secret_id = "chartline-env"
  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }
  depends_on = [google_project_service.this]
}

resource "google_secret_manager_secret_iam_member" "api_deploy" {
  secret_id = google_secret_manager_secret.env.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.deploy["api"].member
}
