#!/usr/bin/env python3
"""
Auth Load Tester — ابزار لود-تست سیستم احراز هویت
شبیه‌سازی ثبت‌نام‌های همزمان با داده‌های جعلی برای تست عملکرد.

Usage:
    python3 load_tester.py                  # با config.json پیش‌فرض
    python3 load_tester.py --config my.json # با فایل config سفارشی
"""

import asyncio
import json
import os
import sys
import time
import random
import string
import argparse
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional

try:
    import aiohttp
except ImportError:
    print("ERROR: aiohttp not installed. Run: pip install aiohttp")
    sys.exit(1)

try:
    from faker import Faker
    fake = Faker()
except ImportError:
    fake = None
    print("[WARN] faker not installed, using basic random data generator")


# ============================================================
# Data Models
# ============================================================

@dataclass
class RequestResult:
    """نتیجه‌ی یک درخواست ثبت‌نام."""
    request_id: int
    status_code: int
    response_time_ms: float
    success: bool
    error: Optional[str] = None
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat(timespec="milliseconds")


@dataclass
class LoadTestReport:
    """گزارش نهایی لود-تست."""
    total_requests: int = 0
    successful: int = 0
    failed: int = 0
    avg_response_ms: float = 0.0
    min_response_ms: float = 0.0
    max_response_ms: float = 0.0
    p50_ms: float = 0.0
    p95_ms: float = 0.0
    p99_ms: float = 0.0
    requests_per_second: float = 0.0
    total_duration_seconds: float = 0.0
    errors: dict = field(default_factory=dict)


# ============================================================
# Data Generator
# ============================================================

def generate_random_string(length: int = 10) -> str:
    """تولید رشته تصادفی."""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))


def generate_registration_data(fields: dict, request_id: int) -> dict:
    """تولید داده‌های جعلی ثبت‌نام بر اساس فیلدهای config."""
    data = {}

    for field_name, field_type in fields.items():
        if field_type == "auto":
            if field_name == "username":
                if fake:
                    data[field_name] = fake.user_name() + str(request_id)
                else:
                    data[field_name] = f"user_{generate_random_string(8)}_{request_id}"

            elif field_name == "password":
                # رمز عبور ترکیبی قوی
                data[field_name] = f"P@ss{generate_random_string(8)}#{request_id}"

            elif field_name == "email":
                if fake:
                    data[field_name] = f"test_{request_id}_{fake.email()}"
                else:
                    data[field_name] = f"test_{request_id}_{generate_random_string(6)}@example.com"

            elif field_name == "phone":
                data[field_name] = f"+989{random.randint(100000000, 999999999)}"

            elif field_name == "first_name":
                data[field_name] = fake.first_name() if fake else f"Name{request_id}"

            elif field_name == "last_name":
                data[field_name] = fake.last_name() if fake else f"Last{request_id}"

            else:
                data[field_name] = generate_random_string(12)
        else:
            # مقدار ثابت از config
            data[field_name] = field_type

    return data


# ============================================================
# HTTP Client
# ============================================================

async def send_registration_request(
    session: aiohttp.ClientSession,
    url: str,
    data: dict,
    request_id: int,
    timeout: int = 30
) -> RequestResult:
    """ارسال یک درخواست ثبت‌نام و برگرداندن نتیجه."""
    start_time = time.perf_counter()

    try:
        async with session.post(
            url,
            json=data,
            timeout=aiohttp.ClientTimeout(total=timeout)
        ) as response:
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            success = response.status in (200, 201, 204)

            error_msg = None
            if not success:
                try:
                    body = await response.text()
                    error_msg = f"HTTP {response.status}: {body[:200]}"
                except:
                    error_msg = f"HTTP {response.status}"

            return RequestResult(
                request_id=request_id,
                status_code=response.status,
                response_time_ms=round(elapsed_ms, 2),
                success=success,
                error=error_msg
            )

    except asyncio.TimeoutError:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        return RequestResult(
            request_id=request_id,
            status_code=0,
            response_time_ms=round(elapsed_ms, 2),
            success=False,
            error="TIMEOUT"
        )
    except aiohttp.ClientError as e:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        return RequestResult(
            request_id=request_id,
            status_code=0,
            response_time_ms=round(elapsed_ms, 2),
            success=False,
            error=f"CONNECTION_ERROR: {str(e)[:100]}"
        )
    except Exception as e:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        return RequestResult(
            request_id=request_id,
            status_code=0,
            response_time_ms=round(elapsed_ms, 2),
            success=False,
            error=f"UNKNOWN: {str(e)[:100]}"
        )


