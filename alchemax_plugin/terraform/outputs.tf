output "ec2_instance_id" {
  description = "ID of the EC2 instance"
  value       = aws_instance.alp.id
}

output "ec2_public_ip" {
  description = "Public IP address of the EC2 instance"
  value       = aws_eip.alp.public_ip
}

output "ec2_ssh_key_name" {
  description = "Name of the SSH key pair"
  value       = aws_key_pair.alp.key_name
}

output "app_urls" {
  description = "Public URL for each app"
  value = {
    for app in var.apps :
    app.name => (
      var.domain != "" ?
      "https://${var.domain}/${app.name}/" :
      "http://${aws_eip.alp.public_ip}/${app.name}/"
    )
  }
}

output "ebs_volume_id" {
  description = "ID of the EBS data volume"
  value       = aws_ebs_volume.data.id
}

output "security_group_id" {
  description = "ID of the security group"
  value       = aws_security_group.alp_sg.id
}

output "ssh_command" {
  description = "SSH command to connect to the EC2 instance"
  value       = "ssh -i terraform/alp-key.pem ubuntu@${aws_eip.alp.public_ip}"
}
