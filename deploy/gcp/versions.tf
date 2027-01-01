# 공개 서버의 GCP 구성(ADR 0037). 2027-03-29 까지 terraform destroy 로 지운다. 순서는 README.md
# 서버(chartline)는 여기서 만들지 않는다. 저절로 삭제되는 날짜를 걸어 따로 만들었다
terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
  }
  backend "gcs" { # 버킷은 init 할 때 준다. 상태를 잃으면 지울 것을 찾기 어려워 Cloud Shell 에 두지 않는다
    prefix = "chartline"
  }
}

provider "google" {
  project = var.project
  region  = var.region
  zone    = var.zone
}

resource "google_project_service" "this" {
  for_each = toset([
    "certificatemanager",
    "cloudresourcemanager",
    "compute",
    "iam",
    "iamcredentials",
    "iap",
    "oslogin",
    "secretmanager",
    "storage",
    "sts",
  ])
  service            = "${each.key}.googleapis.com"
  disable_on_destroy = false
}
