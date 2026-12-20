"""Paper 2 testbed: deploy contracts, run committee relayers, a shielded router, a guardian and governance
scenarios on the three chains that net2.py brings up.

    python xc.py latency  --minutes 6
    python xc.py guardian --minutes 5 --detect 60
    python xc.py capture  --timelock 90 --veto-after 45
    python xc.py capture  --timelock 30 --veto-after 60

Each run deploys a fresh set of contracts and writes results/<scenario>_<tag>.json.
"""
import argparse, json, math, os, random, threading, time
from web3 import Web3
from eth_account import Account
from eth_account.messages import encode_defunct

import net2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = json.load(open(os.path.join(ROOT, "contracts", "build", "combined.json")))["contracts"]
CID = {c: net2.CHAINS[c]["id"] for c in "ABC"}
# bridges: id -> (src, dst, per-message risk); all committee relays, 2-of-3 signers
BRIDGES = {0: ("A", "B", 2e-4), 1: ("B", "C", 1e-4), 2: ("A", "C", 2e-4)}
EPOCH = 30.0                     # testbed epoch (s); the simulator uses 300 s
MICRO = 1_000_000


def art(name):
    k = [k for k in BUILD if k.endswith(":" + name)][0]
    return BUILD[k]["abi"], "0x" + BUILD[k]["bin"]


class Chain:
    def __init__(self, name):
        self.name = name
        self.w3 = Web3(Web3.HTTPProvider(net2.url(name), request_kwargs={"timeout": 20}))
        self.nonces, self.lock = {}, threading.Lock()

    def send(self, role, fn=None, deploy=None, gas=3_000_000):
        acct = Account.from_key(net2.key(role))
        with self.lock:
            if role not in self.nonces:
                self.nonces[role] = self.w3.eth.get_transaction_count(acct.address, "pending")
            n = self.nonces[role]; self.nonces[role] += 1
        tx = dict(chainId=CID[self.name], nonce=n, gas=gas, maxFeePerGas=20 * 10 ** 9, maxPriorityFeePerGas=10 ** 9,
                  **{"from": acct.address})
        tx = deploy.build_transaction(tx) if deploy is not None else fn.build_transaction(tx)
        signed = acct.sign_transaction(tx)
        return self.w3.eth.send_raw_transaction(signed.raw_transaction)

    def wait(self, h, timeout=60):
        return self.w3.eth.wait_for_transaction_receipt(h, timeout=timeout, poll_latency=0.2)

    def deploy(self, role, name, *args):
        abi, bin_ = art(name)
        r = self.wait(self.send(role, deploy=self.w3.eth.contract(abi=abi, bytecode=bin_).constructor(*args), gas=6_000_000))
        assert r.status == 1, name
        return self.w3.eth.contract(address=r.contractAddress, abi=abi)


def committee(b):
    return [Account.from_key(net2.key(f"committee-{b}-{i}")) for i in range(3)]


def sign(b, src, n, payload, value, keys):
    h = Web3.solidity_keccak(["uint8", "uint64", "uint256", "bytes32", "uint256"], [b, CID[src], n, payload, value])
    sigs = sorted(((Account.sign_message(encode_defunct(primitive=h), private_key=k.key), k.address) for k in keys),
                  key=lambda x: int(x[1], 16))
    return [s.v for s, _ in sigs], [s.r.to_bytes(32, "big") for s, _ in sigs], [s.s.to_bytes(32, "big") for s, _ in sigs]


