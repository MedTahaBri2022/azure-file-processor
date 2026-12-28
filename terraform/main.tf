terraform {
  required_version = ">= 1.7"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.20"
    }
  }
}

provider "azurerm" {
  features {}
  storage_use_azuread = true
}

variable "name" {
  description = "Short name used for every resource."
  type        = string
  default     = "fileproc"
  validation {
    condition     = can(regex("^[a-z][a-z0-9]{2,14}$", var.name))
    error_message = "Use 3 to 15 lower-case letters and digits, starting with a letter."
  }
}

variable "location" {
  type    = string
  default = "francecentral"
}

variable "image" {
  description = "Container image of the application, in a registry that Azure can read."
  type        = string
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${var.name}"
  location = var.location
}

# ------------------------------------------------------------------- storage

resource "azurerm_storage_account" "this" {
  name                            = "st${var.name}"
  resource_group_name             = azurerm_resource_group.this.name
  location                        = azurerm_resource_group.this.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  shared_access_key_enabled       = false # sign-in with an identity only
  allow_nested_items_to_be_public = false
  min_tls_version                 = "TLS1_2"
}

resource "azurerm_storage_container" "this" {
  for_each           = toset(["inbox", "results"])
  name               = each.key
  storage_account_id = azurerm_storage_account.this.id
}

resource "azurerm_storage_queue" "this" {
  for_each           = toset(["jobs", "jobs-failed"])
  name               = each.key
  storage_account_id = azurerm_storage_account.this.id
}

# ------------------------------------------------------------------ identity

resource "azurerm_user_assigned_identity" "app" {
  name                = "id-${var.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
}

resource "azurerm_role_assignment" "app" {
  for_each             = toset(["Storage Blob Data Contributor", "Storage Queue Data Contributor"])
  scope                = azurerm_storage_account.this.id
  role_definition_name = each.key
  principal_id         = azurerm_user_assigned_identity.app.principal_id
}

# ---------------------------------------------------------------- containers

resource "azurerm_log_analytics_workspace" "this" {
  name                = "log-${var.name}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  retention_in_days   = 30
}

resource "azurerm_container_app_environment" "this" {
  name                       = "cae-${var.name}"
  resource_group_name        = azurerm_resource_group.this.name
  location                   = azurerm_resource_group.this.location
  log_analytics_workspace_id = azurerm_log_analytics_workspace.this.id
}

locals {
  # Same image, two roles. Only the API can be reached from outside.
  apps = {
    api    = { command = null, public = true, min = 0, max = 2 }
    worker = { command = ["python", "-m", "app.worker"], public = false, min = 1, max = 1 }
  }
}

resource "azurerm_container_app" "this" {
  for_each                     = local.apps
  name                         = "ca-${var.name}-${each.key}"
  resource_group_name          = azurerm_resource_group.this.name
  container_app_environment_id = azurerm_container_app_environment.this.id
  revision_mode                = "Single"

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  template {
    min_replicas = each.value.min
    max_replicas = each.value.max
    container {
      name    = each.key
      image   = var.image
      command = each.value.command
      cpu     = 0.25
      memory  = "0.5Gi"
      env {
        name  = "AZURE_STORAGE_ACCOUNT"
        value = azurerm_storage_account.this.name
      }
      env {
        name  = "AZURE_CLIENT_ID" # which identity to sign in with
        value = azurerm_user_assigned_identity.app.client_id
      }
    }
  }

  dynamic "ingress" {
    for_each = each.value.public ? [1] : []
    content {
      external_enabled = true
      target_port      = 8000
      traffic_weight {
        latest_revision = true
        percentage      = 100
      }
    }
  }

  depends_on = [azurerm_role_assignment.app]
}

output "api_url" {
  value = "https://${azurerm_container_app.this["api"].ingress[0].fqdn}"
}
