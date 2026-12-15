import { t as __exportAll } from "./chunk-CfYAbeIz.mjs";
import { iAgentAbi as agent$1, iAgentAddress as agent } from "@maroo-chain/contracts/abi/precompiles/agent/IAgent";
import { iEasAbi as eas$1, iEasAddress as eas } from "@maroo-chain/contracts/abi/precompiles/eas/IEas";
import { iOkrwAbi as okrw$1, iOkrwAddress as okrw } from "@maroo-chain/contracts/abi/precompiles/okrw/IOkrw";
import { iPclAbi as pcl$1, iPclAddress as pcl } from "@maroo-chain/contracts/abi/precompiles/pcl/IPcl";
import { iPrivacyAbi as privacy$1, iPrivacyAddress as privacy } from "@maroo-chain/contracts/abi/precompiles/privacy/IPrivacy";
import { formatAbiItem, getAction } from "viem/utils";
import { BaseError, ContractFunctionRevertedError, ExecutionRevertedError, RawContractError, decodeErrorResult, decodeFunctionResult, encodeAbiParameters, encodeFunctionData, getAbiItem, isAddress, isAddressEqual, isHex, parseEventLogs } from "viem";
import { call, readContract, writeContract } from "viem/actions";
import { parseAccount } from "viem/accounts";
//#region ../core/src/pcl/addressList.ts
/** Mirror the shared-list endpoint targets declared by IPcl.sol. */
const targets$1 = {
	Unspecified: 0,
	From: 1,
	To: 2,
	Both: 3
};
/** Wire values used by list metadata and status mutations. */
const statuses$1 = {
	Unspecified: 0,
	Active: 1,
	Disabled: 2
};
//#endregion
//#region ../core/src/pcl/proxy/kind.ts
/**
* `IPcl.sol`'s `PclProxyKind`, mirrored member-for-member.
*
* The chain implements Transparent, UUPS, Beacon, and Diamond.
*
* One module rather than a member per call site: the deploy path writes a kind
* and the proxy guard reads one, so a new kind would otherwise have to be
* added in two places that have no reference to each other.
*
* The mirrored member names are `IPcl.sol`'s, so they stay PascalCase — the
* camelCase rule covers the binding, not the on-chain enum's spelling.
*/
const pclProxyKinds$1 = {
	Unspecified: 0,
	Transparent: 1,
	UUPS: 2,
	Beacon: 3,
	Diamond: 4
};
/** Return whether `value` is a proxy kind known to this SDK version. */
function isPclProxyKind$1(value) {
	return Object.values(pclProxyKinds$1).some((kind) => kind === value);
}
//#endregion
//#region ../core/src/preinstalls/identityRegistry.ts
/**
* ERC-8004 IdentityRegistry as deployed by maroo — the verified ABI of
* `PreinstallIdentityRegistry` (solc 0.8.24, OZ 5.4.0) published on the chain's
* own block explorer for `agent.getParams().identityRegistry`. Byte-identical
* bytecode on marood-local and the live testnet, so one ABI covers both.
*
* This is NOT the canonical `erc-8004-contracts` ABI. That one describes
* `IdentityRegistryUpgradeable is OwnableUpgradeable, UUPSUpgradeable`, which is
* deployed elsewhere behind an ERC1967 proxy; maroo preinstalls a separate
* non-upgradeable contract — `is ERC721URIStorage, EIP712` — because a genesis
* preinstall seeds code but not storage, so an `initialize()` left reachable
* would be claimable by whoever calls it first. The two differ in both
* directions: the canonical ABI carries an upgrade surface this build does not
* have, and this build has `isAuthorizedOrOwner` the canonical one does not.
*/
const identityRegistryAbi$1 = [
	{
		inputs: [],
		stateMutability: "nonpayable",
		type: "constructor"
	},
	{
		inputs: [
			{
				internalType: "address",
				name: "sender",
				type: "address"
			},
			{
				internalType: "uint256",
				name: "tokenId",
				type: "uint256"
			},
			{
				internalType: "address",
				name: "owner",
				type: "address"
			}
		],
		name: "ERC721IncorrectOwner",
		type: "error"
	},
	{
		inputs: [{
			internalType: "address",
			name: "operator",
			type: "address"
		}, {
			internalType: "uint256",
			name: "tokenId",
			type: "uint256"
		}],
		name: "ERC721InsufficientApproval",
		type: "error"
	},
	{
		inputs: [{
			internalType: "address",
			name: "approver",
			type: "address"
		}],
		name: "ERC721InvalidApprover",
		type: "error"
	},
	{
		inputs: [{
			internalType: "address",
			name: "operator",
			type: "address"
		}],
		name: "ERC721InvalidOperator",
		type: "error"
	},
	{
		inputs: [{
			internalType: "address",
			name: "owner",
			type: "address"
		}],
		name: "ERC721InvalidOwner",
		type: "error"
	},
	{
		inputs: [{
			internalType: "address",
			name: "receiver",
			type: "address"
		}],
		name: "ERC721InvalidReceiver",
		type: "error"
	},
	{
		inputs: [{
			internalType: "address",
			name: "sender",
			type: "address"
		}],
		name: "ERC721InvalidSender",
		type: "error"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "tokenId",
			type: "uint256"
		}],
		name: "ERC721NonexistentToken",
		type: "error"
	},
	{
		inputs: [],
		name: "InvalidShortString",
		type: "error"
	},
	{
		inputs: [{
			internalType: "string",
			name: "str",
			type: "string"
		}],
		name: "StringTooLong",
		type: "error"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "address",
				name: "owner",
				type: "address"
			},
			{
				indexed: true,
				internalType: "address",
				name: "approved",
				type: "address"
			},
			{
				indexed: true,
				internalType: "uint256",
				name: "tokenId",
				type: "uint256"
			}
		],
		name: "Approval",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "address",
				name: "owner",
				type: "address"
			},
			{
				indexed: true,
				internalType: "address",
				name: "operator",
				type: "address"
			},
			{
				indexed: false,
				internalType: "bool",
				name: "approved",
				type: "bool"
			}
		],
		name: "ApprovalForAll",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [{
			indexed: false,
			internalType: "uint256",
			name: "_fromTokenId",
			type: "uint256"
		}, {
			indexed: false,
			internalType: "uint256",
			name: "_toTokenId",
			type: "uint256"
		}],
		name: "BatchMetadataUpdate",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [],
		name: "EIP712DomainChanged",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				indexed: true,
				internalType: "string",
				name: "indexedMetadataKey",
				type: "string"
			},
			{
				indexed: false,
				internalType: "string",
				name: "metadataKey",
				type: "string"
			},
			{
				indexed: false,
				internalType: "bytes",
				name: "metadataValue",
				type: "bytes"
			}
		],
		name: "MetadataSet",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [{
			indexed: false,
			internalType: "uint256",
			name: "_tokenId",
			type: "uint256"
		}],
		name: "MetadataUpdate",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				indexed: false,
				internalType: "string",
				name: "agentURI",
				type: "string"
			},
			{
				indexed: true,
				internalType: "address",
				name: "owner",
				type: "address"
			}
		],
		name: "Registered",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "address",
				name: "from",
				type: "address"
			},
			{
				indexed: true,
				internalType: "address",
				name: "to",
				type: "address"
			},
			{
				indexed: true,
				internalType: "uint256",
				name: "tokenId",
				type: "uint256"
			}
		],
		name: "Transfer",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				indexed: false,
				internalType: "string",
				name: "newURI",
				type: "string"
			},
			{
				indexed: true,
				internalType: "address",
				name: "updatedBy",
				type: "address"
			}
		],
		name: "URIUpdated",
		type: "event"
	},
	{
		inputs: [{
			internalType: "address",
			name: "to",
			type: "address"
		}, {
			internalType: "uint256",
			name: "tokenId",
			type: "uint256"
		}],
		name: "approve",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "address",
			name: "owner",
			type: "address"
		}],
		name: "balanceOf",
		outputs: [{
			internalType: "uint256",
			name: "",
			type: "uint256"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [],
		name: "eip712Domain",
		outputs: [
			{
				internalType: "bytes1",
				name: "fields",
				type: "bytes1"
			},
			{
				internalType: "string",
				name: "name",
				type: "string"
			},
			{
				internalType: "string",
				name: "version",
				type: "string"
			},
			{
				internalType: "uint256",
				name: "chainId",
				type: "uint256"
			},
			{
				internalType: "address",
				name: "verifyingContract",
				type: "address"
			},
			{
				internalType: "bytes32",
				name: "salt",
				type: "bytes32"
			},
			{
				internalType: "uint256[]",
				name: "extensions",
				type: "uint256[]"
			}
		],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}],
		name: "getAgentWallet",
		outputs: [{
			internalType: "address",
			name: "",
			type: "address"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "tokenId",
			type: "uint256"
		}],
		name: "getApproved",
		outputs: [{
			internalType: "address",
			name: "",
			type: "address"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}, {
			internalType: "string",
			name: "metadataKey",
			type: "string"
		}],
		name: "getMetadata",
		outputs: [{
			internalType: "bytes",
			name: "",
			type: "bytes"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [],
		name: "getVersion",
		outputs: [{
			internalType: "string",
			name: "",
			type: "string"
		}],
		stateMutability: "pure",
		type: "function"
	},
	{
		inputs: [{
			internalType: "address",
			name: "owner",
			type: "address"
		}, {
			internalType: "address",
			name: "operator",
			type: "address"
		}],
		name: "isApprovedForAll",
		outputs: [{
			internalType: "bool",
			name: "",
			type: "bool"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "address",
			name: "spender",
			type: "address"
		}, {
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}],
		name: "isAuthorizedOrOwner",
		outputs: [{
			internalType: "bool",
			name: "",
			type: "bool"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [],
		name: "name",
		outputs: [{
			internalType: "string",
			name: "",
			type: "string"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "tokenId",
			type: "uint256"
		}],
		name: "ownerOf",
		outputs: [{
			internalType: "address",
			name: "",
			type: "address"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [],
		name: "register",
		outputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "string",
			name: "agentURI",
			type: "string"
		}, {
			components: [{
				internalType: "string",
				name: "metadataKey",
				type: "string"
			}, {
				internalType: "bytes",
				name: "metadataValue",
				type: "bytes"
			}],
			internalType: "struct PreinstallIdentityRegistry.MetadataEntry[]",
			name: "metadata",
			type: "tuple[]"
		}],
		name: "register",
		outputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "string",
			name: "agentURI",
			type: "string"
		}],
		name: "register",
		outputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "address",
				name: "from",
				type: "address"
			},
			{
				internalType: "address",
				name: "to",
				type: "address"
			},
			{
				internalType: "uint256",
				name: "tokenId",
				type: "uint256"
			}
		],
		name: "safeTransferFrom",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "address",
				name: "from",
				type: "address"
			},
			{
				internalType: "address",
				name: "to",
				type: "address"
			},
			{
				internalType: "uint256",
				name: "tokenId",
				type: "uint256"
			},
			{
				internalType: "bytes",
				name: "data",
				type: "bytes"
			}
		],
		name: "safeTransferFrom",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}, {
			internalType: "string",
			name: "newURI",
			type: "string"
		}],
		name: "setAgentURI",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				internalType: "address",
				name: "newWallet",
				type: "address"
			},
			{
				internalType: "uint256",
				name: "deadline",
				type: "uint256"
			},
			{
				internalType: "bytes",
				name: "signature",
				type: "bytes"
			}
		],
		name: "setAgentWallet",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "address",
			name: "operator",
			type: "address"
		}, {
			internalType: "bool",
			name: "approved",
			type: "bool"
		}],
		name: "setApprovalForAll",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				internalType: "string",
				name: "metadataKey",
				type: "string"
			},
			{
				internalType: "bytes",
				name: "metadataValue",
				type: "bytes"
			}
		],
		name: "setMetadata",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "bytes4",
			name: "interfaceId",
			type: "bytes4"
		}],
		name: "supportsInterface",
		outputs: [{
			internalType: "bool",
			name: "",
			type: "bool"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [],
		name: "symbol",
		outputs: [{
			internalType: "string",
			name: "",
			type: "string"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "tokenId",
			type: "uint256"
		}],
		name: "tokenURI",
		outputs: [{
			internalType: "string",
			name: "",
			type: "string"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "address",
				name: "from",
				type: "address"
			},
			{
				internalType: "address",
				name: "to",
				type: "address"
			},
			{
				internalType: "uint256",
				name: "tokenId",
				type: "uint256"
			}
		],
		name: "transferFrom",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}],
		name: "unsetAgentWallet",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	}
];
//#endregion
//#region ../core/src/preinstalls/reputationRegistry.ts
/**
* ERC-8004 ReputationRegistry as deployed by maroo — the verified ABI of
* `PreinstallReputationRegistry` (solc 0.8.24) published on the chain's own
* block explorer for `agent.getParams().reputationRegistry`.
*
* This is NOT the canonical `erc-8004-contracts` ABI. That one describes a
* different, upgradeable ReputationRegistry — do not substitute it here.
*/
const reputationRegistryAbi$1 = [
	{
		inputs: [{
			internalType: "address",
			name: "identityRegistry_",
			type: "address"
		}],
		stateMutability: "nonpayable",
		type: "constructor"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				indexed: true,
				internalType: "address",
				name: "clientAddress",
				type: "address"
			},
			{
				indexed: true,
				internalType: "uint64",
				name: "feedbackIndex",
				type: "uint64"
			}
		],
		name: "FeedbackRevoked",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				indexed: true,
				internalType: "address",
				name: "clientAddress",
				type: "address"
			},
			{
				indexed: false,
				internalType: "uint64",
				name: "feedbackIndex",
				type: "uint64"
			},
			{
				indexed: false,
				internalType: "int128",
				name: "value",
				type: "int128"
			},
			{
				indexed: false,
				internalType: "uint8",
				name: "valueDecimals",
				type: "uint8"
			},
			{
				indexed: true,
				internalType: "string",
				name: "indexedTag1",
				type: "string"
			},
			{
				indexed: false,
				internalType: "string",
				name: "tag1",
				type: "string"
			},
			{
				indexed: false,
				internalType: "string",
				name: "tag2",
				type: "string"
			},
			{
				indexed: false,
				internalType: "string",
				name: "endpoint",
				type: "string"
			},
			{
				indexed: false,
				internalType: "string",
				name: "feedbackURI",
				type: "string"
			},
			{
				indexed: false,
				internalType: "bytes32",
				name: "feedbackHash",
				type: "bytes32"
			}
		],
		name: "NewFeedback",
		type: "event"
	},
	{
		anonymous: false,
		inputs: [
			{
				indexed: true,
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				indexed: true,
				internalType: "address",
				name: "clientAddress",
				type: "address"
			},
			{
				indexed: false,
				internalType: "uint64",
				name: "feedbackIndex",
				type: "uint64"
			},
			{
				indexed: true,
				internalType: "address",
				name: "responder",
				type: "address"
			},
			{
				indexed: false,
				internalType: "string",
				name: "responseURI",
				type: "string"
			},
			{
				indexed: false,
				internalType: "bytes32",
				name: "responseHash",
				type: "bytes32"
			}
		],
		name: "ResponseAppended",
		type: "event"
	},
	{
		inputs: [
			{
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				internalType: "address",
				name: "clientAddress",
				type: "address"
			},
			{
				internalType: "uint64",
				name: "feedbackIndex",
				type: "uint64"
			},
			{
				internalType: "string",
				name: "responseURI",
				type: "string"
			},
			{
				internalType: "bytes32",
				name: "responseHash",
				type: "bytes32"
			}
		],
		name: "appendResponse",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}],
		name: "getClients",
		outputs: [{
			internalType: "address[]",
			name: "",
			type: "address[]"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}, {
			internalType: "address",
			name: "clientAddress",
			type: "address"
		}],
		name: "getLastIndex",
		outputs: [{
			internalType: "uint64",
			name: "",
			type: "uint64"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				internalType: "address",
				name: "clientAddress",
				type: "address"
			},
			{
				internalType: "uint64",
				name: "feedbackIndex",
				type: "uint64"
			},
			{
				internalType: "address[]",
				name: "responders",
				type: "address[]"
			}
		],
		name: "getResponseCount",
		outputs: [{
			internalType: "uint64",
			name: "count",
			type: "uint64"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [],
		name: "getVersion",
		outputs: [{
			internalType: "string",
			name: "",
			type: "string"
		}],
		stateMutability: "pure",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				internalType: "int128",
				name: "value",
				type: "int128"
			},
			{
				internalType: "uint8",
				name: "valueDecimals",
				type: "uint8"
			},
			{
				internalType: "string",
				name: "tag1",
				type: "string"
			},
			{
				internalType: "string",
				name: "tag2",
				type: "string"
			},
			{
				internalType: "string",
				name: "endpoint",
				type: "string"
			},
			{
				internalType: "string",
				name: "feedbackURI",
				type: "string"
			},
			{
				internalType: "bytes32",
				name: "feedbackHash",
				type: "bytes32"
			}
		],
		name: "giveFeedback",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	},
	{
		inputs: [],
		name: "identityRegistry",
		outputs: [{
			internalType: "address",
			name: "",
			type: "address"
		}],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [
			{
				internalType: "uint256",
				name: "agentId",
				type: "uint256"
			},
			{
				internalType: "address",
				name: "clientAddress",
				type: "address"
			},
			{
				internalType: "uint64",
				name: "feedbackIndex",
				type: "uint64"
			}
		],
		name: "readFeedback",
		outputs: [
			{
				internalType: "int128",
				name: "value",
				type: "int128"
			},
			{
				internalType: "uint8",
				name: "valueDecimals",
				type: "uint8"
			},
			{
				internalType: "string",
				name: "tag1",
				type: "string"
			},
			{
				internalType: "string",
				name: "tag2",
				type: "string"
			},
			{
				internalType: "bool",
				name: "isRevoked",
				type: "bool"
			}
		],
		stateMutability: "view",
		type: "function"
	},
	{
		inputs: [{
			internalType: "uint256",
			name: "agentId",
			type: "uint256"
		}, {
			internalType: "uint64",
			name: "feedbackIndex",
			type: "uint64"
		}],
		name: "revokeFeedback",
		outputs: [],
		stateMutability: "nonpayable",
		type: "function"
	}
];
//#endregion
//#region src/abi/IdentityRegistry.ts
const identityRegistryAbi = identityRegistryAbi$1;
//#endregion
//#region src/abi/ReputationRegistry.ts
const reputationRegistryAbi = reputationRegistryAbi$1;
//#endregion
//#region src/abi/errors.ts
const builtins = [{
	type: "error",
	name: "Error",
	inputs: [{
		name: "message",
		type: "string"
	}]
}, {
	type: "error",
	name: "Panic",
	inputs: [{
		name: "reason",
		type: "uint256"
	}]
}];
const items = [
	...agent$1,
	...eas$1,
	...okrw$1,
	...pcl$1,
	...privacy$1,
	...builtins
].filter((item) => item.type === "error");
/** Current Maroo precompile errors, including inherited errors and Solidity Error/Panic. */
const errors = [...new Map(items.map((item) => [formatAbiItem(item), item])).values()];
//#endregion
//#region src/core/proxyKind.ts
const isPclProxyKind = isPclProxyKind$1;
const pclProxyKinds = pclProxyKinds$1;
//#endregion
//#region src/errors/events.ts
/** A creation receipt has no matching event from the expected PCL emitter. */
var AddressListCreatedEventNotFoundError = class extends BaseError {
	constructor() {
		super("`AddressListCreated` event not found.", { name: "AddressListCreatedEventNotFoundError" });
	}
};
/**
* Errors thrown when event extractors cannot find their expected event in the
* supplied logs.
*/
/** Thrown by {@link deployPclProxy.extractEvent} when no such event is present. */
var PclProxyDeployedEventNotFoundError = class extends BaseError {
	constructor() {
		super("`PclProxyDeployed` event not found.", {
			name: "PclProxyDeployedEventNotFoundError",
			metaMessages: ["The transaction may have reverted, the logs may belong to another transaction,", "or the receipt may not contain the complete log set."]
		});
	}
};
/** Thrown by {@link register.extractEvent} when no such event is present. */
var RegisteredEventNotFoundError = class extends BaseError {
	constructor() {
		super("`Registered` event not found.", {
			name: "RegisteredEventNotFoundError",
			metaMessages: ["The transaction may have reverted, the logs may belong to another transaction,", "or the receipt may not contain the complete log set."]
		});
	}
};
//#endregion
//#region src/actions/deployPclProxy.ts
/**
* Deploy a PCL Transparent, UUPS, Beacon, or Diamond proxy.
*
* Every call through the proxy is policy-checked automatically (preCall →
* delegatecall → postCall), and the **deployer is atomically bound as the
* proxy's contract-policy admin** — there is no window for a third party to
* register policies first.
*
* The proxy address is not the return value of this call; recover it from the
* receipt with {@link deployPclProxy.extractEvent}.
* Set policies after deployment with {@link changeContractPolicies}.
*
* @example
* ```ts
* import { deployPclProxy, pclProxyKinds } from '@maroo-chain/viem'
* import { encodeFunctionData } from 'viem'
*
* const hash = await client.pcl.deployPclProxy({
*   kind: pclProxyKinds.Transparent,
*   logic,
*   initialOwner: account.address,
*   initializer: encodeFunctionData({ abi, functionName: 'initialize', args }),
* })
* const receipt = await publicClient.waitForTransactionReceipt({ hash })
* const event = deployPclProxy.extractEvent(receipt.logs)
* const proxy = event.args.proxy
* ```
*/
async function deployPclProxy(client, parameters) {
	const { value = 0n, gas, pclAddress } = parameters;
	const { kind, initData } = encodeProxyInitData(parameters);
	const request = {
		address: pclAddress ?? pcl,
		abi: pcl$1,
		functionName: "deployPclProxy",
		args: [
			kind,
			value,
			initData
		]
	};
	return getAction(client, writeContract, "writeContract")({
		...request,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_deployPclProxy) {
	function call(parameters) {
		const { value = 0n, pclAddress } = parameters;
		const { kind, initData } = encodeProxyInitData(parameters);
		return {
			to: pclAddress ?? pcl,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "deployPclProxy",
				args: [
					kind,
					value,
					initData
				]
			})
		};
	}
	_deployPclProxy.call = call;
	function extractEvents(logs, options = {}) {
		const pclAddress = options.pclAddress ?? pcl;
		return parseEventLogs({
			abi: pcl$1,
			logs: logs.filter((log) => isAddressEqual(log.address, pclAddress)),
			eventName: "PclProxyDeployed",
			strict: true
		});
	}
	_deployPclProxy.extractEvents = extractEvents;
	function extractEvent(logs, options = {}) {
		const [event] = extractEvents(logs, options);
		if (!event) throw new PclProxyDeployedEventNotFoundError();
		return event;
	}
	_deployPclProxy.extractEvent = extractEvent;
})(deployPclProxy || (deployPclProxy = {}));
function encodeProxyInitData(parameters) {
	const kind = parameters.kind;
	switch (kind) {
		case pclProxyKinds.Transparent: return {
			kind,
			initData: encodeAbiParameters([
				{ type: "address" },
				{ type: "address" },
				{ type: "bytes" }
			], [
				parameters.logic,
				parameters.initialOwner,
				parameters.initializer
			])
		};
		case pclProxyKinds.UUPS: return {
			kind,
			initData: encodeAbiParameters([{ type: "address" }, { type: "bytes" }], [parameters.logic, parameters.initializer])
		};
		case pclProxyKinds.Beacon: return {
			kind,
			initData: encodeAbiParameters([{ type: "address" }, { type: "bytes" }], [parameters.beacon, parameters.initializer])
		};
		case pclProxyKinds.Diamond: return {
			kind,
			initData: encodeAbiParameters([{ type: "address" }, { type: "address" }], [parameters.contractOwner, parameters.diamondCutFacet])
		};
		default: throw new Error(`Unsupported PCL proxy kind: ${String(kind)}`);
	}
}
//#endregion
//#region src/core/revert.ts
/** Walk causes without assuming every transport supplies a viem BaseError. */
function* causes(source) {
	const seen = /* @__PURE__ */ new Set();
	let current = source;
	while (current && typeof current === "object" && !seen.has(current)) {
		seen.add(current);
		yield current;
		current = "cause" in current ? current.cause : void 0;
	}
}
/**
* Recognizable execution-revert evidence, independent of the error ABI.
* false includes ambiguous RPC failures; it does not prove execution never ran.
*/
function isEvmRevert(error) {
	if (!(error instanceof BaseError)) return false;
	for (const cause of causes(error)) {
		if (cause instanceof RawContractError || cause instanceof ExecutionRevertedError) return true;
		if (cause instanceof ContractFunctionRevertedError && !cause.cause) return true;
		if (cause.code === 3) return true;
		if (typeof cause.code !== "number") continue;
		const message = cause.details ?? cause.message;
		if (typeof message === "string" && /^execution reverted(?:$|[:.\s])/i.test(message)) return true;
	}
	return false;
}
/** Internal byte extraction; finding bytes alone does not establish an EVM revert. */
function extractRevertData(error) {
	for (const cause of causes(error)) {
		const data = cause instanceof ContractFunctionRevertedError ? cause.raw : cause.data;
		const raw = typeof data === "object" && data !== null && "data" in data ? data.data : data;
		if (isHex(raw, { strict: true }) && raw.length % 2 === 0) return raw;
	}
}
//#endregion
//#region src/pclViolation.ts
const policyErrorNames = [
	"InAddressList",
	"NotInAddressList",
	"VolumeBelowMinLimit",
	"VolumeAboveMaxLimit",
	"ExceededPeriodicVolume",
	"ExceededAgentTransferLimit",
	"EasAttestationRequired",
	"EasNoAttestationReceived",
	"EasAttestationRevoked",
	"EasAttestationExpired",
	"AnyOfRejected"
];
const policyErrors = errors.filter((item) => policyErrorNames.some((name) => name === item.name));
const isBytes = (value) => isHex(value, { strict: true }) && value.length % 2 === 0;
function isPolicyError(value) {
	const expected = policyErrors.find((item) => item.name === value?.errorName);
	if (!expected || value.abiItem?.type !== "error" || value.abiItem.name !== expected.name) return false;
	const { inputs } = value.abiItem;
	const { args } = value;
	if (!Array.isArray(inputs) || inputs.length !== expected.inputs.length || !Array.isArray(args) || args.length !== expected.inputs.length) return false;
	return expected.inputs.every((input, i) => {
		if (inputs[i]?.type !== input.type) return false;
		const arg = args[i];
		switch (input.type) {
			case "address": return typeof arg === "string" && isAddress(arg, { strict: false });
			case "uint64": return typeof arg === "bigint" && arg >= 0n && arg < 2n ** 64n;
			case "uint256": return typeof arg === "bigint" && arg >= 0n && arg < 2n ** 256n;
			case "bytes[]": return Array.isArray(arg) && arg.length <= 256 && Array.from(arg).every(isBytes);
			default: return false;
		}
	});
}
function project(value, depth, budget) {
	if (depth > 8 || --budget.nodes < 0 || !isPolicyError(value)) return null;
	switch (value.errorName) {
		case "InAddressList": return {
			kind: "deny-list",
			listId: value.args[0],
			account: value.args[1]
		};
		case "NotInAddressList": return {
			kind: "allow-list",
			listId: value.args[0],
			account: value.args[1]
		};
		case "VolumeBelowMinLimit": return {
			kind: "volume-below-min",
			minLimit: value.args[0],
			value: value.args[1]
		};
		case "VolumeAboveMaxLimit": return {
			kind: "volume-above-max",
			maxLimit: value.args[0],
			value: value.args[1]
		};
		case "ExceededPeriodicVolume": return {
			kind: "periodic-volume",
			maxAmount: value.args[0],
			value: value.args[1],
			resetAt: value.args[2]
		};
		case "ExceededAgentTransferLimit": return {
			kind: "agent-transfer-limit",
			maxLimit: value.args[0],
			value: value.args[1]
		};
		case "EasAttestationRequired": return {
			kind: "attestation",
			reason: "required",
			sender: value.args[0]
		};
		case "EasNoAttestationReceived": return {
			kind: "attestation",
			reason: "none-received",
			sender: value.args[0]
		};
		case "EasAttestationRevoked": return {
			kind: "attestation",
			reason: "revoked",
			sender: value.args[0]
		};
		case "EasAttestationExpired": return {
			kind: "attestation",
			reason: "expired",
			sender: value.args[0]
		};
		case "AnyOfRejected": {
			const rawChildren = value.args[0];
			if (rawChildren.length === 0 || rawChildren.length > budget.nodes) return null;
			const children = [];
			for (const data of rawChildren) {
				budget.bytes -= (data.length - 2) / 2;
				if (budget.bytes < 0) return null;
				let decoded;
				try {
					decoded = decodeErrorResult({
						abi: errors,
						data
					});
				} catch {
					return null;
				}
				const child = project(decoded, depth + 1, budget);
				if (!child) return null;
				children.push(child);
			}
			return {
				kind: "any-of-rejected",
				children
			};
		}
	}
}
/**
* Project a viem decoded error directly. Unsupported signatures, invalid arguments,
* and mixed/empty AnyOf failures return null. Traversal is bounded to depth 8,
* 256 nodes and 256 KiB of cumulative child bytes decoded per invocation.
*/
function from(decoded) {
	return project(decoded, 0, {
		nodes: 256,
		bytes: 256 * 1024
	});
}
const PclViolation = { from };
//#endregion
//#region src/actions/simulatePclProxy.ts
async function simulatePclProxy(client, parameters) {
	const { account, address, value } = parameters;
	const calldata = parameters.abi ? encodeFunctionData({
		abi: parameters.abi,
		functionName: parameters.functionName,
		args: parameters.args
	}) : parameters.data ?? "0x";
	let data;
	try {
		data = (await getAction(client, call, "call")({
			account,
			to: address,
			data: calldata,
			value,
			batch: false
		})).data;
	} catch (error) {
		if (!isEvmRevert(error)) throw error;
		const raw = extractRevertData(error);
		let revert = null;
		if (raw) try {
			revert = decodeErrorResult({
				abi: errors,
				data: raw
			});
		} catch {}
		return {
			status: "reverted",
			error,
			revert,
			violation: revert ? PclViolation.from(revert) : null
		};
	}
	if (!parameters.abi) return {
		status: "succeeded",
		data
	};
	const result = decodeFunctionResult({
		abi: parameters.abi,
		functionName: parameters.functionName,
		args: parameters.args,
		data: data ?? "0x"
	});
	return {
		status: "succeeded",
		data,
		result,
		request: {
			abi: [getAbiItem({
				abi: parameters.abi,
				name: parameters.functionName,
				args: parameters.args
			})],
			address,
			functionName: parameters.functionName,
			args: parameters.args,
			account: parseAccount(account),
			chain: client.chain,
			...value === void 0 ? {} : { value }
		}
	};
}
//#endregion
//#region src/actions/identity/eip712Domain.ts
/** Read the EIP-712 domain that `setAgentWallet` signatures must use. */
function eip712Domain(client, parameters) {
	return getAction(client, readContract, "readContract")(eip712Domain.call(parameters));
}
(function(_eip712Domain) {
	function call(parameters) {
		const { address } = parameters;
		return {
			address,
			abi: identityRegistryAbi,
			functionName: "eip712Domain",
			args: []
		};
	}
	_eip712Domain.call = call;
})(eip712Domain || (eip712Domain = {}));
//#endregion
//#region src/actions/identity/getAgentWallet.ts
/** Wallet currently associated with `agentId` — the zero address if never set. */
function getAgentWallet(client, parameters) {
	return getAction(client, readContract, "readContract")(getAgentWallet.call(parameters));
}
(function(_getAgentWallet) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: identityRegistryAbi,
			functionName: "getAgentWallet",
			args
		};
	}
	_getAgentWallet.call = call;
})(getAgentWallet || (getAgentWallet = {}));
//#endregion
//#region src/actions/identity/getMetadata.ts
/** Raw metadata bytes stored under `metadataKey` for `agentId` — empty bytes if unset. */
function getMetadata(client, parameters) {
	return getAction(client, readContract, "readContract")(getMetadata.call(parameters));
}
(function(_getMetadata) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: identityRegistryAbi,
			functionName: "getMetadata",
			args
		};
	}
	_getMetadata.call = call;
})(getMetadata || (getMetadata = {}));
//#endregion
//#region src/actions/identity/getVersion.ts
/** Build identifier of the deployed contract — `"preinstall-1.0.0"` on the live node. */
function getVersion$1(client, parameters) {
	return getAction(client, readContract, "readContract")(getVersion$1.call(parameters));
}
(function(_getVersion) {
	function call(parameters) {
		const { address } = parameters;
		return {
			address,
			abi: identityRegistryAbi,
			functionName: "getVersion",
			args: []
		};
	}
	_getVersion.call = call;
})(getVersion$1 || (getVersion$1 = {}));
//#endregion
//#region src/actions/identity/isAuthorizedOrOwner.ts
/**
* Whether `spender` may act on `agentId` — the owner, an approved operator, or
* an address approved for that token. Specific to this build; the canonical
* ERC-8004 registry does not expose it.
*/
function isAuthorizedOrOwner(client, parameters) {
	return getAction(client, readContract, "readContract")(isAuthorizedOrOwner.call(parameters));
}
(function(_isAuthorizedOrOwner) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: identityRegistryAbi,
			functionName: "isAuthorizedOrOwner",
			args
		};
	}
	_isAuthorizedOrOwner.call = call;
})(isAuthorizedOrOwner || (isAuthorizedOrOwner = {}));
//#endregion
//#region src/actions/identity/ownerOf.ts
/**
* ERC-721 owner of `agentId`. Distinct from `getAgentWallet` — ownership only
* diverges from the wallet after an EIP-712 `setAgentWallet`; a bare
* `register()` makes owner and wallet the same address.
*/
function ownerOf(client, parameters) {
	return getAction(client, readContract, "readContract")(ownerOf.call(parameters));
}
(function(_ownerOf) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: identityRegistryAbi,
			functionName: "ownerOf",
			args
		};
	}
	_ownerOf.call = call;
})(ownerOf || (ownerOf = {}));
//#endregion
//#region src/actions/identity/register.ts
function sendRegister(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: identityRegistryAbi,
		functionName: "register",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
/**
* Call the no-URI, no-metadata `register()` overload. The caller becomes both
* ERC-721 owner and agent wallet.
*
* The contract's other overloads are exposed as {@link registerWithUri} and
* {@link registerWithMetadata}, avoiding ambiguous ABI argument unions. All
* three actions return a transaction hash, not the new ID. After waiting for
* the receipt, recover it from the expected registry:
*
* ```ts
* const event = register.extractEvent(receipt.logs, { address: identityRegistry })
* const agentId = event.args.agentId
* ```
*/
function register(client, parameters) {
	return sendRegister(client, {
		...parameters,
		args: parameters.args ?? []
	});
}
(function(_register) {
	function call(parameters) {
		const { address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: identityRegistryAbi,
				functionName: "register",
				args: []
			})
		};
	}
	_register.call = call;
	function extractEvents(logs, options) {
		return parseEventLogs({
			abi: identityRegistryAbi,
			logs: logs.filter((log) => isAddressEqual(log.address, options.address)),
			eventName: "Registered",
			strict: true
		});
	}
	_register.extractEvents = extractEvents;
	function extractEvent(logs, options) {
		const [event] = extractEvents(logs, options);
		if (!event) throw new RegisteredEventNotFoundError();
		return event;
	}
	_register.extractEvent = extractEvent;
})(register || (register = {}));
/**
* Call the URI-only `register(string)` overload.
*
* The return value is a transaction hash. Recover the new ID from the shared
* `Registered` event:
*
* ```ts
* const event = registerWithUri.extractEvent(receipt.logs, { address: identityRegistry })
* ```
*/
function registerWithUri(client, parameters) {
	return sendRegister(client, parameters);
}
(function(_registerWithUri) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: identityRegistryAbi,
				functionName: "register",
				args
			})
		};
	}
	_registerWithUri.call = call;
	_registerWithUri.extractEvent = register.extractEvent;
	_registerWithUri.extractEvents = register.extractEvents;
})(registerWithUri || (registerWithUri = {}));
/**
* Call the `register(string, MetadataEntry[])` overload with URI and metadata.
*
* The return value is a transaction hash. Recover the new ID from the shared
* `Registered` event:
*
* ```ts
* const event = registerWithMetadata.extractEvent(receipt.logs, { address: identityRegistry })
* ```
*/
function registerWithMetadata(client, parameters) {
	return sendRegister(client, parameters);
}
(function(_registerWithMetadata) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: identityRegistryAbi,
				functionName: "register",
				args
			})
		};
	}
	_registerWithMetadata.call = call;
	_registerWithMetadata.extractEvent = register.extractEvent;
	_registerWithMetadata.extractEvents = register.extractEvents;
})(registerWithMetadata || (registerWithMetadata = {}));
//#endregion
//#region src/actions/identity/setAgentURI.ts
/** Update the off-chain agent URI for an already-registered `agentId`. */
function setAgentURI(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: identityRegistryAbi,
		functionName: "setAgentURI",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_setAgentURI) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: identityRegistryAbi,
				functionName: "setAgentURI",
				args
			})
		};
	}
	_setAgentURI.call = call;
})(setAgentURI || (setAgentURI = {}));
//#endregion
//#region src/actions/identity/setAgentWallet.ts
/**
* Bind `agentId`'s wallet to `newWallet`. EIP-712-signed by `newWallet`
* (against `eip712Domain()`, struct `AgentWalletSet(agentId, newWallet,
* owner, deadline)`) but the transaction is sent by the token OWNER — the
* signature and the sender play different roles. `deadline` is a hard
* 300-second window measured against the CHAIN's block timestamp, not host
* time; read it right before signing, don't pad past +300s or every send
* reverts with "deadline too far".
*/
function setAgentWallet(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: identityRegistryAbi,
		functionName: "setAgentWallet",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_setAgentWallet) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: identityRegistryAbi,
				functionName: "setAgentWallet",
				args
			})
		};
	}
	_setAgentWallet.call = call;
})(setAgentWallet || (setAgentWallet = {}));
//#endregion
//#region src/actions/identity/setMetadata.ts
/**
* Set `metadataKey` on `agentId` to `metadataValue`. The AGENT transfer-limit
* policy reads `DefaultAgentTransferLimitMetadataKey` back as a strict
* 32-byte big-endian uint256 — anything else fails closed with
* `AgentTransferLimitMetadataInvalid`, decodable through viem with `Abis.errors`.
*/
function setMetadata(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: identityRegistryAbi,
		functionName: "setMetadata",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_setMetadata) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: identityRegistryAbi,
				functionName: "setMetadata",
				args
			})
		};
	}
	_setMetadata.call = call;
})(setMetadata || (setMetadata = {}));
//#endregion
//#region src/actions/identity/unsetAgentWallet.ts
/**
* Unbind `agentId`'s wallet — the only chain-side teardown lever. Restores
* `getAgentIds(wallet)` to no longer include it; the ERC-721 token, its
* owner, its metadata, and the global id counter are untouched.
*
* Must be sent by the ERC-721 owner (`ownerOf(agentId)`). A caller who only
* holds the wallet association cannot unbind itself.
*/
function unsetAgentWallet(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: identityRegistryAbi,
		functionName: "unsetAgentWallet",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_unsetAgentWallet) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: identityRegistryAbi,
				functionName: "unsetAgentWallet",
				args
			})
		};
	}
	_unsetAgentWallet.call = call;
})(unsetAgentWallet || (unsetAgentWallet = {}));
//#endregion
//#region src/actions/agent/getAgentIds.ts
/** Return the paginated agent IDs owned by a wallet and the next-page metadata. */
function getAgentIds(client, parameters) {
	return getAction(client, readContract, "readContract")(getAgentIds.call(parameters));
}
(function(_getAgentIds) {
	function call(parameters) {
		const { args, address = agent } = parameters;
		return {
			address,
			abi: agent$1,
			functionName: "getAgentIds",
			args
		};
	}
	_getAgentIds.call = call;
})(getAgentIds || (getAgentIds = {}));
//#endregion
//#region src/actions/agent/getParams.ts
/** Return the chain-configured identity and reputation registry addresses. */
function getParams$3(client, parameters) {
	return getAction(client, readContract, "readContract")(getParams$3.call(parameters));
}
(function(_getParams) {
	function call(parameters = {}) {
		const { address = agent } = parameters;
		return {
			address,
			abi: agent$1,
			functionName: "getParams",
			args: []
		};
	}
	_getParams.call = call;
})(getParams$3 || (getParams$3 = {}));
//#endregion
//#region src/actions/eas/getParams.ts
/** Read the eas module params (schema registry / eas / indexer addresses). */
function getParams$2(client, parameters) {
	return getAction(client, readContract, "readContract")(getParams$2.call(parameters));
}
(function(_getParams) {
	function call(parameters = {}) {
		const { address = eas } = parameters;
		return {
			address,
			abi: eas$1,
			functionName: "getParams",
			args: []
		};
	}
	_getParams.call = call;
})(getParams$2 || (getParams$2 = {}));
//#endregion
//#region src/actions/okrw/getParams.ts
/** Return the authorized minter and the chain's OKRW mint denomination. */
function getParams$1(client, parameters) {
	return getAction(client, readContract, "readContract")(getParams$1.call(parameters));
}
(function(_getParams) {
	function call(parameters = {}) {
		const { address = okrw } = parameters;
		return {
			address,
			abi: okrw$1,
			functionName: "getParams",
			args: []
		};
	}
	_getParams.call = call;
})(getParams$1 || (getParams$1 = {}));
//#endregion
//#region src/actions/okrw/mint.ts
/** Mint OKRW to a recipient; only `OkrwParams.minter` may call this action. */
function mint(client, parameters) {
	const { args, gas, address = okrw } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: okrw$1,
		functionName: "mint",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_mint) {
	function call(parameters) {
		const { args, address = okrw } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: okrw$1,
				functionName: "mint",
				args
			})
		};
	}
	_mint.call = call;
})(mint || (mint = {}));
//#endregion
//#region src/actions/pcl/addressList.ts
/** Read list metadata; member addresses are queried separately. */
function addressList(client, parameters) {
	const { listId, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...addressList.call({
			listId,
			pclAddress
		})
	});
}
(function(_addressList) {
	function call(parameters) {
		const { listId, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "addressList",
			args: [listId]
		};
	}
	_addressList.call = call;
})(addressList || (addressList = {}));
//#endregion
//#region src/actions/pcl/addressListMembers.ts
/** Read one page of members, including for disabled lists. */
function addressListMembers(client, parameters) {
	const { listId, pageRequest, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...addressListMembers.call({
			listId,
			pageRequest,
			pclAddress
		})
	});
}
(function(_addressListMembers) {
	function call(parameters) {
		const { listId, pageRequest, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "addressListMembers",
			args: [listId, pageRequest]
		};
	}
	_addressListMembers.call = call;
})(addressListMembers || (addressListMembers = {}));
//#endregion
//#region src/actions/pcl/addressLists.ts
/** Read one page of shared list metadata. */
function addressLists(client, parameters) {
	const { pageRequest, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...addressLists.call({
			pageRequest,
			pclAddress
		})
	});
}
(function(_addressLists) {
	function call(parameters) {
		const { pageRequest, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "addressLists",
			args: [pageRequest]
		};
	}
	_addressLists.call = call;
})(addressLists || (addressLists = {}));
//#endregion
//#region src/actions/pcl/changeAddressListAdmin.ts
/** Transfer list administration to a nonzero address as its current admin. */
function changeAddressListAdmin(client, parameters) {
	const { listId, newAdmin, gas, pclAddress = pcl } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "changeAddressListAdmin",
		args: [listId, newAdmin],
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_changeAddressListAdmin) {
	function call(parameters) {
		const { listId, newAdmin, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "changeAddressListAdmin",
				args: [listId, newAdmin]
			})
		};
	}
	_changeAddressListAdmin.call = call;
})(changeAddressListAdmin || (changeAddressListAdmin = {}));
//#endregion
//#region src/actions/pcl/changeContractPolicies.ts
/**
* Replace a registered PCL proxy's policies as its current policy admin.
* `admin` becomes the next policy admin, including when `policies` is empty.
* Supply at most one root per selector; wildcard (`'0x'`) and matching roots both apply.
*/
function changeContractPolicies(client, parameters) {
	const { contract, admin, policies, gas, pclAddress = pcl } = parameters;
	const args = [{
		_contract: contract,
		admin,
		policies
	}];
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "changeContractPolicies",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_changeContractPolicies) {
	function call(parameters) {
		const { contract, admin, policies, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "changeContractPolicies",
				args: [{
					_contract: contract,
					admin,
					policies
				}]
			})
		};
	}
	_changeContractPolicies.call = call;
})(changeContractPolicies || (changeContractPolicies = {}));
//#endregion
//#region src/actions/pcl/contractPeriodicList.ts
/** Return paginated contract-scoped periodic counters and reset windows. */
function contractPeriodicList(client, parameters) {
	const { contract, user, selector, asset, resolveAgentOwners, pageRequest, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...contractPeriodicList.call({
			contract,
			user,
			selector,
			asset,
			resolveAgentOwners,
			pageRequest,
			pclAddress
		})
	});
}
(function(_contractPeriodicList) {
	function call(parameters) {
		const { contract, user, selector, asset, resolveAgentOwners, pageRequest, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "contractPeriodicList",
			args: [
				contract,
				user,
				selector,
				asset,
				resolveAgentOwners,
				pageRequest
			]
		};
	}
	_contractPeriodicList.call = call;
})(contractPeriodicList || (contractPeriodicList = {}));
//#endregion
//#region src/actions/pcl/contractPeriodicVolume.ts
/** Return every matching contract-scoped periodic-volume status for a user. */
function contractPeriodicVolume(client, parameters) {
	const { contract, user, selector, asset, resetPeriodSeconds, resolveAgentOwners, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...contractPeriodicVolume.call({
			contract,
			user,
			selector,
			asset,
			resetPeriodSeconds,
			resolveAgentOwners,
			pclAddress
		})
	});
}
(function(_contractPeriodicVolume) {
	function call(parameters) {
		const { contract, user, selector, asset, resetPeriodSeconds, resolveAgentOwners, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "contractPeriodicVolume",
			args: [
				contract,
				user,
				selector,
				asset,
				resetPeriodSeconds,
				resolveAgentOwners
			]
		};
	}
	_contractPeriodicVolume.call = call;
})(contractPeriodicVolume || (contractPeriodicVolume = {}));
//#endregion
//#region src/actions/pcl/contractPolicies.ts
/** Return a contract's registered admin and bound policy sets. */
function contractPolicies(client, parameters) {
	const { contract, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...contractPolicies.call({
			contract,
			pclAddress
		})
	});
}
(function(_contractPolicies) {
	function call(parameters) {
		const { contract, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "contractPolicies",
			args: [contract]
		};
	}
	_contractPolicies.call = call;
})(contractPolicies || (contractPolicies = {}));
//#endregion
//#region src/pcl/addressList.ts
var addressList_exports = /* @__PURE__ */ __exportAll({
	CreatedEventNotFoundError: () => AddressListCreatedEventNotFoundError,
	statuses: () => statuses,
	targets: () => targets
});
const statuses = statuses$1;
const targets = targets$1;
//#endregion
//#region src/actions/pcl/createAddressList.ts
/** Create a shared list whose admin is the immediate caller. */
function createAddressList(client, parameters = {}) {
	const { gas, pclAddress = pcl } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "createAddressList",
		args: [],
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_createAddressList) {
	function extractEvents(logs, options = {}) {
		const address = options.pclAddress ?? pcl;
		return parseEventLogs({
			abi: pcl$1,
			eventName: "AddressListCreated",
			strict: true,
			logs: logs.filter((log) => isAddressEqual(log.address, address))
		});
	}
	_createAddressList.extractEvents = extractEvents;
	function extractEvent(logs, options = {}) {
		const [event] = extractEvents(logs, options);
		if (!event) throw new AddressListCreatedEventNotFoundError();
		return event;
	}
	_createAddressList.extractEvent = extractEvent;
	function call(parameters = {}) {
		const { pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "createAddressList",
				args: []
			})
		};
	}
	_createAddressList.call = call;
})(createAddressList || (createAddressList = {}));
//#endregion
//#region src/actions/pcl/getParams.ts
/** Return the chain's policy admin and authorized PCL entrypoints. */
function getParams(client, parameters) {
	const { pclAddress, ...readOptions } = parameters ?? {};
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...getParams.call({ pclAddress })
	});
}
(function(_getParams) {
	function call(parameters = {}) {
		const { pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "getParams",
			args: []
		};
	}
	_getParams.call = call;
})(getParams || (getParams = {}));
//#endregion
//#region src/actions/pcl/globalPeriodicList.ts
/** Return paginated global periodic counters and their reset windows for a user and asset. */
function globalPeriodicList(client, parameters) {
	const { user, asset, resolveAgentOwners, pageRequest, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...globalPeriodicList.call({
			user,
			asset,
			resolveAgentOwners,
			pageRequest,
			pclAddress
		})
	});
}
(function(_globalPeriodicList) {
	function call(parameters) {
		const { user, asset, resolveAgentOwners, pageRequest, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "globalPeriodicList",
			args: [
				user,
				asset,
				resolveAgentOwners,
				pageRequest
			]
		};
	}
	_globalPeriodicList.call = call;
})(globalPeriodicList || (globalPeriodicList = {}));
//#endregion
//#region src/actions/pcl/globalPeriodicVolume.ts
/** Return every matching global periodic-volume status for a user. */
function globalPeriodicVolume(client, parameters) {
	const { user, asset, resetPeriodSeconds, resolveAgentOwners, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...globalPeriodicVolume.call({
			user,
			asset,
			resetPeriodSeconds,
			resolveAgentOwners,
			pclAddress
		})
	});
}
(function(_globalPeriodicVolume) {
	function call(parameters) {
		const { user, asset, resetPeriodSeconds, resolveAgentOwners, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "globalPeriodicVolume",
			args: [
				user,
				asset,
				resetPeriodSeconds,
				resolveAgentOwners
			]
		};
	}
	_globalPeriodicVolume.call = call;
})(globalPeriodicVolume || (globalPeriodicVolume = {}));
//#endregion
//#region src/actions/pcl/globalPolicies.ts
/** Return the policy sets currently enforced globally. */
function globalPolicies(client, parameters) {
	const { pclAddress, ...readOptions } = parameters ?? {};
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...globalPolicies.call({ pclAddress })
	});
}
(function(_globalPolicies) {
	function call(parameters = {}) {
		const { pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "globalPolicies",
			args: []
		};
	}
	_globalPolicies.call = call;
})(globalPolicies || (globalPolicies = {}));
//#endregion
//#region src/actions/pcl/isAddressListed.ts
/** Read membership. `member` is distinct from viem's execution `account`. */
function isAddressListed(client, parameters) {
	const { listId, member, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...isAddressListed.call({
			listId,
			member,
			pclAddress
		})
	});
}
(function(_isAddressListed) {
	function call(parameters) {
		const { listId, member, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "isAddressListed",
			args: [listId, member]
		};
	}
	_isAddressListed.call = call;
})(isAddressListed || (isAddressListed = {}));
//#endregion
//#region src/actions/pcl/pclProxy.ts
/** Return the proxy kind, current policy admin, and proxy address; all fields are zero if unregistered. */
function pclProxy(client, parameters) {
	const { proxy, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...pclProxy.call({
			proxy,
			pclAddress
		})
	});
}
(function(_pclProxy) {
	function call(parameters) {
		const { proxy, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "pclProxy",
			args: [proxy]
		};
	}
	_pclProxy.call = call;
})(pclProxy || (pclProxy = {}));
//#endregion
//#region src/actions/pcl/policyAdmin.ts
/** Return the address authorized to manage global policies and policy templates. */
function policyAdmin(client, parameters) {
	const { pclAddress, ...readOptions } = parameters ?? {};
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...policyAdmin.call({ pclAddress })
	});
}
(function(_policyAdmin) {
	function call(parameters = {}) {
		const { pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "policyAdmin",
			args: []
		};
	}
	_policyAdmin.call = call;
})(policyAdmin || (policyAdmin = {}));
//#endregion
//#region src/actions/pcl/policyTemplate.ts
/** Return the registered template metadata for a template ID. */
function policyTemplate(client, parameters) {
	const { templateId, pclAddress, ...readOptions } = parameters;
	return getAction(client, readContract, "readContract")({
		...readOptions,
		...policyTemplate.call({
			templateId,
			pclAddress
		})
	});
}
(function(_policyTemplate) {
	function call(parameters) {
		const { templateId, pclAddress = pcl } = parameters;
		return {
			address: pclAddress,
			abi: pcl$1,
			functionName: "policyTemplate",
			args: [templateId]
		};
	}
	_policyTemplate.call = call;
})(policyTemplate || (policyTemplate = {}));
//#endregion
//#region src/actions/pcl/registerPolicyTemplate.ts
/** Register a policy template; only `PclParams.policyAdmin` may do so. */
function registerPolicyTemplate(client, parameters) {
	const { templateId, gas, pclAddress = pcl } = parameters;
	const args = [templateId];
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "registerPolicyTemplate",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_registerPolicyTemplate) {
	function call(parameters) {
		const { templateId, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "registerPolicyTemplate",
				args: [templateId]
			})
		};
	}
	_registerPolicyTemplate.call = call;
})(registerPolicyTemplate || (registerPolicyTemplate = {}));
//#endregion
//#region src/actions/pcl/removeContractPolicies.ts
/**
* Clear a registered PCL proxy's policies as its current policy admin.
* The admin binding persists; clearing policies does not release policy authority.
*/
function removeContractPolicies(client, parameters) {
	const { contract, gas, pclAddress = pcl } = parameters;
	const args = [contract];
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "removeContractPolicies",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_removeContractPolicies) {
	function call(parameters) {
		const { contract, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "removeContractPolicies",
				args: [contract]
			})
		};
	}
	_removeContractPolicies.call = call;
})(removeContractPolicies || (removeContractPolicies = {}));
//#endregion
//#region src/actions/pcl/removeGlobalPolicies.ts
/** Remove the global policy set; only `PclParams.policyAdmin` may do so. */
function removeGlobalPolicies(client, parameters = {}) {
	const { gas, pclAddress = pcl } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "removeGlobalPolicies",
		args: [],
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_removeGlobalPolicies) {
	function call(parameters = {}) {
		const { pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "removeGlobalPolicies",
				args: []
			})
		};
	}
	_removeGlobalPolicies.call = call;
})(removeGlobalPolicies || (removeGlobalPolicies = {}));
//#endregion
//#region src/actions/pcl/removePolicyTemplate.ts
/**
* Remove a template as `PclParams.policyAdmin`, even if policies reference it.
* Referencing policies remain stored and block affected operations until the
* template is re-registered or policies are replaced. Direct policy-admin
* recovery calls remain available when a global template is missing.
*/
function removePolicyTemplate(client, parameters) {
	const { templateId, gas, pclAddress = pcl } = parameters;
	const args = [templateId];
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "removePolicyTemplate",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_removePolicyTemplate) {
	function call(parameters) {
		const { templateId, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "removePolicyTemplate",
				args: [templateId]
			})
		};
	}
	_removePolicyTemplate.call = call;
})(removePolicyTemplate || (removePolicyTemplate = {}));
//#endregion
//#region src/actions/pcl/setAddressListStatus.ts
/** Change status as the list admin. Disabled lists block consuming policies. */
function setAddressListStatus(client, parameters) {
	const { listId, status, gas, pclAddress = pcl } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "setAddressListStatus",
		args: [listId, status],
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_setAddressListStatus) {
	function call(parameters) {
		const { listId, status, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "setAddressListStatus",
				args: [listId, status]
			})
		};
	}
	_setAddressListStatus.call = call;
})(setAddressListStatus || (setAddressListStatus = {}));
//#endregion
//#region src/actions/pcl/setGlobalPolicies.ts
/**
* Replace the global policy set; only `PclParams.policyAdmin` may do so.
* A wildcard root (`selector: '0x'`) and the matching selector root both apply.
* Supply at most one composed root per selector, or an empty array to clear all
* global policies.
*/
function setGlobalPolicies(client, parameters) {
	const { policies, gas, pclAddress = pcl } = parameters;
	const args = [{ policies }];
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "setGlobalPolicies",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_setGlobalPolicies) {
	function call(parameters) {
		const { policies, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "setGlobalPolicies",
				args: [{ policies }]
			})
		};
	}
	_setGlobalPolicies.call = call;
})(setGlobalPolicies || (setGlobalPolicies = {}));
//#endregion
//#region src/actions/pcl/updateAddressList.ts
/** Add and remove disjoint member batches as the list's current admin. */
function updateAddressList(client, parameters) {
	const { listId, add, remove, gas, pclAddress = pcl } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address: pclAddress,
		abi: pcl$1,
		functionName: "updateAddressList",
		args: [
			listId,
			add,
			remove
		],
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_updateAddressList) {
	function call(parameters) {
		const { listId, add, remove, pclAddress = pcl } = parameters;
		return {
			to: pclAddress,
			data: encodeFunctionData({
				abi: pcl$1,
				functionName: "updateAddressList",
				args: [
					listId,
					add,
					remove
				]
			})
		};
	}
	_updateAddressList.call = call;
})(updateAddressList || (updateAddressList = {}));
//#endregion
//#region src/actions/reputation/appendResponse.ts
/** Attach a response (e.g. a rebuttal or acknowledgement) to an existing feedback entry. */
function appendResponse(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: reputationRegistryAbi,
		functionName: "appendResponse",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_appendResponse) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: reputationRegistryAbi,
				functionName: "appendResponse",
				args
			})
		};
	}
	_appendResponse.call = call;
})(appendResponse || (appendResponse = {}));
//#endregion
//#region src/actions/reputation/getClients.ts
/** Every client address that has ever given feedback for `agentId`. */
function getClients(client, parameters) {
	return getAction(client, readContract, "readContract")(getClients.call(parameters));
}
(function(_getClients) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: reputationRegistryAbi,
			functionName: "getClients",
			args
		};
	}
	_getClients.call = call;
})(getClients || (getClients = {}));
//#endregion
//#region src/actions/reputation/getLastIndex.ts
/** The most recent feedback index `clientAddress` has given `agentId`. */
function getLastIndex(client, parameters) {
	return getAction(client, readContract, "readContract")(getLastIndex.call(parameters));
}
(function(_getLastIndex) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: reputationRegistryAbi,
			functionName: "getLastIndex",
			args
		};
	}
	_getLastIndex.call = call;
})(getLastIndex || (getLastIndex = {}));
//#endregion
//#region src/actions/reputation/getResponseCount.ts
/**
* Count of `ResponseAppended` entries for one feedback item, optionally
* filtered to `responders` (an empty array counts all responders).
*/
function getResponseCount(client, parameters) {
	return getAction(client, readContract, "readContract")(getResponseCount.call(parameters));
}
(function(_getResponseCount) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: reputationRegistryAbi,
			functionName: "getResponseCount",
			args
		};
	}
	_getResponseCount.call = call;
})(getResponseCount || (getResponseCount = {}));
//#endregion
//#region src/actions/reputation/getVersion.ts
/**
* Build identifier of the deployed contract. Shares a selector with
* `IdentityRegistry.getVersion`, so the SDK exposes `identity` and
* `reputation` as separate namespaces.
*/
function getVersion(client, parameters) {
	return getAction(client, readContract, "readContract")(getVersion.call(parameters));
}
(function(_getVersion) {
	function call(parameters) {
		const { address } = parameters;
		return {
			address,
			abi: reputationRegistryAbi,
			functionName: "getVersion",
			args: []
		};
	}
	_getVersion.call = call;
})(getVersion || (getVersion = {}));
//#endregion
//#region src/actions/reputation/giveFeedback.ts
/**
* Record feedback for `agentId` from `msg.sender` as the client. Reverts
* "Self-feedback not allowed." if the caller is the agent's own owner/wallet
* — feedback must come from an actual counterparty.
*/
function giveFeedback(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: reputationRegistryAbi,
		functionName: "giveFeedback",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_giveFeedback) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: reputationRegistryAbi,
				functionName: "giveFeedback",
				args
			})
		};
	}
	_giveFeedback.call = call;
})(giveFeedback || (giveFeedback = {}));
//#endregion
//#region src/actions/reputation/identityRegistry.ts
/**
* The IdentityRegistry this ReputationRegistry was constructed against —
* set once at deploy time via the constructor's `identityRegistry_` param.
* Not the same thing as `client.identity`'s own address resolution; this is
* the reputation contract reporting which identity registry it trusts.
*/
function identityRegistry(client, parameters) {
	return getAction(client, readContract, "readContract")(identityRegistry.call(parameters));
}
(function(_identityRegistry) {
	function call(parameters) {
		const { address } = parameters;
		return {
			address,
			abi: reputationRegistryAbi,
			functionName: "identityRegistry",
			args: []
		};
	}
	_identityRegistry.call = call;
})(identityRegistry || (identityRegistry = {}));
//#endregion
//#region src/actions/reputation/readFeedback.ts
/** One feedback entry's stored value, tags, and revocation state. */
function readFeedback(client, parameters) {
	return getAction(client, readContract, "readContract")(readFeedback.call(parameters));
}
(function(_readFeedback) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			address,
			abi: reputationRegistryAbi,
			functionName: "readFeedback",
			args
		};
	}
	_readFeedback.call = call;
})(readFeedback || (readFeedback = {}));
//#endregion
//#region src/actions/reputation/revokeFeedback.ts
/** Mark a previously given feedback entry as revoked (`readFeedback().isRevoked` flips true). */
function revokeFeedback(client, parameters) {
	const { args, gas, address } = parameters;
	return getAction(client, writeContract, "writeContract")({
		address,
		abi: reputationRegistryAbi,
		functionName: "revokeFeedback",
		args,
		...gas !== void 0 ? { gas } : {}
	});
}
(function(_revokeFeedback) {
	function call(parameters) {
		const { args, address } = parameters;
		return {
			to: address,
			data: encodeFunctionData({
				abi: reputationRegistryAbi,
				functionName: "revokeFeedback",
				args
			})
		};
	}
	_revokeFeedback.call = call;
})(revokeFeedback || (revokeFeedback = {}));
//#endregion
export { simulatePclProxy as $, changeContractPolicies as A, unsetAgentWallet as B, globalPeriodicList as C, contractPolicies as D, addressList_exports as E, mint as F, registerWithMetadata as G, setAgentWallet as H, getParams$1 as I, isAuthorizedOrOwner as J, registerWithUri as K, getParams$2 as L, addressLists as M, addressListMembers as N, contractPeriodicVolume as O, addressList as P, eip712Domain as Q, getParams$3 as R, globalPeriodicVolume as S, createAddressList as T, setAgentURI as U, setMetadata as V, register as W, getMetadata as X, getVersion$1 as Y, getAgentWallet as Z, policyTemplate as _, pcl$1 as _t, getVersion as a, pclProxyKinds as at, isAddressListed as b, getClients as c, identityRegistryAbi as ct, setGlobalPolicies as d, okrw as dt, PclViolation as et, setAddressListStatus as f, pcl as ft, registerPolicyTemplate as g, okrw$1 as gt, removeContractPolicies as h, eas$1 as ht, giveFeedback as i, isPclProxyKind as it, changeAddressListAdmin as j, contractPeriodicList as k, appendResponse as l, agent as lt, removeGlobalPolicies as m, agent$1 as mt, readFeedback as n, PclProxyDeployedEventNotFoundError as nt, getResponseCount as o, errors as ot, removePolicyTemplate as p, privacy as pt, ownerOf as q, identityRegistry as r, RegisteredEventNotFoundError as rt, getLastIndex as s, reputationRegistryAbi as st, revokeFeedback as t, deployPclProxy as tt, updateAddressList as u, eas as ut, policyAdmin as v, privacy$1 as vt, getParams as w, globalPolicies as x, pclProxy as y, targets$1 as yt, getAgentIds as z };
