"""Evalúa las consultas con series sintéticas mediante promtool, sin el servidor."""
import json
from pathlib import Path
import subprocess
import tempfile

import vista_hdd


def main():
    storage, health = vista_hdd.build(*(
        json.loads((vista_hdd.STACK / f).read_bytes())
        for f in ("grafana/dashboards/discos.json", "opcionales/nvme.json")))
    queries = {}
    for dashboard in (storage, health):
        for panel in dashboard["panels"]:
            if dashboard is storage and panel["id"] < 700:
                continue
            for t in panel.get("targets", []):
                queries[str(panel["id"])+t["refId"]] = t["expr"].replace("$__rate_interval", "2m")

    base = '{job="node",host="debian",instance="local"'
    inputs = []

    def series(key, values, drive=""):
        labels = base + (',device="'+drive+'"' if drive else "") + '}'
        inputs.append({"series": key+labels, "values": values})

    series("up", "1+0x9")
    for mode in ("fs", "smart"):
        series("homelab_hdd_"+mode+"_timestamp_seconds", "0+60x9")
        series("homelab_hdd_"+mode+"_success", "1+0x9")
    series("homelab_hdd_device_info", "1+0x9", "sdz")
    for suffix, amount in [("mount_state", 1), ("used_bytes", 7), ("size_bytes", 10), ("avail_bytes", 3),
                           ("temperature_celsius", 28), ("standby", 0), ("healthy", 1)]:
        series("homelab_hdd_"+suffix, str(amount)+"+0x9")
    for drive, multiplier in [("sdz", 1), ("sda", 10)]:
        for field, delta in [("read_bytes", 600), ("written_bytes", 1200), ("reads_completed", 60),
                             ("writes_completed", 120), ("read_time_seconds", 3),
                             ("write_time_seconds", 12), ("io_time_seconds", 30)]:
            series("node_disk_"+field+"_total", f"0+{delta*multiplier}x9", drive)

    tests = []
    for key, value in {"702A": 1, "705A": 70, "707A": 50, "708A": 10, "708B": 20,
                       "709A": 1, "709B": 2, "710A": 50, "710B": 100, "711A": None,
                       "3A": 0, "4A": 1, "5A": 28}.items():
        tests.append(dict(expr="sum("+queries[key]+")", eval_time="6m",
                          exp_samples=[] if value is None else [{"labels": "{}", "value": value}]))
    tests.append(dict(expr=queries["702A"], eval_time="13m", exp_samples=[]))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"queries.yaml"
        path.write_text(json.dumps({"tests": [dict(interval="1m", input_series=inputs,
                                                   promql_expr_test=tests)]}))
        subprocess.run(["promtool", "test", "rules", path], check=True)
    subprocess.run(["promtool", "test", "rules", "hdd.rules.test.yaml"],
                   cwd=Path(__file__).parent, check=True)


if __name__ == "__main__":
    main()
