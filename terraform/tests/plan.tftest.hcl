# The Azure provider is mocked: no account is needed and nothing is created.
mock_provider "azurerm" {}

variables {
  image = "ghcr.io/example/app:1"
}

run "storage_accepts_no_key_and_nothing_public" {
  command = plan
  assert {
    condition     = !azurerm_storage_account.this.shared_access_key_enabled && !azurerm_storage_account.this.allow_nested_items_to_be_public
    error_message = "The storage account must refuse keys and public files."
  }
}

run "only_the_api_is_public" {
  command = plan
  assert {
    condition     = length(azurerm_container_app.this["api"].ingress) == 1 && length(azurerm_container_app.this["worker"].ingress) == 0
    error_message = "The worker must not be reachable from the internet."
  }
}

run "a_bad_name_is_refused" {
  command = plan
  variables {
    name = "My-App"
  }
  expect_failures = [var.name]
}
