# Hermes Orchestrator - Production Deployment Guide

## Prerequisites

- Docker 24+ & Docker Compose 2.20+
- NVIDIA GPU (optional, for Ollama LLM)
- Domain name with SSL certificates (for production)
- GitHub Container Registry access (ghcr.io)

## Quick Start (Development)

```bash
# Clone repository
git clone https://github.com/susintegrado/open-system-eletric.git
cd open-system-eletric

# Copy environment template
cp .env.example .env
# Edit .env with your API keys and secrets

# Start all services
docker compose up -d

# Check status
docker compose ps

# View logs
docker compose logs -f backend
```

## Production Deployment

### 1. Server Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| CPU | 4 cores | 8+ cores |
| RAM | 16 GB | 32+ GB |
| Disk | 100 GB SSD | 500 GB NVMe |
| GPU | Optional (NVIDIA) | NVIDIA RTX 3090/4090 or A100 |

### 2. SSL Certificates

```bash
# Place certificates in ./certs/
# - fullchain.pem
# - privkey.pem
# - chain.pem

# Or use Let's Encrypt with certbot:
certbot certonly --standalone -d your-domain.com
cp /etc/letsencrypt/live/your-domain.com/fullchain.pem ./certs/fullchain.pem
cp /etc/letsencrypt/live/your-domain.com/privkey.pem ./certs/privkey.pem
```

### 3. Environment Configuration

```bash
cp .env.example .env
# Edit .env with all required values:
# - Database passwords
# - API keys (ONS, Groq, OpenRouter, etc.)
# - JWT secrets
# - Domain configuration
```

### 4. Deploy

```bash
# Start all services
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# Check status
docker compose ps

# View logs
docker compose logs -f backend

# Run migrations
docker compose exec backend alembic upgrade head
```

## Production Checklist

- [ ] SSL certificates configured
- [ ] All API keys in .env
- [ ] Strong JWT secret (64+ chars)
- [ ] Strong database password
- [ ] Redis password set
- [ ] Grafana admin password changed
- [ ] Backup strategy configured
- [ ] Monitoring alerts configured
- [ ] Backup schedule configured
- [ ] Log rotation configured
- [ ] SSL certificates valid
- [ ] Domain DNS configured
- [ ] Firewall rules applied
- [ ] Backup tested

## Monitoring Access

- **Grafana**: https://your-domain.com/grafana/ (admin / GRAFANA_PASSWORD)
- **Prometheus**: http://localhost:9090 (internal only)
- **Grafana Dashboards**: Pre-loaded with Hermes Overview

## Backup Strategy

```bash
# Database backup
docker exec hermes-postgres pg_dump -U hermes hermes | gzip > backup_$(date +%Y%m%d).sql.gz

# Restore
gunzip -c backup_20240101.sql.gz | docker exec -i hermes-postgres psql -U hermes hermes

# Volume backup
docker run --rm -v hermes_postgres_data:/data -v $(pwd):/backup alpine tar czf /backup/postgres_$(date +%Y%m%d).tar.gz /data
```

## Scaling Considerations

| Component | Horizontal Scaling | Notes |
|-----------|-------------------|-------|
| Backend | Horizontal (stateless) | Use Redis for session affinity |
| Frontend | Horizontal (static) | Nginx handles load balancing |
| PostgreSQL | Vertical + Read replicas | Use PgBouncer for connection pooling |
| Redis | Cluster mode | For high throughput |
| Ollama | Single instance | GPU memory limited |

## Troubleshooting

```bash
# Check service health
docker compose ps

# View logs
docker compose logs -f backend

# Restart specific service
docker compose restart backend

# Database connection issues
docker compose exec postgres pg_isready -U hermes

# Reset database (DANGEROUS)
docker compose down -v
docker compose up -d
```

## Support

- Check logs: `docker compose logs -f backend`
- Metrics: http://localhost:9090 (Prometheus)
- Dashboards: http://localhost:3001 (Grafana)
- API Docs: http://localhost:8000/docs