variable "apps" {
  description = "List of apps to deploy"
  type = list(object({
    name  = string
    image = string
    port  = number
    env   = map(string)
  }))
  default = []
}

variable "domain" {
  description = "Optional custom domain (e.g. myproject.com). Leave empty to use EC2 IP only."
  type        = string
  default     = ""
}

variable "aws_region" {
  description = "AWS region where infrastructure will be deployed"
  type        = string
  default     = "us-east-1"
}

variable "ec2_instance_type" {
  description = "EC2 instance type"
  type        = string
  default     = "t3.micro"
}

variable "ebs_volume_size" {
  description = "Size of the EBS volume in GB"
  type        = number
  default     = 10
}

variable "enable_https_redirect" {
  description = "Enable automatic HTTP→HTTPS redirect in nginx"
  type        = bool
  default     = true
}

variable "nginx_rate_limit" {
  description = "Rate limit for nginx (requests per second per IP)"
  type        = number
  default     = 10
}
