---
title: "Azure Terraform quickstart"
description: "Create a sandbox resource group and virtual network using Azure CLI sign-in."
author: "Tyler Dukes"
tags: [terraform, azure, networking]
category: "Examples"
status: "active"
---

## Check the example locally

Use Terraform 1.17.x. The configuration passed validation and both mock plan tests with
Terraform 1.17.2 and AzureRM 5.13.0. Run these checks from the repository root.
Initialization downloads the provider. The tests need no Azure credentials.

```bash
cd examples/terraform/azure-quickstart
terraform init -lockfile=readonly
terraform fmt -check
terraform validate
terraform test
```

## Choose a sandbox subscription

Use a fresh shell with the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli)
and no service principal credentials set. Your account needs permission to create and
delete resource groups and virtual networks, such as Contributor on a dedicated sandbox subscription.
Replace the placeholder with the subscription ID and verify the displayed tenant and subscription
before continuing.

```bash
az login
az account set --subscription '<sandbox-subscription-id>'
az account show --query '{name:name,subscription:id,tenant:tenantId}' --output table
```

Azure registers Microsoft.Resources by default. This example disables automatic provider
registration in AzureRM. Check Microsoft.Network before planning. If its state is not
`Registered`, ask a subscription administrator to register it and wait for completion.

```bash
az provider show --namespace Microsoft.Network --query registrationState --output tsv
# Administrator only, if needed
az provider register --namespace Microsoft.Network --wait
```

## Plan and apply

Set both required inputs. Use a unique `name` of 3 to 20 lowercase letters or digits
starting with a letter. The optional `location` defaults to `eastus`.
Keep the local state private and available until cleanup. Use this directory for one sandbox at a time.

```bash
export TF_VAR_subscription_id="$(az account show --query id --output tsv)"
export TF_VAR_name="demo42"
export TF_VAR_location="eastus"
terraform plan
```

Expect two additions, `rg-demo42` and `vnet-demo42`, with no changes or deletions.
To deploy, review the new plan before confirming. Azure charges may apply.

```bash
terraform apply
terraform output network_id
```

## Clean up

Keep unrelated resources out of this group. Deleting a group can delete everything inside it.
In the same directory and subscription, verify the destruction plan lists only the two
sandbox resources before confirming. Leave subscription-wide registrations in place.

```bash
terraform destroy
terraform state list
unset TF_VAR_subscription_id TF_VAR_name TF_VAR_location
```

## Choose an Azure provider

Use AzureRM for supported resources. Consider [AzAPI](https://learn.microsoft.com/azure/developer/terraform/azapi/overview-azapi-provider)
when you need an Azure API version or property that AzureRM does not expose yet.
For reusable infrastructure, check the [Azure Verified Modules catalog](https://azure.github.io/Azure-Verified-Modules/).
