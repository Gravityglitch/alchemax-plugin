# EBS Volume and SSH Key Pair

# TLS private key for SSH (optional, for manual access)
resource "tls_private_key" "alp" {
  algorithm = "RSA"
  rsa_bits  = 4096
}

# AWS Key Pair
resource "aws_key_pair" "alp" {
  key_name_prefix = "alp-key-"
  public_key      = tls_private_key.alp.public_key_openssh
}

# Write private key to disk for manual SSH access
resource "local_file" "ssh_private_key" {
  content         = tls_private_key.alp.private_key_pem
  filename        = "${path.module}/alp-key.pem"
  file_permission = "0600"
}

# EBS Data Volume: prevent_destroy to avoid accidental data loss
resource "aws_ebs_volume" "data" {
  availability_zone = local.primary_az
  size              = var.ebs_volume_size
  type              = "gp3"
  encrypted         = true

  tags = {
    Name = "alp-data-volume"
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Volume Attachment
resource "aws_volume_attachment" "data" {
  device_name = "/dev/sdf"
  volume_id   = aws_ebs_volume.data.id
  instance_id = aws_instance.alp.id
}
