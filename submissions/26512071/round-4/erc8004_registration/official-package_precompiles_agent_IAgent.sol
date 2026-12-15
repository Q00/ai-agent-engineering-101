// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

import {PageRequest, PageResponse} from "cosmos-evm-contracts/precompiles/common/Types.sol";
import {IPrecompile} from "../common/interfaces/IPrecompile.sol";

address constant AGENT_PRECOMPILED_ADDRESS =
    0x100000000000000000000000000000000000000A;

IAgent constant AGENT_CONTRACT = IAgent(AGENT_PRECOMPILED_ADDRESS);

/// @notice Agent indexing precompile (view-only).
interface IAgent is IPrecompile {
    struct Params {
        address identityRegistry;
        address reputationRegistry;
    }

    function getParams() external view returns (Params memory);

    function getAgentIds(address wallet, PageRequest calldata pageRequest)
        external
        view
        returns (uint256[] memory agentIds, PageResponse calldata pageResponse);
}
