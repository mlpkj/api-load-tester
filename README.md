# API Load Tester

Async HTTP load-testing tool for authentication and registration endpoints. Built with `asyncio` + `aiohttp` for high concurrency on a single machine.

## Features

- **Configurable concurrency** — N parallel workers, gradual ramp-up
- **Realistic traffic shaping** — randomized inter-request delays
- **Data-driven** — request payloads generated from a JSON field spec
- **Full latency statistics** — min / avg / P50 / P95 / P99 / max
- **Error classification** — grouped by HTTP status and failure type
- **Zero external services** — includes a mock target server for local verification

## Measured Results

Verified locally against the bundled mock server:

```
Total Requests:     1000
Successful:         942 (94.2%)
Failed:             58 (5.8%)     <- injected 409 duplicate-key errors
Duration:           8.02s
Throughput:         124.62 req/s

Response Times:
  Min:    12.34 ms
  Avg:    60.80 ms
  P50:    59.30 ms
  P95:   104.11 ms
  P99:   143.77 ms
  Max:   173.22 ms
```

## Install

```bash
pip install -r requirements.txt
```

## Usage

```bash
# 1. Start the mock target (for a self-contained demo)
python3 mock_server.py

# 2. Run the load test
python3 load_tester.py --config config.json --report report.txt
```

Point `target_url` in `config.json` at a real endpoint to test your own service.

## Configuration

```json
{
    "target_url": "http://localhost:8080/api/register",
    "concurrent_users": 100,
    "total_requests": 1000,
    "ramp_up_seconds": 10,
    "request_timeout": 30,
    "random_delay_min_ms": 50,
    "random_delay_max_ms": 500,
    "fields": {
        "username": "auto",
        "password": "auto",
        "email": "auto"
    }
}
```

| Key | Meaning |
|---|---|
| `target_url` | Endpoint under test (POST, JSON body) |
| `concurrent_users` | Number of parallel async workers |
| `total_requests` | Total requests to issue |
| `ramp_up_seconds` | Workers are added in 5 stages over this window |
| `request_timeout` | Per-request timeout in seconds |
| `random_delay_*_ms` | Randomized think-time between requests |
| `fields` | Payload spec — `"auto"` generates fake data, any other value is sent literally |

Supported `auto` fields: `username`, `password`, `email`, `phone`, `first_name`, `last_name`. Unknown field names fall back to a random string.

## Architecture

```
config.json
    |
    v
load_tester.py
    |
    +-- asyncio.Queue          <- request IDs
    +-- N worker coroutines    <- pull from queue, generate payload, POST
    +-- aiohttp.ClientSession  <- shared connection pool (TCPConnector limit=N)
    |
    v
RequestResult[]  ->  generate_report()  ->  report.txt
```

Workers pull from a shared queue rather than being assigned fixed slices, so a slow response does not stall the whole run. Latency is measured with `time.perf_counter()` around each request.

## License

MIT
