import httpx
import numpy as np

PROM_URL = "http://prometheus:9090"

QUERIES = {
    "cpu": '100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[1m])) * 100)',
    "mem": '(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) * 100',
    "disk": '(1 - node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"}) * 100',
}


def _instant(client: httpx.Client, expr: str) -> float:
    r = client.get(f"{PROM_URL}/api/v1/query", params={"query": expr}, timeout=5.0)
    r.raise_for_status()
    data = r.json()["data"]["result"]
    if not data:
        return 0.0
    return float(data[0]["value"][1])


def _range(client: httpx.Client, expr: str, window_s: int = 300, step_s: int = 15):
    end = int(__import__("time").time())
    start = end - window_s
    r = client.get(
        f"{PROM_URL}/api/v1/query_range",
        params={"query": expr, "start": start, "end": end, "step": step_s},
        timeout=5.0,
    )
    r.raise_for_status()
    result = r.json()["data"]["result"]
    if not result:
        return np.array([])
    values = [float(v[1]) for v in result[0]["values"]]
    return np.array(values)


def current_features(client: httpx.Client) -> np.ndarray:
    """Features for the most recent point: [cpu, mem, disk, cpu_mean, cpu_std, cpu_delta]."""
    cpu_series = _range(client, QUERIES["cpu"])
    cpu = _instant(client, QUERIES["cpu"])
    mem = _instant(client, QUERIES["mem"])
    disk = _instant(client, QUERIES["disk"])

    if cpu_series.size >= 2:
        cpu_mean = float(np.mean(cpu_series))
        cpu_std = float(np.std(cpu_series))
        cpu_delta = float(cpu_series[-1] - cpu_series[-2])
    else:
        cpu_mean = cpu
        cpu_std = 0.0
        cpu_delta = 0.0

    return np.array([cpu, mem, disk, cpu_mean, cpu_std, cpu_delta], dtype=float)


def baseline_matrix(client: httpx.Client, minutes: int = 30) -> np.ndarray:
    """Build a feature matrix from the last `minutes` of history, sampled per step."""
    cpu_series = _range(client, QUERIES["cpu"], window_s=minutes * 60, step_s=15)
    mem_series = _range(client, QUERIES["mem"], window_s=minutes * 60, step_s=15)
    disk_series = _range(client, QUERIES["disk"], window_s=minutes * 60, step_s=15)

    n = min(len(cpu_series), len(mem_series), len(disk_series))
    if n < 5:
        raise RuntimeError(f"not enough baseline points ({n})")

    rows = []
    for i in range(2, n):
        window = cpu_series[max(0, i - 20): i + 1]
        rows.append([
            float(cpu_series[i]),
            float(mem_series[i]),
            float(disk_series[i]),
            float(np.mean(window)),
            float(np.std(window)),
            float(cpu_series[i] - cpu_series[i - 1]),
        ])
    return np.array(rows, dtype=float)
