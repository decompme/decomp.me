# Docker

## Prerequisites

You will need to have at least 4GB RAM available, ideally 6GB+.

### Docker

You will need [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/install/). Follow the instructions for your distro.

## Development

There is a `docker-compose.yaml` file to help you spin up a dev instance quickly.

**Run in foreground:**

```bash
docker compose up --build
```

The processes will run in the foreground until you CTRL+C to trigger a shutdown.

Navigate to [http://localhost:80](http://localhost:80) in your browser.


**Run daemonised:**

```bash
docker compose up -d && docker compose logs -f
```
You can CTRL+C to stop tailing logs. If you want to stop the processes then running `docker compose down` will shut everything down.

**Note:** The first time you bring up the containers can take a minute or so - Docker has to pull/build images, grab Node dependencies, apply database migrations etc. Subsequent runs will be significantly faster to spin up.


## Configuration

Compiler assets are managed by cromper. The download script processes all platforms by default; set a platform's `ENABLE_<PLATFORM>_SUPPORT` variable to `NO` to skip its compiler assets.

Both Compose environments start a private Redis service for scratch creation limits. Production deployments and rollbacks can proceed while Redis is unhealthy. Redis is disposable for this feature; it has no published port or persistent volume. One counter per IP covers a 3600-second window starting at the first attempt. The default limit is 10 for anonymous requests and 100 for requests authenticated with GitHub. Login and logout change the applicable limit immediately and preserve the count. Set `REDIS_URL` in the environment used for Compose interpolation (or export it before running Compose) to override `redis://redis:6379/0`.

The backend limits both `POST /api/scratch` and the scratch fork action, before body validation or fork lookup. Each request to either creation path consumes one unit when a trustworthy IP is available, including invalid payloads and attempts that later fail. Missing/invalid client IPs and Redis errors fail open. Limits can be tuned with `SCRATCH_CREATE_ANONYMOUS_LIMIT`, `SCRATCH_CREATE_AUTHENTICATED_LIMIT`, and `SCRATCH_CREATE_WINDOW_SECONDS`. Redis connect and operation timeouts default to 0.1 seconds via `REDIS_TIMEOUT_SECONDS`.

On production requests, nginx's trusted Cloudflare RealIP configuration sets `$remote_addr` to the visitor address and overwrites `X-Real-IP` with that value on the API proxy path. Django validates only this single IP value with Python's `ipaddress` module; it ignores `X-Forwarded-For` for quota identity. Production backend containers are private to the Compose network, so clients cannot bypass nginx to supply their own trusted header.

To download assets for only one platform, pass its name with `--platforms`:

```bash
docker compose exec cromper uv run python compilers/download.py --platforms switch
```


## Connecting from a different host

If you wish to run decomp.me on one machine and connect from a *different* one (e.g. to test the site on your phone) please edit `./backend/docker.dev.env` to add your `hostname` to the `ALLOWED_HOSTS` environment variable.

E.g. if your hostname is `mylaptop`:

```bash
ALLOWED_HOSTS="backend,localhost,127.0.0.1,mylaptop"
```

## Production

Production uses `docker-compose.prod.yaml` with blue/green backend and frontend slots. See [PRODUCTION.md](PRODUCTION.md) for the deployment runbook.

Create a `docker.prod.env` and set the necessary configuration options.

```bash
nano docker.prod.env
```

Follow the [production runbook](PRODUCTION.md) to configure the image tags and start the services.

Deploy an app image tag with the blue/green deploy script.

```bash
python3 deploy.py deploy githash
```

Use the migration flow for deploys that require database maintenance.

```bash
python3 deploy.py migrate githash
```

### SSL Certificates Bootstrap

In order to bring up nginx we need to have SSL certificates. In order to do that we need to get nginx to run only on port 80, then run certbot to fetch the certs.

1. Modify `nginx/production/default.conf` to comment out the whole HTTPS server block between `{{HTTPS_SERVER_BLOCK_START}}` and `{{HTTPS_SERVER_BLOCK_END}}`.

2. Bring up nginx

```bash
docker compose -f docker-compose.prod.yaml up -d nginx
```

3. Run certbot:

```bash
docker compose run --rm certbot certonly \
  --webroot -w /var/www/certbot \
  -d decomp.me -d www.decomp.me \
  --email you@your-email.com \
  --agree-tos \
  --no-eff-email
```

4. Uncomment the 443 block and then send a reload trigger to nginx

```bash
docker compose exec nginx nginx -t # sanity check configuration OK
docker compose exec nginx nginx -s reload
```
