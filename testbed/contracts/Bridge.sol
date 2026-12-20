// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

interface IGovernance { function allowed(uint8 b) external view returns (bool); }

/// Source side: a request that must cross emits a message on its origin chain.
contract Outbox {
    uint256 public nonce;
    event Sent(uint256 indexed nonce, uint8 indexed bridge, uint64 dstChain, bytes32 payload, uint256 value);
    function send(uint8 bridge, uint64 dstChain, bytes32 payload, uint256 value) external returns (uint256 n) {
        n = ++nonce;
        emit Sent(n, bridge, dstChain, payload, value);
    }
}

/// Destination side: accepts a message signed by t of the bridge's committee (a committee relay).
/// If a governance contract lives on this chain, a revoked bridge is refused on chain as well.
contract Inbox {
    struct Committee { address[] signers; uint8 threshold; }
    mapping(uint8 => Committee) internal committees;
    mapping(uint8 => mapping(uint64 => mapping(uint256 => bool))) public delivered;
    IGovernance public gov;          // zero address on chains without the governance contract
    uint256 public acceptedValue;
    event Delivered(uint8 indexed bridge, uint64 srcChain, uint256 indexed nonce, bytes32 payload, uint256 value);

    constructor(address gov_) { gov = IGovernance(gov_); }

    function setCommittee(uint8 bridge, address[] calldata signers, uint8 threshold) external {
        require(committees[bridge].threshold == 0, "set");          // one-time setup in this testbed
        committees[bridge] = Committee(signers, threshold);
    }

    function deliver(uint8 bridge, uint64 srcChain, uint256 n, bytes32 payload, uint256 value,
                     uint8[] calldata v, bytes32[] calldata r, bytes32[] calldata s) external {
        if (address(gov) != address(0)) require(gov.allowed(bridge), "bridge revoked");
        require(!delivered[bridge][srcChain][n], "replay");
        Committee storage c = committees[bridge];
        bytes32 h = keccak256(abi.encodePacked("\x19Ethereum Signed Message:\n32",
            keccak256(abi.encodePacked(bridge, srcChain, n, payload, value))));
        uint256 ok = 0; address last = address(0);
        for (uint256 i = 0; i < v.length; i++) {
            address a = ecrecover(h, v[i], r[i], s[i]);
            require(a > last, "order");  last = a;                    // signers sorted, no duplicates
            for (uint256 j = 0; j < c.signers.length; j++) if (c.signers[j] == a) { ok++; break; }
        }
        require(ok >= c.threshold && c.threshold > 0, "signatures");
        delivered[bridge][srcChain][n] = true;
        acceptedValue += value;
        emit Delivered(bridge, srcChain, n, payload, value);
    }
}
