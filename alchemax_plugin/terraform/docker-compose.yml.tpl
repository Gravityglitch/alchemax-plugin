version: '3.8'

services:
%{ for i, app in apps ~}
  ${app.name}:
    image: ${app.image}
    ports:
      - "127.0.0.1:${8001 + i}:${app.port}"
%{ if length(app.env) > 0 ~}
    environment:
%{ for k, v in app.env ~}
      ${k}: "${replace(v, "\"", "\\\"")}"
%{ endfor ~}
%{ endif ~}
    volumes:
      - /data/${app.name}:/app/data
    restart: unless-stopped
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
%{ endfor ~}
