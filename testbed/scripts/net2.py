"""Paper 2 multi-chain testbed: bring up three private chains on one Docker bridge.

    python net2.py up      # chain A (geth 1.14 dev sequencer, 2 s blocks), B and C (Besu QBFT, 4 validators, 2 s)
    python net2.py down

Chain A stands in for the public Layer-2 (a single sequencer); B is the museum's permissioned QBFT chain,
which also holds the governance contract; C is the partner's permissioned QBFT chain.
"""
import json, os, subprocess, sys, time
import requests
from eth_account import Account
from eth_utils import keccak

WORK = "/tmp/xc_tb"
NET, SUBNET = "xc", "172.31.0"
IMG_GETH, IMG_BESU = "ethereum/client-go:v1.14.12", "hyperledger/besu:24.12.0"
LABEL = "xc-testbed"
GAS_LIMIT = 30_000_000
CHAINS = {"A": dict(id=1337, ips=[f"{SUBNET}.10"]),
          "B": dict(id=7312, ips=[f"{SUBNET}.{20 + i}" for i in range(4)]),
          "C": dict(id=7313, ips=[f"{SUBNET}.{30 + i}" for i in range(4)])}
ROLES = ["deployer", "router", "guardian", "m1", "m2", "m3", "m4", "m5", "relayer0", "relayer1", "relayer2",
         "relayer3", "attacker"]


def key(name):
    return keccak(text=f"xc-testbed-{name}")


def addr(name):
    return Account.from_key(key(name)).address


def sh(cmd, check=True):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{cmd}\n{r.stdout}\n{r.stderr}")
    return r.stdout.strip()


def url(chain):
    return f"http://{CHAINS[chain]['ips'][0]}:8545"


def rpc(u, method, params=()):
    return requests.post(u, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)}, timeout=10).json()


def down():
    ids = sh(f"sudo docker ps -aq --filter label={LABEL}", check=False).split()
    if ids:
        sh("sudo docker rm -f " + " ".join(ids), check=False)
    sh(f"sudo docker network rm {NET}", check=False)
    sh(f"sudo rm -rf {WORK}", check=False)


def up_geth():
    ip = CHAINS["A"]["ips"][0]
    sh(f"sudo docker run -d --name xc-A0 --label {LABEL} --network {NET} --ip {ip} {IMG_GETH} --dev --dev.period 2 "
       f"--dev.gaslimit {GAS_LIMIT} --http --http.addr 0.0.0.0 --http.api eth,net,web3,txpool --http.vhosts '*' "
       f"--verbosity 2")


def up_besu(chain):
    d = f"{WORK}/{chain}"
    os.makedirs(d, exist_ok=True)
    cfg = {"chainId": CHAINS[chain]["id"], "berlinBlock": 0, "londonBlock": 0, "homesteadBlock": 0, "eip150Block": 0,
           "eip155Block": 0, "byzantiumBlock": 0, "constantinopleBlock": 0, "petersburgBlock": 0,
           "istanbulBlock": 0, "zeroBaseFee": False,
           "qbft": {"blockperiodseconds": 2, "epochlength": 30000, "requesttimeoutseconds": 4}}
    alloc = {addr(r)[2:].lower(): {"balance": hex(10 ** 24)} for r in ROLES}
    g = {"config": cfg, "nonce": "0x0", "timestamp": "0x0", "gasLimit": hex(GAS_LIMIT), "difficulty": "0x1",
         "baseFeePerGas": hex(10 ** 9), "mixHash": "0x63746963616c2062797a616e74696e65206661756c7420746f6c6572616e6365",
         "coinbase": "0x" + "00" * 20, "alloc": alloc}
    json.dump({"genesis": g, "blockchain": {"nodes": {"generate": True, "count": 4}}}, open(f"{d}/qbft.json", "w"))
    sh(f"sudo docker run --rm -u root -v {d}:/b {IMG_BESU} operator generate-blockchain-config "
       f"--config-file=/b/qbft.json --to=/b/net --private-key-file-name=key", check=False)
    assert os.path.exists(f"{d}/net/genesis.json"), "besu generate-blockchain-config failed"
    kds = sorted(os.listdir(f"{d}/net/keys"))
    ips = CHAINS[chain]["ips"]
    enodes = [f"enode://{open(f'{d}/net/keys/{k}/key.pub').read().strip()[2:]}@{ips[i]}:30303" for i, k in enumerate(kds)]
    for i, k in enumerate(kds):
        json.dump([e for j, e in enumerate(enodes) if j != i], open(f"{d}/static{i}.json", "w"))
        os.makedirs(f"{d}/data{i}", exist_ok=True)
        args = (f"--data-path=/b/data{i} --genesis-file=/b/net/genesis.json --node-private-key-file=/b/net/keys/{k}/key "
                f"--p2p-host={ips[i]} --p2p-port=30303 --discovery-enabled=false --static-nodes-file=/b/static{i}.json "
                f"--rpc-http-enabled --rpc-http-host=0.0.0.0 --rpc-http-api=ETH,NET,QBFT,TXPOOL,WEB3 --host-allowlist='*' "
                f"--min-gas-price=1 --rpc-tx-feecap=0 --target-gas-limit={GAS_LIMIT} --logging=WARN")
        sh(f"sudo docker run -d --name xc-{chain}{i} --label {LABEL} --network {NET} --ip {ips[i]} -u root "
           f"-e BESU_OPTS=-Xmx700m -v {d}:/b {IMG_BESU} {args}")


def wait_blocks(chain, k=3, timeout=300):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if int(rpc(url(chain), "eth_blockNumber")["result"], 16) >= k:
                return
        except Exception:
            pass
        time.sleep(2)
    raise TimeoutError(chain)


def fund_A():
    """The geth dev account is unlocked; give every role 1,000 ETH on chain A."""
    dev = rpc(url("A"), "eth_accounts")["result"][0]
    for r in ROLES:
        rpc(url("A"), "eth_sendTransaction", [{"from": dev, "to": addr(r), "value": hex(10 ** 21)}])
    time.sleep(6)


def up():
    down()
    os.makedirs(WORK, exist_ok=True)
    sh(f"sudo docker network create --subnet {SUBNET}.0/24 {NET}")
    up_geth()
    up_besu("B")
    up_besu("C")
    for c in "ABC":
        wait_blocks(c)
        print("chain", c, "producing blocks", flush=True)
    fund_A()
    print("funded", flush=True)


if __name__ == "__main__":
    {"up": up, "down": down}[sys.argv[1]]()
