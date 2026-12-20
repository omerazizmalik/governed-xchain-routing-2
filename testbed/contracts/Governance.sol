// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// Voted rule set for cross-chain routing (Paper 2, Sec. Governance Layer).
/// Members vote; a proposal that reaches quorum is queued behind a timelock. A guardian may tighten
/// at once (remove a bridge, lower the budget) and may veto a queued proposal. Only a vote can loosen.
contract Governance {
    uint256 public version;          // bumped on every change of the rule set
    uint256 public budget;           // exposure budget per epoch, in micro value units
    uint256 public allowedMask;      // bit b set = bridge b allowed
    uint256 public timelock;         // seconds
    uint256 public quorum;
    address public guardian;
    mapping(address => bool) public isMember;

    struct Proposal { uint256 mask; uint256 budget; uint256 votes; uint256 eta; bool queued; bool done; bool vetoed; }
    Proposal[] public proposals;
    mapping(uint256 => mapping(address => bool)) public voted;

    event RulesChanged(uint256 version, uint256 allowedMask, uint256 budget, string how);
    event Proposed(uint256 id, uint256 mask, uint256 budget);
    event Queued(uint256 id, uint256 eta);
    event Vetoed(uint256 id);

    constructor(address[] memory members, uint256 quorum_, address guardian_, uint256 timelock_,
                uint256 mask_, uint256 budget_) {
        for (uint256 i = 0; i < members.length; i++) isMember[members[i]] = true;
        quorum = quorum_; guardian = guardian_; timelock = timelock_; allowedMask = mask_; budget = budget_;
        version = 1;
        emit RulesChanged(version, allowedMask, budget, "genesis");
    }

    function rules() external view returns (uint256, uint256, uint256) { return (version, allowedMask, budget); }
    function allowed(uint8 b) external view returns (bool) { return (allowedMask >> b) & 1 == 1; }

    function propose(uint256 mask, uint256 budget_) external returns (uint256 id) {
        require(isMember[msg.sender], "not member");
        proposals.push(Proposal(mask, budget_, 0, 0, false, false, false));
        id = proposals.length - 1;
        emit Proposed(id, mask, budget_);
    }

    function vote(uint256 id) external {
        require(isMember[msg.sender], "not member");
        Proposal storage p = proposals[id];
        require(!voted[id][msg.sender] && !p.done && !p.vetoed, "closed");
        voted[id][msg.sender] = true;
        p.votes += 1;
        if (!p.queued && p.votes >= quorum) {
            p.queued = true; p.eta = block.timestamp + timelock;
            emit Queued(id, p.eta);
        }
    }

    function execute(uint256 id) external {
        Proposal storage p = proposals[id];
        require(p.queued && !p.done && !p.vetoed, "not executable");
        require(block.timestamp >= p.eta, "timelock");
        p.done = true;
        allowedMask = p.mask; budget = p.budget; version += 1;
        emit RulesChanged(version, allowedMask, budget, "vote");
    }

    // ---- guardian: tighten-only, no timelock
    function tightenRemoveBridge(uint8 b) external {
        require(msg.sender == guardian, "not guardian");
        allowedMask &= ~(uint256(1) << b); version += 1;
        emit RulesChanged(version, allowedMask, budget, "guardian");
    }

    function tightenBudget(uint256 budget_) external {
        require(msg.sender == guardian && budget_ <= budget, "not a tightening");
        budget = budget_; version += 1;
        emit RulesChanged(version, allowedMask, budget, "guardian");
    }

    function veto(uint256 id) external {
        require(msg.sender == guardian, "not guardian");
        Proposal storage p = proposals[id];
        require(!p.done, "already executed");
        p.vetoed = true;
        emit Vetoed(id);
    }
}