# ============================================================
# Load Test Engine
# ============================================================

async def worker(
    worker_id: int,
    queue: asyncio.Queue,
    session: aiohttp.ClientSession,
    config: dict,
    results: list,
    progress: dict
):
    """یک worker که درخواست‌ها رو از صف می‌گیره و اجرا می‌کنه."""
    url = config["target_url"]
    fields = config["fields"]
    timeout = config.get("request_timeout", 30)
    delay_min = config.get("random_delay_min_ms", 50)
    delay_max = config.get("random_delay_max_ms", 500)

    while True:
        try:
            request_id = queue.get_nowait()
        except asyncio.QueueEmpty:
            break

        # تاخیر تصادفی برای شبیه‌سازی رفتار واقعی
        delay = random.uniform(delay_min, delay_max) / 1000.0
        await asyncio.sleep(delay)

        # تولید داده و ارسال
        data = generate_registration_data(fields, request_id)
        result = await send_registration_request(session, url, data, request_id, timeout)
        results.append(result)

        # بروزرسانی progress
        progress["done"] += 1
        if result.success:
            progress["ok"] += 1
        else:
            progress["fail"] += 1

        # نمایش پیشرفت هر ۵۰ درخواست
        if progress["done"] % 50 == 0 or progress["done"] == progress["total"]:
            pct = (progress["done"] / progress["total"]) * 100
            print(
                f"  [{pct:5.1f}%] done={progress['done']}/{progress['total']} "
                f"ok={progress['ok']} fail={progress['fail']} "
                f"last_ms={result.response_time_ms:.1f}"
            )

        queue.task_done()


