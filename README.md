# AmanahAgent.Services.Email

Email IMAP/SMTP Connector for Amanah Agent AI Platform.

## Overview

This service provides integration with email servers via IMAP/SMTP for:

- **Email Sending**: SMTP email sending with attachments
- **Email Receiving**: IMAP polling for incoming emails
- **Attachment Handling**: Download and process attachments
- **Email Parsing**: Parse HTML/text emails
- **Thread Support**: Email thread tracking
- **Template Support**: HTML/text templates

## Features

- ✅ SMTP email sending
- ✅ IMAP email polling
- ✅ HTML and text email support
- ✅ Attachment handling
- ✅ Email thread tracking
- ✅ Email template support
- ✅ Multiple email providers (Gmail, Outlook, etc.)
- ✅ Secure connections (TLS/SSL)

## Tech Stack

- Python 3.11+
- FastAPI
- aiosmtplib (async SMTP)
- aioimaplib (async IMAP)
- RabbitMQ / Redis
- beautifulsoup4 (HTML parsing)

## Project Structure

```
AmanahAgent.Services.Email/
├── src/
│   ├── api/           # API routes
│   ├── events/        # Event consumer and publisher
│   ├── attachments.py # Attachment handling
│   ├── config.py      # Configuration
│   ├── imap_client.py # IMAP client
│   ├── main.py        # Application entry point
│   ├── parser.py      # Email parsing
│   ├── poller.py      # IMAP polling
│   └── smtp_client.py # SMTP client
├── k8s/              # Kubernetes manifests
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## Quick Start

### Local Development

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up environment variables (copy from .env.example):
```bash
cp .env.example .env
```

3. Configure email credentials in .env

4. Run the service:
```bash
python src/main.py
```

### Docker

```bash
docker-compose up -d
```

### Kubernetes

```bash
kubectl apply -f k8s/
```

## Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `PORT` | Service port | 3016 |
| `SMTP_HOST` | SMTP server hostname | Yes |
| `SMTP_PORT` | SMTP server port | 587 |
| `SMTP_USERNAME` | SMTP username | Yes |
| `SMTP_PASSWORD` | SMTP password | Yes |
| `IMAP_HOST` | IMAP server hostname | Yes |
| `IMAP_PORT` | IMAP server port | 993 |
| `IMAP_USERNAME` | IMAP username | Yes |
| `IMAP_PASSWORD` | IMAP password | Yes |
| `RABBITMQ_URL` | RabbitMQ connection | Yes |
| `OMNICHANNEL_GATEWAY_URL` | Omnichannel service URL | Yes |

## API Documentation

Once running, API documentation is available at:
- Swagger UI: `http://localhost:3016/docs`
- ReDoc: `http://localhost:3016/redoc`

## Supported Email Providers

- Gmail (requires app password)
- Microsoft 365 / Outlook
- Yahoo Mail
- Custom IMAP/SMTP servers

## Polling Configuration

- `POLL_INTERVAL_SECONDS`: How often to check for new emails (default: 60)
- `POLL_BATCH_SIZE`: Maximum emails to process per poll (default: 50)

## Events

### Published Events
- `email.received` - New email received
- `email.sent` - Email sent confirmation
- `email.attachment.received` - Attachment downloaded

### Consumed Events
- `channel.email.send` - Send email request

## Security Notes

- Use app passwords for Gmail (not your main password)
- Enable TLS/SSL for secure connections
- Store credentials securely (use Kubernetes secrets in production)

## License

Copyright © 2024 Amanah Agent AI. All rights reserved.
