import argparse
import shlex
import sys
from dataclasses import dataclass


@dataclass
class QuorumReport:
    n: int
    nr: int
    nw: int
    rule1_ok: bool
    rule2_ok: bool
    valid: bool
    read_write_overlap: int
    write_write_overlap: int
    read_fault_tolerance: int
    write_fault_tolerance: int
    profile: str
    reason: str


def validate_quorum(n: int, nr: int, nw: int) -> QuorumReport:
    """Validate Gifford's quorum voting inequalities: NR + NW > N and NW > N / 2."""
    if n < 1 or not (1 <= nr <= n) or not (1 <= nw <= n):
        return QuorumReport(
            n=n, nr=nr, nw=nw,
            rule1_ok=False, rule2_ok=False, valid=False,
            read_write_overlap=0, write_write_overlap=0,
            read_fault_tolerance=0, write_fault_tolerance=0,
            profile="INVALID (Out of bounds)",
            reason=f"Require N >= 1 and 1 <= NR, NW <= N (got N={n}, NR={nr}, NW={nw}).",
        )

    rule1_ok = (nr + nw) > n
    rule2_ok = (2 * nw) > n
    valid = rule1_ok and rule2_ok
    rw_overlap = max(0, nr + nw - n)
    ww_overlap = max(0, 2 * nw - n)
    r_tol = n - nr
    w_tol = n - nw

    if not valid:
        reasons = []
        if not rule1_ok:
            reasons.append(f"Rule 1 failed: NR + NW = {nr + nw} <= {n} (reads may miss latest write)")
        if not rule2_ok:
            reasons.append(f"Rule 2 failed: NW = {nw} <= {n / 2:.1f} (concurrent writes may split-brain)")
        profile = "INVALID"
        reason = "; ".join(reasons)
    else:
        if nr == 1 and nw == n:
            profile = "Read-Heavy (ROWA)"
        elif nr < nw:
            profile = "Read-Optimized"
        elif nw == (n // 2) + 1 and nr == (n // 2) + 1:
            profile = "Balanced Majority (Min Write Quorum)"
        elif nw == (n // 2) + 1 and nr > nw:
            profile = "Write-Optimized (Min NW)"
        else:
            profile = "Valid Custom Quorum"
        reason = (
            f"Valid: NR+NW={nr + nw}>{n} (RW overlap >= {rw_overlap}), "
            f"NW={nw}>{n / 2:.1f} (WW overlap >= {ww_overlap}); "
            f"tolerates {r_tol} read crashes, {w_tol} write crashes."
        )

    return QuorumReport(
        n=n, nr=nr, nw=nw,
        rule1_ok=rule1_ok, rule2_ok=rule2_ok, valid=valid,
        read_write_overlap=rw_overlap, write_write_overlap=ww_overlap,
        read_fault_tolerance=r_tol, write_fault_tolerance=w_tol,
        profile=profile, reason=reason,
    )


@dataclass
class VersionedValue:
    value: str
    version: int


class Replica:
    def __init__(self, name: str):
        self.name = name
        self.alive = True
        self.store: dict[str, VersionedValue] = {}

    def read(self, key: str) -> VersionedValue | None:
        if not self.alive:
            raise RuntimeError(f"{self.name} is DOWN")
        return self.store.get(key)

    def write(self, key: str, value: str, version: int) -> None:
        if not self.alive:
            raise RuntimeError(f"{self.name} is DOWN")
        current = self.store.get(key)
        if current is None or version >= current.version:
            self.store[key] = VersionedValue(value=value, version=version)


class QuorumKVStore:
    """Simulated N-replica key-value store enforcing Gifford's voting rules."""

    def __init__(self, n: int, nr: int, nw: int, enforce_rules: bool = True):
        self.report = validate_quorum(n, nr, nw)
        if enforce_rules and not self.report.valid:
            raise ValueError(self.report.reason)
        self.n = n
        self.nr = nr
        self.nw = nw
        self.enforce_rules = enforce_rules
        self.replicas = [Replica(f"R{i + 1}") for i in range(n)]
        self.order = [r.name for r in self.replicas]

    def set_quorum(self, nr: int, nw: int) -> None:
        rep = validate_quorum(self.n, nr, nw)
        if self.enforce_rules and not rep.valid:
            raise ValueError(rep.reason)
        self.nr, self.nw, self.report = nr, nw, rep
        print(f"[CONFIG] N={self.n}, NR={nr}, NW={nw} -> {rep.profile} | {rep.reason}")

    def _select_quorum(self, needed: int) -> list[Replica]:
        by_name = {r.name: r for r in self.replicas}
        ordered = [by_name[name] for name in self.order]
        alive = [r for r in ordered if r.alive]
        if len(alive) < needed:
            raise RuntimeError(
                f"QUORUM_FAILED: only {len(alive)} alive replicas available, need {needed}"
            )
        return alive[:needed]

    def crash(self, name: str) -> None:
        for r in self.replicas:
            if r.name == name:
                r.alive = False
                print(f"[CLUSTER] {name} CRASHED (alive={sum(x.alive for x in self.replicas)}/{self.n})")
                return
        raise KeyError(f"Unknown replica {name}")

    def recover(self, name: str) -> None:
        for r in self.replicas:
            if r.name == name:
                r.alive = True
                print(f"[CLUSTER] {name} RECOVERED (alive={sum(x.alive for x in self.replicas)}/{self.n})")
                return
        raise KeyError(f"Unknown replica {name}")

    def write(self, key: str, value: str) -> VersionedValue:
        quorum = self._select_quorum(self.nw)
        max_ver = max((r.read(key).version if r.read(key) else 0) for r in quorum)
        new_ver = max_ver + 1
        for r in quorum:
            r.write(key, value, new_ver)
        names = [r.name for r in quorum]
        print(f"[WRITE] key='{key}' val='{value}' v={new_ver} -> quorum={names} (NW={self.nw})")
        return VersionedValue(value=value, version=new_ver)

    def read(self, key: str) -> VersionedValue | None:
        quorum = self._select_quorum(self.nr)
        votes = [(r.name, r.read(key)) for r in quorum]
        best: VersionedValue | None = None
        for _, rec in votes:
            if rec is not None and (best is None or rec.version > best.version):
                best = rec
        summary = ", ".join(f"{n}:v{rec.version if rec else 0}" for n, rec in votes)
        result_str = f"'{best.value}' (v={best.version})" if best else "None (v=0)"
        print(f"[READ ] key='{key}' -> {result_str} | quorum=[{summary}] (NR={self.nr})")
        return best

    def print_status(self) -> None:
        print(f"Cluster N={self.n}, NR={self.nr}, NW={self.nw} ({self.report.profile}), order={self.order}")
        for r in self.replicas:
            state = "UP" if r.alive else "DOWN"
            items = {k: f"{v.value}@v{v.version}" for k, v in r.store.items()}
            print(f"  {r.name} [{state}]: {items}")


HELP = """Commands:
  check N NR NW          Validate Gifford inequalities (NR+NW>N and NW>N/2)
  config NR NW           Change active NR, NW thresholds
  order R1 R2 ... RN     Set replica selection order
  put KEY VALUE          Write key/value to NW replicas
  get KEY                Read key from NR replicas (highest version wins)
  crash R<id>            Simulate replica crash
  recover R<id>          Recover crashed replica
  status                 Show cluster config and replica states
  help                   Show this help
  quit                   Exit"""


def print_check(n: int, nr: int, nw: int) -> QuorumReport:
    rep = validate_quorum(n, nr, nw)
    print(f"Config (N={rep.n}, NR={rep.nr}, NW={rep.nw}) -> {rep.profile}")
    print(f"  Rule 1 (NR + NW > N): {'PASS' if rep.rule1_ok else 'FAIL'} ({rep.nr + rep.nw} vs {rep.n})")
    print(f"  Rule 2 (NW > N / 2) : {'PASS' if rep.rule2_ok else 'FAIL'} ({rep.nw} vs {rep.n / 2:.1f})")
    print(f"  Detail              : {rep.reason}")
    return rep


def run_interactive(n: int, nr: int, nw: int, unsafe: bool):
    store = QuorumKVStore(n, nr, nw, enforce_rules=not unsafe)
    print(f"[QUORUM_KV] Initialized N={n}, NR={nr}, NW={nw} ({store.report.profile})")
    print(HELP)
    while True:
        try:
            parts = shlex.split(input("quorum> "))
            if not parts:
                continue
            cmd = parts[0]
            if cmd == "quit" and len(parts) == 1:
                break
            elif cmd == "help" and len(parts) == 1:
                print(HELP)
            elif cmd == "check" and len(parts) == 4:
                print_check(int(parts[1]), int(parts[2]), int(parts[3]))
            elif cmd == "config" and len(parts) == 3:
                store.set_quorum(int(parts[1]), int(parts[2]))
            elif cmd == "order" and len(parts) == n + 1 and set(parts[1:]) == {r.name for r in store.replicas}:
                store.order = parts[1:]
                print(f"[ORDER] {store.order}")
            elif cmd == "put" and len(parts) == 3:
                store.write(parts[1], parts[2])
            elif cmd == "get" and len(parts) == 2:
                store.read(parts[1])
            elif cmd == "crash" and len(parts) == 2:
                store.crash(parts[1])
            elif cmd == "recover" and len(parts) == 2:
                store.recover(parts[1])
            elif cmd == "status" and len(parts) == 1:
                store.print_status()
            else:
                print("Invalid command. Type 'help'.")
        except (ValueError, KeyError, RuntimeError) as exc:
            print(f"ERROR: {exc}")
        except (EOFError, KeyboardInterrupt):
            break


def main():
    parser = argparse.ArgumentParser(description="Lect 06: Gifford Quorum-Based Key-Value Store")
    parser.add_argument("--check", nargs=3, type=int, metavar=("N", "NR", "NW"), help="Validate a single (N, NR, NW) tuple")
    parser.add_argument("--n", type=int, default=5, help="Total replicas N (default: 5)")
    parser.add_argument("--nr", type=int, default=3, help="Read quorum NR (default: 3)")
    parser.add_argument("--nw", type=int, default=3, help="Write quorum NW (default: 3)")
    parser.add_argument("--unsafe", action="store_true", help="Allow invalid NR/NW to observe stale-read anomalies")
    args = parser.parse_args()

    if args.check:
        rep = print_check(*args.check)
        sys.exit(0 if rep.valid else 1)

    run_interactive(args.n, args.nr, args.nw, args.unsafe)


if __name__ == "__main__":
    main()
