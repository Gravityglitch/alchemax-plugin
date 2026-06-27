#!/bin/bash
set -e

# Update system packages
apt-get update
apt-get upgrade -y

# Install Docker
apt-get install -y \
  ca-certificates \
  curl \
  gnupg \
  lsb-release

mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null

apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

# docker-compose-plugin provides `docker compose` (v2). Create a shim so legacy
# `docker-compose` calls also work.
if ! command -v docker-compose &>/dev/null; then
  ln -s /usr/libexec/docker/cli-plugins/docker-compose /usr/local/bin/docker-compose 2>/dev/null || \
    printf '#!/bin/sh\nexec docker compose "$@"\n' > /usr/local/bin/docker-compose && chmod +x /usr/local/bin/docker-compose
fi

# Install AWS CLI v2
curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o /tmp/awscliv2.zip
apt-get install -y unzip
unzip -q /tmp/awscliv2.zip -d /tmp
/tmp/aws/install
rm -rf /tmp/awscliv2.zip /tmp/aws

# Install Nginx and certbot
apt-get install -y nginx certbot python3-certbot-nginx

# Format and mount the EBS data volume at /data
EBS_DEV=""
for candidate in /dev/nvme1n1 /dev/xvdf /dev/sdf; do
  if [ -b "$candidate" ]; then
    EBS_DEV="$candidate"
    break
  fi
done

if [ -n "$EBS_DEV" ]; then
  if ! blkid "$EBS_DEV" | grep -q TYPE; then
    mkfs.ext4 -F "$EBS_DEV"
  fi
  mkdir -p /data
  mount "$EBS_DEV" /data
  echo "$EBS_DEV /data ext4 defaults,nofail 0 2" >> /etc/fstab
else
  echo "WARNING: EBS volume not found; using root volume for /data" >&2
  mkdir -p /data
fi
chmod 755 /data

# Save the final nginx config
cat > /etc/nginx/nginx.conf.final << 'NGINX_EOF'
${nginx_config}
NGINX_EOF

# Temporary HTTP-only config for certbot
cat > /etc/nginx/nginx.conf << 'NGINX_BOOTSTRAP_EOF'
user www-data;
worker_processes auto;
pid /run/nginx.pid;
error_log /var/log/nginx/error.log warn;
events { worker_connections 768; }
http {
  server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;
    root /var/www/html;
    location /.well-known/acme-challenge/ {
      try_files $uri =404;
    }
    location / { return 200 "ok\n"; }
  }
}
NGINX_BOOTSTRAP_EOF

# Write docker-compose configuration
mkdir -p /opt/alchemax-plugin
cat > /opt/alchemax-plugin/docker-compose.yml << 'DOCKER_EOF'
${docker_compose_config}
DOCKER_EOF

# Create app data directories
${create_data_dirs}

# Start Docker service
systemctl start docker
systemctl enable docker
sleep 5

# Authenticate Docker with ECR (if using ECR images)
AWS_ACCOUNT_ID=$(curl -sf http://169.254.169.254/latest/dynamic/instance-identity/document \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['accountId'])" 2>/dev/null || true)
if [ -n "$AWS_ACCOUNT_ID" ]; then
  ECR_REGISTRY="$${AWS_ACCOUNT_ID}.dkr.ecr.${aws_region}.amazonaws.com"
  aws ecr get-login-password --region "${aws_region}" | \
    docker login --username AWS --password-stdin "$ECR_REGISTRY" || true
fi

# Start docker-compose services
cd /opt/alchemax-plugin && docker-compose --project-name alchemax-plugin up -d

# Start nginx
systemctl start nginx
systemctl enable nginx
sleep 3

# Generate Let's Encrypt certificates if domain is configured
if [ -n "${domains_list}" ] && [ "${domains_list}" != "" ]; then
  domain="${domains_list}"
  if [ ! -d "/etc/letsencrypt/live/$domain" ]; then
    certbot certonly --non-interactive --agree-tos --register-unsafely-without-email \
      --webroot -w /var/www/html -d "$domain" 2>&1 | tail -5 || echo "WARNING: certbot failed" >&2
    sleep 1
  fi
fi

# Apply final nginx config
cp /etc/nginx/nginx.conf.final /etc/nginx/nginx.conf
systemctl reload nginx

# Add ubuntu user to docker group
usermod -aG docker ubuntu

echo "Initialization complete"
