Object.defineProperty(exports, Symbol.toStringTag, { value: "Module" });
//#region .generated/abi/precompiles/agent/IAgent.ts
const iAgentAbi = [
	{
		type: "error",
		inputs: [{
			name: "reason",
			internalType: "string",
			type: "string"
		}],
		name: "ABISetupFailed"
	},
	{
		type: "error",
		inputs: [{
			name: "expected",
			internalType: "uint256",
			type: "uint256"
		}, {
			name: "actual",
			internalType: "uint256",
			type: "uint256"
		}],
		name: "ChainIdMismatch"
	},
	{
		type: "error",
		inputs: [{
			name: "eventKind",
			internalType: "string",
			type: "string"
		}, {
			name: "reason",
			internalType: "string",
			type: "string"
		}],
		name: "EventEmitFailed"
	},
	{
		type: "error",
		inputs: [],
		name: "FeeCapTooHigh"
	},
	{
		type: "error",
		inputs: [],
		name: "FloorDataGasTooLow"
	},
	{
		type: "error",
		inputs: [],
		name: "GasLimitExceeded"
	},
	{
		type: "error",
		inputs: [],
		name: "GasPriceTooLow"
	},
	{
		type: "error",
		inputs: [],
		name: "InsufficientFee"
	},
	{
		type: "error",
		inputs: [],
		name: "IntrinsicGasTooLow"
	},
	{
		type: "error",
		inputs: [{
			name: "bad",
			internalType: "string",
			type: "string"
		}],
		name: "InvalidAddress"
	},
	{
		type: "error",
		inputs: [{
			name: "amount",
			internalType: "string",
			type: "string"
		}],
		name: "InvalidAmount"
	},
	{
		type: "error",
		inputs: [{
			name: "height",
			internalType: "string",
			type: "string"
		}],
		name: "InvalidHeight"
	},
	{
		type: "error",
		inputs: [{
			name: "expected",
			internalType: "uint256",
			type: "uint256"
		}, {
			name: "got",
			internalType: "uint256",
			type: "uint256"
		}],
		name: "InvalidNumberOfArgs"
	},
	{
		type: "error",
		inputs: [
			{
				name: "method",
				internalType: "string",
				type: "string"
			},
			{
				name: "index",
				internalType: "uint256",
				type: "uint256"
			},
			{
				name: "value",
				internalType: "string",
				type: "string"
			}
		],
		name: "InvalidPageRequest"
	},
	{
		type: "error",
		inputs: [{
			name: "pubkey",
			internalType: "string",
			type: "string"
		}],
		name: "InvalidPubkey"
	},
	{
		type: "error",
		inputs: [{
			name: "got",
			internalType: "uint256",
			type: "uint256"
		}, {
			name: "expected",
			internalType: "uint256",
			type: "uint256"
		}],
		name: "InvalidPubkeySize"
	},
	{
		type: "error",
		inputs: [],
		name: "InvalidSender"
	},
	{
		type: "error",
		inputs: [{
			name: "msgMethod",
			internalType: "string",
			type: "string"
		}, {
			name: "reason",
			internalType: "string",
			type: "string"
		}],
		name: "MsgServerFailed"
	},
	{
		type: "error",
		inputs: [],
		name: "NonceGap"
	},
	{
		type: "error",
		inputs: [],
		name: "NonceTooLow"
	},
	{
		type: "error",
		inputs: [{
			name: "queryMethod",
			internalType: "string",
			type: "string"
		}, {
			name: "reason",
			internalType: "string",
			type: "string"
		}],
		name: "QueryFailed"
	},
	{
		type: "error",
		inputs: [{
			name: "msgSender",
			internalType: "address",
			type: "address"
		}, {
			name: "requester",
			internalType: "address",
			type: "address"
		}],
		name: "RequesterIsNotMsgSender"
	},
	{
		type: "error",
		inputs: [],
		name: "SDKInsufficientFunds"
	},
	{
		type: "error",
		inputs: [],
		name: "SDKInvalidAddress"
	},
	{
		type: "error",
		inputs: [],
		name: "SDKInvalidCoins"
	},
	{
		type: "error",
		inputs: [],
		name: "SDKInvalidRequest"
	},
	{
		type: "error",
		inputs: [],
		name: "SDKInvalidType"
	},
	{
		type: "error",
		inputs: [],
		name: "SDKNotFound"
	},
	{
		type: "error",
		inputs: [],
		name: "SDKUnauthorized"
	},
	{
		type: "error",
		inputs: [],
		name: "TipAboveFeeCap"
	},
	{
		type: "error",
		inputs: [],
		name: "TipTooHigh"
	},
	{
		type: "error",
		inputs: [{
			name: "methodName",
			internalType: "string",
			type: "string"
		}],
		name: "UnknownMethod"
	},
	{
		type: "error",
		inputs: [{
			name: "codespace",
			internalType: "string",
			type: "string"
		}, {
			name: "code",
			internalType: "uint32",
			type: "uint32"
		}],
		name: "UnmappedCosmosError"
	},
	{
		type: "function",
		inputs: [{
			name: "wallet",
			internalType: "address",
			type: "address"
		}, {
			name: "pageRequest",
			internalType: "struct PageRequest",
			type: "tuple",
			components: [
				{
					name: "key",
					internalType: "bytes",
					type: "bytes"
				},
				{
					name: "offset",
					internalType: "uint64",
					type: "uint64"
				},
				{
					name: "limit",
					internalType: "uint64",
					type: "uint64"
				},
				{
					name: "countTotal",
					internalType: "bool",
					type: "bool"
				},
				{
					name: "reverse",
					internalType: "bool",
					type: "bool"
				}
			]
		}],
		name: "getAgentIds",
		outputs: [{
			name: "agentIds",
			internalType: "uint256[]",
			type: "uint256[]"
		}, {
			name: "pageResponse",
			internalType: "struct PageResponse",
			type: "tuple",
			components: [{
				name: "nextKey",
				internalType: "bytes",
				type: "bytes"
			}, {
				name: "total",
				internalType: "uint64",
				type: "uint64"
			}]
		}],
		stateMutability: "view"
	},
	{
		type: "function",
		inputs: [],
		name: "getParams",
		outputs: [{
			name: "",
			internalType: "struct IAgent.Params",
			type: "tuple",
			components: [{
				name: "identityRegistry",
				internalType: "address",
				type: "address"
			}, {
				name: "reputationRegistry",
				internalType: "address",
				type: "address"
			}]
		}],
		stateMutability: "view"
	}
];
const iAgentAddress = "0x100000000000000000000000000000000000000A";
const iAgentConfig = {
	address: iAgentAddress,
	abi: iAgentAbi
};
//#endregion
exports.iAgentAbi = iAgentAbi;
exports.iAgentAddress = iAgentAddress;
exports.iAgentConfig = iAgentConfig;
