user www-data;
worker_processes auto;
pid /run/nginx.pid;
error_log /var/log/nginx/error.log warn;

events {
  worker_connections 768;
}

http {
  include /etc/nginx/mime.types;
  default_type application/octet-stream;

  log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                  '$status $body_bytes_sent "$http_referer" '
                  '"$http_user_agent" "$http_x_forwarded_for"';

  access_log /var/log/nginx/access.log main;

  sendfile on;
  keepalive_timeout 65;

  # Rate limiting: 10 req/s per IP
  limit_req_zone $binary_remote_addr zone=alchemax:10m rate=${nginx_rate_limit}r/s;
  limit_req_status 429;

%{ if enable_https_redirect && domain != "" ~}
  server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;
    return 301 https://$host$request_uri;
  }
%{ endif ~}

%{ if domain != "" ~}
  server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name ${domain};

    ssl_certificate /etc/letsencrypt/live/${domain}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${domain}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;

    access_log /var/log/nginx/access.log main;
    error_log /var/log/nginx/error.log warn;

%{ for i, app in apps ~}
    location /${app.name}/ {
      limit_req zone=alchemax burst=5 nodelay;
      rewrite ^/${app.name}(/.*)$ $1 break;
      proxy_pass http://127.0.0.1:${8001 + i};
      proxy_set_header Host $host;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header X-Forwarded-Proto $scheme;
      proxy_read_timeout 90;
    }

    location = /${app.name} {
      return 301 /${app.name}/;
    }

%{ endfor ~}
    location /health {
      access_log off;
      return 200 "healthy\n";
      add_header Content-Type text/plain;
    }
  }
%{ else ~}
  server {
    listen 80;
    server_name _;

%{ for i, app in apps ~}
    location /${app.name}/ {
      limit_req zone=alchemax burst=5 nodelay;
      rewrite ^/${app.name}(/.*)$ $1 break;
      proxy_pass http://127.0.0.1:${8001 + i};
      proxy_set_header Host $host;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header X-Forwarded-Proto $scheme;
      proxy_read_timeout 90;
    }

    location = /${app.name} {
      return 301 /${app.name}/;
    }

%{ endfor ~}
    location /health {
      access_log off;
      return 200 "healthy\n";
      add_header Content-Type text/plain;
    }
  }
%{ endif ~}
}