async def run_load_test(config: dict) -> LoadTestReport:
    """اجرای اصلی لود-تست."""
    total = config["total_requests"]
    concurrent = config["concurrent_users"]
    ramp_up = config.get("ramp_up_seconds", 10)

    print(f"\n{'='*60}")
    print(f"  AUTH LOAD TESTER")
    print(f"{'='*60}")
    print(f"  Target:      {config['target_url']}")
    print(f"  Concurrent:  {concurrent} workers")
    print(f"  Total:       {total} requests")
    print(f"  Ramp-up:     {ramp_up}s")
    print(f"  Fields:      {list(config['fields'].keys())}")
    print(f"{'='*60}\n")

    # ساخت صف درخواست‌ها
    queue = asyncio.Queue()
    for i in range(total):
        await queue.put(i)

    results = []
    progress = {"done": 0, "ok": 0, "fail": 0, "total": total}

    # شروع تست
    start_time = time.perf_counter()

    connector = aiohttp.TCPConnector(limit=concurrent, limit_per_host=concurrent)
    async with aiohttp.ClientSession(connector=connector) as session:
        # Ramp-up: worker ها به تدریج اضافه می‌شن
        workers = []
        batch_size = max(1, concurrent // 5)  # ۵ مرحله ramp-up
        ramp_delay = ramp_up / 5

        for batch in range(0, concurrent, batch_size):
            batch_end = min(batch + batch_size, concurrent)
            for w in range(batch, batch_end):
                task = asyncio.create_task(
                    worker(w, queue, session, config, results, progress)
                )
                workers.append(task)

            if batch + batch_size < concurrent:
                await asyncio.sleep(ramp_delay)
                print(f"  [RAMP-UP] {batch_end}/{concurrent} workers active")

        # منتظر اتمام همه worker ها
        await asyncio.gather(*workers)

    total_duration = time.perf_counter() - start_time

    # تولید گزارش
    report = generate_report(results, total_duration)
    return report


# ============================================================
# Report Generator
# ============================================================

def generate_report(results: list, total_duration: float) -> LoadTestReport:
    """تولید گزارش آماری از نتایج."""
    report = LoadTestReport()
    report.total_requests = len(results)
    report.total_duration_seconds = round(total_duration, 2)

    if not results:
        return report

    report.successful = sum(1 for r in results if r.success)
    report.failed = report.total_requests - report.successful
    report.requests_per_second = round(report.total_requests / total_duration, 2)

    # آمار زمان پاسخ
    times = sorted([r.response_time_ms for r in results])
    report.avg_response_ms = round(sum(times) / len(times), 2)
    report.min_response_ms = round(times[0], 2)
    report.max_response_ms = round(times[-1], 2)

    # Percentile ها
    def percentile(data, pct):
        idx = int(len(data) * pct / 100)
        return data[min(idx, len(data) - 1)]

    report.p50_ms = round(percentile(times, 50), 2)
    report.p95_ms = round(percentile(times, 95), 2)
    report.p99_ms = round(percentile(times, 99), 2)

    # دسته‌بندی خطاها
    errors = {}
    for r in results:
        if r.error:
            key = r.error.split(":")[0] if ":" in r.error else r.error
            errors[key] = errors.get(key, 0) + 1
    report.errors = errors

    return report


def print_report(report: LoadTestReport) -> str:
    """چاپ گزارش به فرمت خوانا."""
    lines = []
    lines.append(f"\n{'='*60}")
    lines.append(f"  LOAD TEST REPORT")
    lines.append(f"{'='*60}")
    lines.append(f"  Total Requests:     {report.total_requests}")
    lines.append(f"  Successful:         {report.successful} ({report.successful/max(1,report.total_requests)*100:.1f}%)")
    lines.append(f"  Failed:             {report.failed} ({report.failed/max(1,report.total_requests)*100:.1f}%)")
    lines.append(f"  Duration:           {report.total_duration_seconds}s")
    lines.append(f"  Throughput:         {report.requests_per_second} req/s")
    lines.append(f"")
    lines.append(f"  Response Times:")
    lines.append(f"    Min:              {report.min_response_ms} ms")
    lines.append(f"    Avg:              {report.avg_response_ms} ms")
    lines.append(f"    P50 (median):     {report.p50_ms} ms")
    lines.append(f"    P95:              {report.p95_ms} ms")
    lines.append(f"    P99:              {report.p99_ms} ms")
    lines.append(f"    Max:              {report.max_response_ms} ms")

    if report.errors:
        lines.append(f"")
        lines.append(f"  Error Breakdown:")
        for err, count in sorted(report.errors.items(), key=lambda x: -x[1]):
            lines.append(f"    {err}: {count}")

    lines.append(f"{'='*60}")

    output = "\n".join(lines)
    print(output)
    return output


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Auth System Load Tester")
    parser.add_argument("--config", default="config.json", help="Path to config JSON")
    parser.add_argument("--report", default="report.txt", help="Path to save report")
    args = parser.parse_args()

    # بارگذاری config
    config_path = args.config
    if not os.path.isabs(config_path):
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), config_path)

    if not os.path.exists(config_path):
        print(f"[ERROR] Config file not found: {config_path}")
        print(f"[INFO] Creating default config...")
        # ساخت config پیش‌فرض
        default = {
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
        with open(config_path, "w") as f:
            json.dump(default, f, indent=4)
        print(f"[INFO] Default config written to: {config_path}")
        print(f"[INFO] Edit the target_url and fields, then run again.")
        sys.exit(0)

    with open(config_path, "r") as f:
        config = json.load(f)

    # اجرای تست
    report = asyncio.run(run_load_test(config))

    # چاپ و ذخیره‌ی گزارش
    report_text = print_report(report)

    report_path = args.report
    if not os.path.isabs(report_path):
        report_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), report_path)

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_text)
        f.write(f"\n\nTimestamp: {datetime.now().isoformat()}\n")
    print(f"\n[INFO] Report saved to: {report_path}")


if __name__ == "__main__":
    main()