class Testbed:
    def __init__(self, timelock=3600, mask=0b111, budget=0.15):
        self.ch = {c: Chain(c) for c in "ABC"}
        B = self.ch["B"]
        members = [net2.addr(f"m{i}") for i in range(1, 6)]
        self.gov = B.deploy("deployer", "Governance", members, 3, net2.addr("guardian"), timelock, mask,
                            int(budget * MICRO))
        self.outbox = {c: self.ch[c].deploy("deployer", "Outbox") for c in "ABC"}
        self.inbox = {c: self.ch[c].deploy("deployer", "Inbox", self.gov.address if c == "B" else
                                           "0x" + "00" * 20) for c in "ABC"}
        hs = []
        for b, (s, d, _) in BRIDGES.items():
            hs.append((d, self.ch[d].send("deployer", self.inbox[d].functions.setCommittee(b, [k.address for k in committee(b)], 2))))
        for d, h in hs:
            assert self.ch[d].wait(h).status == 1
        self.t0 = time.time()
        self.stop = threading.Event()
        self.log = dict(sent=[], delivered={}, forged=[], gov=[], epochs=[], refused=[], deferred=0)
        self.compromised = set()

    # ---------------------------------------------------------------- relayer (one thread per bridge)
    def relayer(self, b):
        src, dst, _ = BRIDGES[b]
        S, D = self.ch[src], self.ch[dst]
        out, inb = self.outbox[src], self.inbox[dst]
        role = f"relayer{b}"
        frm = S.w3.eth.block_number
        forged = 0
        while not self.stop.is_set():
            try:
                head = S.w3.eth.block_number
                if head >= frm:
                    for ev in out.events.Sent.get_logs(from_block=frm, to_block=head):
                        a = ev["args"]
                        if a["bridge"] != b:
                            continue
                        v, r, s = sign(b, src, a["nonce"], a["payload"], a["value"], committee(b)[:2])
                        self._deliver(D, role, inb, b, src, a["nonce"], a["payload"], a["value"], v, r, s, forged=False)
                    frm = head + 1
                if b in self.compromised:                     # stolen keys: forge one message a second
                    forged += 1
                    n, payload, value = 10 ** 9 + forged, os.urandom(32), 10
                    v, r, s = sign(b, src, n, payload, value, committee(b)[:2])
                    self._deliver(D, "attacker", inb, b, src, n, payload, value, v, r, s, forged=True)
            except Exception as e:
                print("relayer", b, repr(e)[:200], flush=True)
            time.sleep(1.0)

    def _deliver(self, D, role, inb, b, src, n, payload, value, v, r, s, forged):
        h = D.send(role, inb.functions.deliver(b, CID[src], n, payload, value, v, r, s), gas=400_000)
        rec = dict(t=time.time() - self.t0, bridge=b, nonce=n, value=value, tx=h.hex(), forged=forged)
        threading.Thread(target=self._confirm, args=(D, h, rec), daemon=True).start()

    def _confirm(self, D, h, rec):
        try:
            r = D.wait(h)
            rec["ok"] = r.status == 1
            rec["t_incl"] = time.time() - self.t0
        except Exception as e:
            rec["ok"] = False; rec["err"] = repr(e)[:120]
        (self.log["forged"] if rec["forged"] else self.log["refused"] if not rec["ok"] else []).append(rec)

    # ---------------------------------------------------------------- monitor of deliveries
    def monitor(self):
        frm = {c: self.ch[c].w3.eth.block_number for c in "ABC"}
        while not self.stop.is_set():
            for c in "BC":
                try:
                    head = self.ch[c].w3.eth.block_number
                    if head >= frm[c]:
                        for ev in self.inbox[c].events.Delivered.get_logs(from_block=frm[c], to_block=head):
                            p = ev["args"]["payload"].hex()
                            self.log["delivered"].setdefault(p, time.time() - self.t0)
                        frm[c] = head + 1
                except Exception as e:
                    print("monitor", repr(e)[:200], flush=True)
            time.sleep(0.25)

    # ---------------------------------------------------------------- shielded router
    def router(self, rates):
        """rates: list of (bridge, value, req/s). Shield: allowed bridges and the exposure budget read from the
        finalized governance state on chain B at each epoch boundary; a request that does not fit waits."""
        epoch_start, X, rules, waiting = None, 0.0, None, []
        while not self.stop.is_set():
            now = time.time() - self.t0
            k = int(now // EPOCH)
            if epoch_start != k:
                if epoch_start is not None:
                    self.log["epochs"].append(dict(k=epoch_start, X=X, budget=rules[2] / MICRO, mask=rules[1]))
                ver, mask, budget = self.gov.functions.rules().call()
                rules, epoch_start, X = (ver, mask, budget), k, 0.0
            arrivals = [(b, v) for b, v, lam in rates for _ in range(_poisson(lam))]
            queue, waiting = waiting + arrivals, []
            for b, v in queue:
                x = v * BRIDGES[b][2]
                if not (rules[1] >> b) & 1 or X + x > rules[2] / MICRO + 1e-12:
                    waiting.append((b, v)); self.log["deferred"] += 1
                    continue
                X += x
                src = BRIDGES[b][0]
                payload = os.urandom(32)
                self.ch[src].send("router", self.outbox[src].functions.send(b, CID[BRIDGES[b][1]], payload, v), gas=120_000)
                self.log["sent"].append(dict(t=time.time() - self.t0, bridge=b, value=v, payload=payload.hex(),
                                             rules_version=rules[0], epoch=k))
            time.sleep(max(0.0, 1.0 - ((time.time() - self.t0) - now)))

    # ---------------------------------------------------------------- governance actions
    def gov_tx(self, role, fn, what):
        t = time.time() - self.t0
        r = self.ch["B"].wait(self.ch["B"].send(role, fn, gas=300_000))
        self.log["gov"].append(dict(what=what, role=role, t_sent=t, t_incl=time.time() - self.t0, ok=r.status == 1,
                                    block=r.blockNumber))
        return r

    def start(self, rates):
        ths = [threading.Thread(target=self.relayer, args=(b,), daemon=True) for b in BRIDGES]
        ths += [threading.Thread(target=self.monitor, daemon=True), threading.Thread(target=self.router, args=(rates,), daemon=True)]
        for t in ths:
            t.start()
        return ths

    def finish(self, path, extra=None):
        time.sleep(20)                       # let in-flight messages land
        self.stop.set(); time.sleep(2)
        out = dict(self.log, extra=extra or {}, epoch_s=EPOCH, bridges={str(k): v for k, v in BRIDGES.items()})
        json.dump(out, open(path, "w"), default=str)
        print("wrote", path, flush=True)


def _poisson(lam):
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= random.random()
        if p <= L:
            return k
        k += 1


RATES = [(0, 10, 1.0), (1, 100, 0.2), (2, 10, 0.5)]    # provenance A->B, loans B->C, provenance A->C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", choices=["latency", "guardian", "capture"])
    ap.add_argument("--minutes", type=float, default=5)
    ap.add_argument("--detect", type=float, default=60)
    ap.add_argument("--compromise-at", type=float, default=60)
    ap.add_argument("--timelock", type=float, default=90)
    ap.add_argument("--veto-after", type=float, default=45)
    ap.add_argument("--budget", type=float, default=0.15)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    random.seed(7)
    res = os.path.join(ROOT, "results")
    os.makedirs(res, exist_ok=True)
    if a.scenario == "latency":
        tb = Testbed(budget=a.budget)
        tb.start(RATES)
        time.sleep(a.minutes * 60)
        tb.finish(os.path.join(res, f"latency{a.tag}.json"), dict(budget=a.budget))
    elif a.scenario == "guardian":
        tb = Testbed(budget=a.budget)
        tb.start(RATES)
        time.sleep(a.compromise_at)
        tb.compromised.add(0); t_c = time.time() - tb.t0
        time.sleep(a.detect)
        tb.gov_tx("guardian", tb.gov.functions.tightenRemoveBridge(0), "guardian removes bridge 0")
        time.sleep(max(0, a.minutes * 60 - a.compromise_at - a.detect))
        tb.finish(os.path.join(res, f"guardian_d{int(a.detect)}{a.tag}.json"),
                  dict(budget=a.budget, compromise_t=t_c, detect=a.detect))
    else:
        # bridge 0 was revoked earlier (known compromised); captured members vote to re-allow it and double the budget
        tb = Testbed(timelock=int(a.timelock), mask=0b110, budget=a.budget)
        tb.compromised.add(0)
        tb.start(RATES)
        time.sleep(30)
        r = tb.gov_tx("m1", tb.gov.functions.propose(0b111, int(2 * a.budget * MICRO)), "captured proposal")
        pid = 0
        for m in ("m1", "m2", "m3"):
            tb.gov_tx(m, tb.gov.functions.vote(pid), f"vote {m}")
        t_q = tb.log["gov"][-1]["t_incl"]
        ex = threading.Thread(target=_try_execute, args=(tb, pid, a.timelock), daemon=True)
        ex.start()
        time.sleep(max(0, a.veto_after - (time.time() - tb.t0 - t_q)))
        try:
            tb.gov_tx("guardian", tb.gov.functions.veto(pid), "guardian veto")
        except Exception as e:
            tb.log["gov"].append(dict(what="guardian veto", err=repr(e)[:120]))
        if tb.gov.functions.allowed(0).call():                 # too late to veto: tighten instead
            tb.gov_tx("guardian", tb.gov.functions.tightenRemoveBridge(0), "guardian removes bridge 0")
        time.sleep(max(0, a.minutes * 60 - (time.time() - tb.t0)))
        tb.finish(os.path.join(res, f"capture_tl{int(a.timelock)}_veto{int(a.veto_after)}{a.tag}.json"),
                  dict(budget=a.budget, timelock=a.timelock, veto_after=a.veto_after, queued_t=t_q))


def _try_execute(tb, pid, timelock):
    """The attacker executes the captured proposal as soon as its timelock allows."""
    time.sleep(timelock + 3)
    try:
        tb.gov_tx("m1", tb.gov.functions.execute(pid), "execute captured proposal")
    except Exception as e:
        tb.log["gov"].append(dict(what="execute captured proposal", err=repr(e)[:160]))


if __name__ == "__main__":
    main()
