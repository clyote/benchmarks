"""Runs one command (or a function) and samples the machine and the cgroups while it runs."""
import glob, gzip, math, os, re, subprocess, threading, time
MB = 1048576

def words(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""

def machine():
    m = {l.split(":")[0]: int(l.split()[1]) for l in words("/proc/meminfo").splitlines()}
    c = [int(x) for x in words("/proc/stat").splitlines()[0].split()[1:9]]
    return (m["MemTotal"] - m["MemAvailable"]) / 1024, (sum(c) - c[3] - c[4]) / os.sysconf("SC_CLK_TCK")

def group(path):
    stat = dict(l.split() for l in words(path + "/memory.stat").splitlines() if len(l.split()) == 2)
    cpu = dict(l.split() for l in words(path + "/cpu.stat").splitlines())
    return (int(stat.get("anon", 0)) / MB, int(words(path + "/memory.current") or 0) / MB, int(cpu.get("usage_usec", 0)) / 1e6)

def groups(own):
    return ([own] if own else []) + glob.glob("/sys/fs/cgroup/system.slice/docker-*.scope")

def wire():
    """Bytes received, bytes sent (network, without the loopback) and bytes written to disk, of the whole machine."""
    rx = tx = 0
    for l in words("/proc/net/dev").splitlines()[2:]:
        name, v = l.split(":", 1)
        if re.match(r"(ens|eth|enp)", name.strip()):
            v = v.split(); rx += int(v[0]); tx += int(v[8])
    disks = [l.split() for l in words("/proc/diskstats").splitlines()]
    return rx, tx, sum(int(d[9]) * 512 for d in disks if re.fullmatch(r"sd[a-z]|vd[a-z]|nvme\d+n\d+", d[2]))

def spread(values, digits=1):
    """Lowest, mean, median, 95th percentile and highest of the samples."""
    v = sorted(values)
    if not v:
        return None
    at = lambda q: v[min(len(v) - 1, math.ceil(q * len(v)) - 1 if q else 0)]
    return {k: round(x, digits) for k, x in (("min", v[0]), ("mean", sum(v) / len(v)), ("median", at(.5)), ("p95", at(.95)), ("max", v[-1]))}

class Watch:
    """Memory every 0.25 s. Processor use over windows of 1 s, where 100 % is one whole processor. Every sample is kept."""
    def __init__(self, own=None):
        self.own, self.stop, self.rows = own, False, []
    def __enter__(self):
        self.idle, self.cpu0 = machine()
        self.first = {g: group(g)[2] for g in groups(self.own)}
        self.last, self.used, self.wire0 = dict(self.first), self.idle, wire()
        self.t0 = time.time(); self.m0 = time.monotonic()
        self.thread = threading.Thread(target=self.loop, daemon=True); self.thread.start()
        return self
    def spent(self):
        return sum(v - self.first.get(g, 0) for g, v in self.last.items())
    def sample(self):
        now = time.monotonic() - self.m0
        seen = {g: group(g) for g in groups(self.own)}
        self.last.update({g: s[2] for g, s in seen.items() if s[2]})
        self.used = max(self.used, machine()[0])
        w = [(x - y) / MB for x, y in zip(wire(), self.wire0)]
        self.rows.append((now, sum(s[0] for s in seen.values()), sum(s[1] for s in seen.values()), self.spent(), *w))
    def loop(self):
        while not self.stop:
            self.sample(); time.sleep(0.25)
    def __exit__(self, *_):
        self.wall = time.monotonic() - self.m0
        self.stop = True; self.thread.join(); self.sample()
        self.cpu_machine = machine()[1] - self.cpu0
    def cpu_percent(self):
        out, i = [], 0
        for j in range(1, len(self.rows)):
            dt = self.rows[j][0] - self.rows[i][0]
            if dt >= 1:
                out.append(100 * (self.rows[j][3] - self.rows[i][3]) / dt); i = j
        if not out and self.wall:                       # a run of less than a second
            out = [100 * self.spent() / self.wall]
        return out
    def series(self, path):
        with gzip.open(path, "wt") as f:
            f.write("seconds,memory_mb,memory_with_cache_mb,cpu_seconds,received_mb,sent_mb,disk_written_mb\n")
            f.writelines(",".join(f"{x:.3f}" for x in r) + "\n" for r in self.rows)
    def result(self):
        during = [r for r in self.rows if r[0] <= self.wall] or self.rows
        settled = [r for r in during if r[0] >= 1] or during   # the first second is the start of the process
        peak = int(words(self.own + "/memory.peak") or 0) / MB if self.own else 0
        end = self.rows[-1]
        read = next((r[0] for r in self.rows if r[4] >= .99 * end[4]), None)   # 99 % of what was received: the reading is over
        return {"wall_s": round(self.wall, 2), "started": round(self.t0, 3), "cpu_s_machine": round(self.cpu_machine, 2), "cpu_s_product": round(self.spent(), 2),
                "memory_mb": spread([r[1] for r in settled]), "memory_with_cache_mb": spread([r[2] for r in settled]), "memory_with_cache_peak_mb": round(max(peak, max(r[2] for r in during)), 1),
                "cpu_percent": spread(self.cpu_percent()), "processors": os.cpu_count(), "samples": len(during),
                "read_end_s": round(read, 1) if read else None, "received_mb": round(end[4], 1), "sent_mb": round(end[5], 1), "disk_written_mb": round(end[6], 1),
                "mem_machine_before_mb": round(self.idle), "mem_machine_peak_mb": round(self.used)}

def own_group(name, limit_mb=None):
    base = "/sys/fs/cgroup/bench"
    os.makedirs(base, exist_ok=True)
    for f in ("/sys/fs/cgroup/cgroup.subtree_control", base + "/cgroup.subtree_control"):
        with open(f, "w") as h:
            h.write("+cpu +memory")
    path = f"{base}/{name}"
    os.makedirs(path, exist_ok=True)
    if limit_mb:
        for f, v in (("memory.max", limit_mb * MB), ("memory.swap.max", 0)):
            with open(f"{path}/{f}", "w") as h:
                h.write(str(v))
    return path

def run(command, own, cwd=None, env=None, timeout=3600, series=None):
    with Watch(own) as w:
        try:
            p = subprocess.run(["sh", "-c", f'echo $$ > {own}/cgroup.procs; exec "$@"', "sh", *command], cwd=cwd, env=env,
                               capture_output=True, text=True, timeout=timeout)
            code, tail = p.returncode, (p.stdout + p.stderr)[-1500:]
        except subprocess.TimeoutExpired:
            code, tail = "timeout", ""
    r = w.result() | {"exit": code}
    if series:
        w.series(series)
    events = words(own + "/memory.events")
    r["oom_kills"] = int(dict(l.split() for l in events.splitlines()).get("oom_kill", 0)) if events else 0
    if code != 0:
        r["tail"] = tail
    return r
