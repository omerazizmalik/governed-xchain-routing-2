"""Summarise the multi-chain testbed runs (results/*.json) into results/summary.md and results/summary.json."""
import glob
import json
import os
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    i = min(len(xs) - 1, max(0, int(round(q / 100 * (len(xs) - 1)))))
    return xs[i]


def latency(d):
    out = {}
    for b in sorted(d["bridges"]):
        lats = [d["delivered"][s["payload"]] - s["t"] for s in d["sent"]
                if str(s["bridge"]) == b and s["payload"] in d["delivered"]]
        n_sent = sum(1 for s in d["sent"] if str(s["bridge"]) == b)
        out[b] = dict(sent=n_sent, delivered=len(lats),
                      median=st.median(lats) if lats else None, p95=pct(lats, 95) if lats else None,
                      max=max(lats) if lats else None)
    return out


def epochs(d):
    ep = d["epochs"]
    over = [e for e in ep if e["X"] > e["budget"] + 1e-9]
    util = [e["X"] / e["budget"] for e in ep if e["budget"] > 0]
    return dict(n=len(ep), over_budget=len(over), mean_util=st.mean(util) if util else None)


def after(d, t, bridge):
    return [s for s in d["sent"] if s["t"] > t and s["bridge"] == bridge]


def main():
    summ = {}
    lines = ["# Multi-chain testbed results", ""]
    for f in sorted(glob.glob(os.path.join(RES, "*.json"))):
        name = os.path.basename(f)[:-5]
        if name in ("summary",) or name.endswith("_smoke"):
            continue
        d = json.load(open(f))
        s = dict(latency=latency(d), epochs=epochs(d), deferred=d["deferred"], gov=d["gov"], extra=d["extra"])
        forged = d["forged"]
        s["forged_attempts"] = len(forged)
        s["forged_accepted"] = sum(1 for x in forged if x.get("ok"))
        s["forged_accepted_value"] = sum(x["value"] for x in forged if x.get("ok"))
        s["refused_honest"] = len(d["refused"])
        acc = [x for x in forged if x.get("ok")]
        s["last_forged_accepted_t"] = max((x["t"] for x in acc), default=None)
        for g in d["gov"]:
            if g.get("what") == "guardian removes bridge 0" and g.get("ok"):
                tg = g["t_incl"]
                s["guardian_tx_latency"] = g["t_incl"] - g["t_sent"]
                s["sent_on_b0_after_removal"] = len(after(d, tg, 0))
                last = max((x["t"] for x in d["sent"] if x["bridge"] == 0), default=None)
                s["last_b0_send_t"] = last
                s["first_forged_refused_after_removal_t"] = min(
                    (x["t"] for x in forged if not x.get("ok") and x["t"] > tg), default=None)
                s["forged_accepted_after_removal"] = sum(1 for x in acc if x["t"] > tg)
                s["t_guardian_incl"] = tg
                tc = d["extra"].get("compromise_t")
                if tc is not None:
                    ep = d["epoch_s"]; B = d["extra"]["budget"]; r = d["bridges"]["0"][2]
                    exp_msgs = [x for x in d["sent"] if x["bridge"] == 0 and x["t"] >= tc]
                    s["honest_value_on_b0_while_compromised"] = sum(x["value"] for x in exp_msgs)
                    s["honest_value_on_b0_after_removal"] = sum(x["value"] for x in exp_msgs if x["t"] > tg)
                    delay = tg - tc
                    s["thm3_bound_value"] = (int(-(-delay // ep)) + 1) * B / r
                    s["refused_honest_after_removal"] = sum(1 for x in d["refused"] if x["bridge"] == 0)
        summ[name] = s
        lines.append(f"## {name}")
        lines.append(f"extra: {s['extra']}")
        for b, v in s["latency"].items():
            lines.append(f"- bridge {b} {d['bridges'][b][0]}->{d['bridges'][b][1]}: sent {v['sent']}, delivered "
                         f"{v['delivered']}, median {v['median'] and round(v['median'], 2)} s, p95 "
                         f"{v['p95'] and round(v['p95'], 2)} s, max {v['max'] and round(v['max'], 2)} s")
        lines.append(f"- epochs {s['epochs']}, deferred {s['deferred']}")
        lines.append(f"- forged: {s['forged_attempts']} attempts, {s['forged_accepted']} accepted "
                     f"(value {s['forged_accepted_value']}), last accepted t={s['last_forged_accepted_t']}")
        for k in ("guardian_tx_latency", "t_guardian_incl", "last_b0_send_t", "sent_on_b0_after_removal",
                  "forged_accepted_after_removal", "first_forged_refused_after_removal_t",
                  "honest_value_on_b0_while_compromised", "honest_value_on_b0_after_removal", "thm3_bound_value",
                  "refused_honest_after_removal"):
            if k in s:
                lines.append(f"- {k}: {s[k]}")
        for g in s["gov"]:
            lines.append(f"- gov: {g}")
        lines.append("")
    json.dump(summ, open(os.path.join(RES, "summary.json"), "w"), indent=1, default=str)
    open(os.path.join(RES, "summary.md"), "w").write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
