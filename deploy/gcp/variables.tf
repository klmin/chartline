variable "project" {
  type        = string
  description = "GCP 프로젝트 ID"
}

variable "region" {
  type    = string
  default = "asia-northeast3"
}

variable "zone" {
  type    = string
  default = "asia-northeast3-a"
}

variable "vm" {
  type        = string
  description = "API 컨테이너를 돌리는 서버의 이름이자 방화벽 태그"
  default     = "chartline"
}

variable "domain" {
  type    = string
  default = "chart.klmin.dev"
}

variable "github_repository_id" {
  type        = string
  description = "배포할 수 있는 GitHub 저장소. 이름은 바뀌거나 남이 다시 쓸 수 있어 번호로 정한다(klmin/chartline)"
  default     = "1497795348"
}

locals {
  slots = { blue = 8001, green = 8002 } # release.sh 와 같아야 한다
}
