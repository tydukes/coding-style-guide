mock_provider "azurerm" {}

variables {
  subscription_id = "00000000-0000-0000-0000-000000000001"
  name            = "demo42"
  location        = "westus2"
}

run "network_in_sandbox" {
  command = plan

  assert {
    condition = (
      azurerm_virtual_network.sandbox.resource_group_name == "rg-demo42" &&
      azurerm_virtual_network.sandbox.location == "westus2" &&
      one(azurerm_virtual_network.sandbox.address_space) == "10.42.0.0/16"
    )
    error_message = "The network must use the requested group, region and sandbox address range."
  }
}

run "reject_subscription_name" {
  command = plan

  variables {
    subscription_id = "sandbox"
  }

  expect_failures = [var.subscription_id]
}
