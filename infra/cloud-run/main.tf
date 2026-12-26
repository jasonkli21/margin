# Apply independently in dedicated staging and production projects and state.
# Existing service accounts receive access only to their own secret.
terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }
}

variable "project" { type = string }
variable "region" { type = string }
variable "environment" {
  type = string
  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "Choose an isolated staging or production environment."
  }
}
variable "image" {
  type = string
  validation {
    condition     = can(regex("@sha256:[a-f0-9]{64}$", var.image))
    error_message = "Use the tested container digest."
  }
}
variable "runtime_account" { type = string }
variable "migration_account" { type = string }
variable "firebase_web_api_key" { type = string }

provider "google" {
  project = var.project
  region  = var.region
}

resource "google_cloud_run_v2_job" "migrate" {
  name     = "margin-migrate"
  location = var.region
  template {
    task_count = 1
    template {
      service_account = var.migration_account
      max_retries     = 0
      containers {
        image   = var.image
        command = ["alembic"]
        args    = ["upgrade", "head"]
        env {
          name  = "APP_ENV"
          value = var.environment
        }
        env {
          name = "MIGRATION_URL"
          value_source {
            secret_key_ref {
              secret  = "margin-migration-url"
              version = "latest"
            }
          }
        }
      }
    }
  }
  lifecycle {
    ignore_changes = [template[0].template[0].containers[0].image]
    precondition {
      condition     = var.migration_account != var.runtime_account
      error_message = "Migration and runtime identities must differ."
    }
  }
}

resource "google_cloud_run_v2_service" "app" {
  name     = "margin"
  location = var.region
  template {
    service_account                  = var.runtime_account
    max_instance_request_concurrency = 8
    scaling {
      min_instance_count = 0
      max_instance_count = 3
    }
    containers {
      image = var.image
      resources {
        limits = { cpu = "1", memory = "1Gi" }
      }
      env {
        name  = "APP_ENV"
        value = var.environment
      }
      env {
        name  = "FIREBASE_PROJECT_ID"
        value = var.project
      }
      env {
        name  = "FIREBASE_WEB_API_KEY"
        value = var.firebase_web_api_key
      }
      env {
        name = "DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = "margin-runtime-url"
            version = "latest"
          }
        }
      }
      startup_probe {
        http_get { path = "/health" }
        period_seconds    = 5
        failure_threshold = 10
      }
    }
  }
  lifecycle {
    # Release tooling owns image promotion and traffic after bootstrap.
    ignore_changes = [template[0].containers[0].image, traffic]
  }
}
