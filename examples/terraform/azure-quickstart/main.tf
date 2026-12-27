terraform {
  required_version = "~> 1.17.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.13.0"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id                 = var.subscription_id
  resource_provider_registrations = "none"
}

variable "subscription_id" {
  description = "Azure subscription selected with the Azure CLI."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "Supply the subscription ID as a UUID."
  }
}

variable "name" {
  description = "Unique suffix for the sandbox resource group and network."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{2,19}$", var.name))
    error_message = "Use 3 to 20 lowercase letters or digits, starting with a letter."
  }
}

variable "location" {
  description = "Azure region allowed by your subscription policy."
  type        = string
  default     = "eastus"
}

resource "azurerm_resource_group" "sandbox" {
  name     = "rg-${var.name}"
  location = var.location
}

resource "azurerm_virtual_network" "sandbox" {
  name                = "vnet-${var.name}"
  address_space       = ["10.42.0.0/16"]
  location            = azurerm_resource_group.sandbox.location
  resource_group_name = azurerm_resource_group.sandbox.name
}

output "network_id" {
  description = "Resource ID of the sandbox virtual network."
  value       = azurerm_virtual_network.sandbox.id
}
