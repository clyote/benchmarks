"""Runs one command (or a function) and samples the machine and the cgroups every 0.25 s."""
import glob, os, subprocess, threading, time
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

class Watch:
    def __init__(self, own=None):
        self.own, self.stop = own, False
    def __enter__(self):
        self.idle, self.cpu0 = machine()
        self.first = {g: group(g)[2] for g in groups(self.own)}
        self.last, self.anon, self.current, self.used = dict(self.first), 0, 0, self.idle
        self.t0 = time.time()
        self.thread = threading.Thread(target=self.loop, daemon=True); self.thread.start()
        return self
    def sample(self):
        seen = {g: group(g) for g in groups(self.own)}
        self.anon = max(self.anon, sum(s[0] for s in seen.values()))
        self.current = max(self.current, sum(s[1] for s in seen.values()))
        self.last.update({g: s[2] for g, s in seen.items() if s[2]})
        self.used = max(self.used, machine()[0])
    def loop(self):
        while not self.stop:
            self.sample(); time.sleep(0.25)
    def __exit__(self, *_):
        self.wall = time.time() - self.t0
        self.stop = True; self.thread.join(); self.sample()
        self.cpu_machine = machine()[1] - self.cpu0
        self.cpu_groups = sum(v - self.first.get(g, 0) for g, v in self.last.items())
    def result(self):
        peak = int(words(self.own + "/memory.peak") or 0) / MB if self.own else None
        return {"wall_s": round(self.wall, 2), "cpu_s_machine": round(self.cpu_machine, 2), "cpu_s_product": round(self.cpu_groups, 2),
                "mem_anon_peak_mb": round(self.anon, 1), "mem_cgroup_peak_mb": round(max(self.current, peak or 0), 1),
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

def run(command, own, cwd=None, env=None, timeout=3600):
    with Watch(own) as w:
        try:
            p = subprocess.run(["sh", "-c", f'echo $$ > {own}/cgroup.procs; exec "$@"', "sh", *command], cwd=cwd, env=env,
                               capture_output=True, text=True, timeout=timeout)
            code, tail = p.returncode, (p.stdout + p.stderr)[-1500:]
        except subprocess.TimeoutExpired:
            code, tail = "timeout", ""
    r = w.result() | {"exit": code}
    events = words(own + "/memory.events")
    r["oom_kills"] = int(dict(l.split() for l in events.splitlines()).get("oom_kill", 0)) if events else 0
    if code != 0:
        r["tail"] = tail
    return r
