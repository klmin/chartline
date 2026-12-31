output "dns_authorization" {
  description = "Cloudflare 에 먼저 넣을 CNAME(프록시 끔). 이것으로 인증서가 발급된다"
  value       = one(google_certificate_manager_dns_authorization.this.dns_resource_record)
}

output "ip" {
  description = "확인을 마친 뒤 도메인의 A 레코드에 넣을 IP"
  value       = google_compute_global_address.this.address
}

output "github_variables" {
  description = "GitHub 저장소의 Actions 변수. 비밀이 아니다"
  value = {
    GCP_PROJECT  = var.project
    GCP_PROVIDER = google_iam_workload_identity_pool_provider.github.name
  }
}
