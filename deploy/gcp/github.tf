# GitHub Actions 가 키 없이 배포한다. 저장소와 main 을 확인하고, 환경(gcp-web, gcp-api)마다 다른 서비스 계정을 준다
resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github"
  depends_on                = [google_project_service.this]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "chartline"
  attribute_mapping = {
    "google.subject"        = "assertion.sub"
    "attribute.environment" = "assertion.environment"
  }
  attribute_condition = "assertion.repository_id == '${var.github_repository_id}' && assertion.ref == 'refs/heads/main'"
  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account" "deploy" {
  for_each     = toset(["web", "api"])
  account_id   = "chartline-deploy-${each.key}"
  display_name = "GitHub Actions: chartline ${each.key} 배포"
}

resource "google_service_account_iam_member" "github" {
  for_each           = google_service_account.deploy
  service_account_id = each.value.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.environment/gcp-${each.key}"
}

# 화면: 버킷 하나에 올리기만. rsync 가 버킷 정보도 읽는다
resource "google_storage_bucket_iam_member" "web_deploy" {
  for_each = toset(["roles/storage.objectUser", "roles/storage.legacyBucketReader"])
  bucket   = google_storage_bucket.web.name
  role     = each.key
  member   = google_service_account.deploy["web"].member
}

# API: 서버 한 대에 접속하고 NEG 를 바꾸기
resource "google_project_iam_custom_role" "switch" {
  role_id = "chartlineSwitch"
  title   = "chartline 블루그린 전환"
  permissions = [
    "compute.instances.use",
    "compute.networkEndpointGroups.attachNetworkEndpoints",
    "compute.networkEndpointGroups.detachNetworkEndpoints",
  ]
}

resource "google_project_iam_member" "api_deploy" {
  for_each = {
    read   = "roles/compute.viewer"
    switch = google_project_iam_custom_role.switch.id
  }
  project = var.project
  role    = each.value
  member  = google_service_account.deploy["api"].member
}

resource "google_compute_instance_iam_member" "api_ssh" {
  instance_name = var.vm
  role          = "roles/compute.osAdminLogin"
  member        = google_service_account.deploy["api"].member
}

resource "google_iap_tunnel_instance_iam_member" "api_ssh" {
  instance   = var.vm
  role       = "roles/iap.tunnelResourceAccessor"
  member     = google_service_account.deploy["api"].member
  depends_on = [google_project_service.this]
}
