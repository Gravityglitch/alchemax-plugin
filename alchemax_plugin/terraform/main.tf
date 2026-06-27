# alchemax-plugin: workspace-scoped EC2 deployment toolkit
terraform {
  required_version = ">= 1.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
    null = {
      source  = "hashicorp/null"
      version = "~> 3.0"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.0"
    }
  }
  # Local state: no remote S3 backend
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project   = "alchemax-plugin"
      ManagedBy = "Terraform"
    }
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  primary_az = data.aws_availability_zones.available.names[0]
}
