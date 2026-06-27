# EC2 Instance and IAM role for SSM access

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# IAM role for EC2: allows SSM (for get_logs) without SSH
resource "aws_iam_role" "ec2_ssm" {
  name_prefix = "alp-ec2-ssm-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "ec2.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ec2_ssm_core" {
  role       = aws_iam_role.ec2_ssm.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "ec2_ssm" {
  name_prefix = "alp-ec2-ssm-"
  role        = aws_iam_role.ec2_ssm.name
}

# EC2 Instance
resource "aws_instance" "alp" {
  ami           = data.aws_ami.ubuntu.id
  instance_type = var.ec2_instance_type
  subnet_id     = aws_subnet.main.id

  vpc_security_group_ids      = [aws_security_group.alp_sg.id]
  iam_instance_profile        = aws_iam_instance_profile.ec2_ssm.name
  associate_public_ip_address = true

  # User data: setup Docker, docker-compose, nginx
  user_data            = base64encode(templatefile("${path.module}/init.sh", {
    nginx_config       = templatefile("${path.module}/nginx.conf.tpl", {
      apps                  = var.apps
      domain                = var.domain
      enable_https_redirect = var.enable_https_redirect
      nginx_rate_limit      = var.nginx_rate_limit
    })
    docker_compose_config = templatefile("${path.module}/docker-compose.yml.tpl", {
      apps = var.apps
    })
    create_data_dirs = join("\n", [
      for app in var.apps :
      "mkdir -p /data/${app.name} && chmod 755 /data/${app.name}"
    ])
    domains_list = var.domain != "" ? var.domain : ""
    aws_region   = var.aws_region
  }))
  user_data_replace_on_change = true

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 20
    encrypted             = true
    delete_on_termination = true
  }

  tags = {
    Name = "alp-server"
  }

  # Ignore AMI changes to prevent replacement on new Ubuntu releases
  lifecycle {
    ignore_changes = [ami]
  }

  depends_on = [aws_internet_gateway.main]
}

# Elastic IP
resource "aws_eip" "alp" {
  instance = aws_instance.alp.id
  domain   = "vpc"

  tags = {
    Name = "alp-eip"
  }

  depends_on = [aws_internet_gateway.main]
}
