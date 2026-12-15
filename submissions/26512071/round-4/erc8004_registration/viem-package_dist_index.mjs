import { t as __exportAll } from "./chunk-CfYAbeIz.mjs";
import { $ as simulatePclProxy, A as changeContractPolicies, B as unsetAgentWallet, C as globalPeriodicList, D as contractPolicies, E as addressList_exports, F as mint, G as registerWithMetadata, H as setAgentWallet, I as getParams$1, J as isAuthorizedOrOwner, K as registerWithUri, L as getParams$2, M as addressLists, N as addressListMembers, O as contractPeriodicVolume, P as addressList, Q as eip712Domain, R as getParams$3, S as globalPeriodicVolume, T as createAddressList, U as setAgentURI, V as setMetadata, W as register, X as getMetadata, Y as getVersion, Z as getAgentWallet, _ as policyTemplate, _t as pcl$3, a as getVersion$1, at as pclProxyKinds, b as isAddressListed, c as getClients, ct as identityRegistryAbi, d as setGlobalPolicies, dt as okrw$4, et as PclViolation, f as setAddressListStatus, ft as pcl$4, g as registerPolicyTemplate, gt as okrw$3, h as removeContractPolicies, ht as eas$3, i as giveFeedback, it as isPclProxyKind, j as changeAddressListAdmin, k as contractPeriodicList, l as appendResponse, lt as agent$4, m as removeGlobalPolicies, mt as agent$3, n as readFeedback, nt as PclProxyDeployedEventNotFoundError, o as getResponseCount, ot as errors, p as removePolicyTemplate, pt as privacy$4, q as ownerOf, r as identityRegistry, rt as RegisteredEventNotFoundError, s as getLastIndex, st as reputationRegistryAbi, t as revokeFeedback, tt as deployPclProxy, u as updateAddressList, ut as eas$4, v as policyAdmin, vt as privacy$3, w as getParams, x as globalPolicies, y as pclProxy, yt as targets, z as getAgentIds } from "./revokeFeedback-DeWpQU48.mjs";
import { t as marooTestnet } from "./marooTestnet-oIGZ1z3m.mjs";
import { formatAbiItem, getAction } from "viem/utils";
import { BaseError, decodeAbiParameters, encodeAbiParameters, getAddress, isAddress, isHex, maxUint256, size, toFunctionSelector, zeroAddress } from "viem";
import { readContract } from "viem/actions";
//#region ../core/src/pcl/policy/constants.ts
/** `VolumeUnitPolicy.maxLimit` sentinel meaning "no upper bound". */
const noMaxLimit$1 = 2n ** 256n - 1n;
//#endregion
//#region ../core/src/pcl/policy/quantifiers.ts
const logicalQuantifiers$1 = {
	Unspecified: 0,
	And: 1,
	Or: 2
};
const forEachQuantifiers$1 = {
	Unspecified: 0,
	Any: 1,
	Every: 2
};
const forEachSubjects$1 = {
	Unspecified: 0,
	AgentOwners: 1
};
//#endregion
//#region ../core/src/pcl/policy/schema.ts
/** PCL policy payload ABI definitions, including historical wire formats. */
const policySetComponents = [
	{
		name: "templateId",
		type: "string"
	},
	{
		name: "policy",
		type: "bytes"
	},
	{
		name: "selector",
		type: "bytes"
	}
];
/**
* `templateId` → the ABI parameters of its `policy` bytes payload.
*
* Each entry is a one-element parameter list wrapping the payload tuple, so
* `decodeAbiParameters(codec, bytes)[0]` is the decoded struct.
*/
const policyCodecs$1 = {
	EAS_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [
			{
				name: "easContract",
				type: "address"
			},
			{
				name: "indexContract",
				type: "address"
			},
			{
				name: "schemaUid",
				type: "bytes32"
			}
		]
	}],
	DENYLIST_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [{
			name: "addresses",
			type: "address[]"
		}]
	}],
	ALLOW_LIST_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [{
			name: "listId",
			type: "uint64"
		}, {
			name: "target",
			type: "uint8"
		}]
	}],
	DENY_LIST_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [{
			name: "listId",
			type: "uint64"
		}, {
			name: "target",
			type: "uint8"
		}]
	}],
	VOLUME_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [{
			name: "tokens",
			type: "string[]"
		}, {
			name: "limits",
			type: "tuple[]",
			components: [{
				name: "minLimit",
				type: "uint256"
			}, {
				name: "maxLimit",
				type: "uint256"
			}]
		}]
	}],
	PERIODIC_VOLUME_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [{
			name: "tokens",
			type: "string[]"
		}, {
			name: "limits",
			type: "tuple[]",
			components: [{
				name: "maxAmount",
				type: "uint256"
			}, {
				name: "resetPeriodSeconds",
				type: "uint64"
			}]
		}]
	}],
	OKRW_EAS_TRANSFER_LIMIT_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [
			{
				name: "easContract",
				type: "address"
			},
			{
				name: "indexContract",
				type: "address"
			},
			{
				name: "schemaUid",
				type: "bytes32"
			},
			{
				name: "transferLimitAmount",
				type: "uint256"
			}
		]
	}],
	OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [
			{
				name: "easContract",
				type: "address"
			},
			{
				name: "indexContract",
				type: "address"
			},
			{
				name: "schemaUid",
				type: "bytes32"
			},
			{
				name: "maxAmount",
				type: "uint256"
			},
			{
				name: "resetPeriodSeconds",
				type: "uint64"
			}
		]
	}],
	AGENT_OKRW_TRANSFER_LIMIT_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [{
			name: "reserved",
			type: "uint256"
		}]
	}],
	LOGICAL_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [{
			name: "quantifier",
			type: "uint8"
		}, {
			name: "children",
			type: "tuple[]",
			components: policySetComponents
		}]
	}],
	FOR_EACH_POLICY: [{
		name: "policy",
		type: "tuple",
		components: [
			{
				name: "quantifier",
				type: "uint8"
			},
			{
				name: "subject",
				type: "uint8"
			},
			{
				name: "child",
				type: "tuple",
				components: policySetComponents
			}
		]
	}]
};
//#endregion
//#region ../core/src/pcl/policy/templates.ts
/** Templates available for authoring on the current chain. */
const policyTemplateIds$1 = [
	"EAS_POLICY",
	"ALLOW_LIST_POLICY",
	"DENY_LIST_POLICY",
	"VOLUME_POLICY",
	"PERIODIC_VOLUME_POLICY",
	"AGENT_OKRW_TRANSFER_LIMIT_POLICY",
	"LOGICAL_POLICY",
	"FOR_EACH_POLICY"
];
/** Narrow a template ID to a known wire format, including retired templates. */
const isPolicyTemplateId$1 = (id) => Object.hasOwn(policyCodecs$1, id);
//#endregion
//#region src/abis.ts
var abis_exports = /* @__PURE__ */ __exportAll({
	agent: () => agent$2,
	eas: () => eas$2,
	errors: () => errors,
	okrw: () => okrw$2,
	pcl: () => pcl$2,
	privacy: () => privacy$2
});
const agent$2 = agent$3;
const eas$2 = eas$3;
const okrw$2 = okrw$3;
const pcl$2 = pcl$3;
const privacy$2 = privacy$3;
//#endregion
//#region src/addresses.ts
var addresses_exports = /* @__PURE__ */ __exportAll({
	agent: () => agent$1,
	eas: () => eas$1,
	okrw: () => okrw$1,
	pcl: () => pcl$1,
	privacy: () => privacy$1
});
const agent$1 = agent$4;
const eas$1 = eas$4;
const okrw$1 = okrw$4;
const pcl$1 = pcl$4;
const privacy$1 = privacy$4;
//#endregion
//#region src/constants.ts
const noMaxLimit = noMaxLimit$1;
const selectorAll = "0x";
//#endregion
//#region src/errors/identity.ts
/**
* Thrown by {@link resolveIdentityRegistry} when `agent.getParams()` reports
* the zero address for `identityRegistry` — the chain has no ERC-8004
* IdentityRegistry preinstalled (or `agent.getParams()` has drifted for this
* network). Mirrors the intent of viem's own `ChainDoesNotSupportContract`:
* fail with a name a caller can switch on, instead of whatever a read or write
* against `address(0)` happens to surface downstream.
*/
var IdentityRegistryNotConfiguredError = class extends BaseError {
	chain;
	constructor(chain) {
		super(`IdentityRegistry is not configured${chain ? ` on chain "${chain.name}"` : ""} — \`agent.getParams().identityRegistry\` is the zero address.`, {
			metaMessages: [
				"This could be due to any of the following:",
				"- The chain has no ERC-8004 registries preinstalled.",
				"- `agent.getParams()` hasn't been kept in sync for this network.",
				"",
				"Pass an explicit `address` to override (a custom deployment or a test fixture)."
			],
			name: "IdentityRegistryNotConfiguredError"
		});
		this.chain = chain;
	}
};
//#endregion
//#region src/core/registryAddress.ts
let cache = /* @__PURE__ */ new WeakMap();
/** Resolve both ERC-8004 registry addresses from one Agent precompile read. */
async function resolveRegistryAddresses(client) {
	const cached = cache.get(client);
	if (cached) return cached;
	const registries = await getAction(client, readContract, "readContract")({
		address: agent$4,
		abi: agent$3,
		functionName: "getParams",
		args: []
	});
	if (registries.identityRegistry !== zeroAddress && registries.reputationRegistry !== zeroAddress) cache.set(client, registries);
	return registries;
}
//#endregion
//#region src/core/identityAddress.ts
/**
* Resolve the IdentityRegistry address for `client`: an explicit `override`
* always wins (and is never cached — it's the caller's to manage), then the
* shared per-client registry cache, then `agent.getParams().identityRegistry`.
*/
async function resolveIdentityRegistry(client, override) {
	if (override) return override;
	const { identityRegistry } = await resolveRegistryAddresses(client);
	if (identityRegistry === zeroAddress) throw new IdentityRegistryNotConfiguredError(client.chain);
	return identityRegistry;
}
//#endregion
//#region src/core/proxyGuard.ts
/** Whether `proxy` is currently registered as a PCL proxy on-chain. */
async function isPclProxy(client, parameters) {
	const { proxy, pclAddress = pcl$4 } = parameters;
	const entry = await getAction(client, readContract, "readContract")({
		address: pclAddress,
		abi: pcl$3,
		functionName: "pclProxy",
		args: [proxy]
	});
	const kind = typeof entry === "object" && entry !== null ? entry.kind : entry;
	return Number(kind) !== pclProxyKinds.Unspecified;
}
//#endregion
//#region src/errors/reputation.ts
/**
* Thrown by {@link resolveReputationRegistry} when `agent.getParams()` reports
* the zero address for `reputationRegistry` — the chain has no ERC-8004
* ReputationRegistry preinstalled (or `agent.getParams()` has drifted for this
* network). Mirrors {@link IdentityRegistryNotConfiguredError}: fail with a
* name a caller can switch on, instead of whatever a read or write against
* `address(0)` happens to surface downstream.
*/
var ReputationRegistryNotConfiguredError = class extends BaseError {
	chain;
	constructor(chain) {
		super(`ReputationRegistry is not configured${chain ? ` on chain "${chain.name}"` : ""} — \`agent.getParams().reputationRegistry\` is the zero address.`, {
			metaMessages: [
				"This could be due to any of the following:",
				"- The chain has no ERC-8004 registries preinstalled.",
				"- `agent.getParams()` hasn't been kept in sync for this network.",
				"",
				"Pass an explicit `address` to override (a custom deployment or a test fixture)."
			],
			name: "ReputationRegistryNotConfiguredError"
		});
		this.chain = chain;
	}
};
//#endregion
//#region src/core/reputationAddress.ts
/**
* Resolve the ReputationRegistry address for `client`: an explicit `override`
* always wins (and is never cached — it's the caller's to manage), then the
* shared per-client registry cache, then `agent.getParams().reputationRegistry`.
*/
async function resolveReputationRegistry(client, override) {
	if (override) return override;
	const { reputationRegistry } = await resolveRegistryAddresses(client);
	if (reputationRegistry === zeroAddress) throw new ReputationRegistryNotConfiguredError(client.chain);
	return reputationRegistry;
}
//#endregion
//#region src/decorators/identity.ts
function identityReadActions(config = {}) {
	return (client) => ({
		getAgentWallet: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return getAgentWallet(client, {
				...parameters,
				address
			});
		},
		isAuthorizedOrOwner: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return isAuthorizedOrOwner(client, {
				...parameters,
				address
			});
		},
		getMetadata: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return getMetadata(client, {
				...parameters,
				address
			});
		},
		ownerOf: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return ownerOf(client, {
				...parameters,
				address
			});
		},
		eip712Domain: async (parameters = {}) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return eip712Domain(client, {
				...parameters,
				address
			});
		},
		getVersion: async (parameters = {}) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return getVersion(client, {
				...parameters,
				address
			});
		}
	});
}
function identityWriteActions(config = {}) {
	return (client) => ({
		register: async (parameters = {}) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return register(client, {
				...parameters,
				address
			});
		},
		registerWithUri: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return registerWithUri(client, {
				...parameters,
				address
			});
		},
		registerWithMetadata: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return registerWithMetadata(client, {
				...parameters,
				address
			});
		},
		setAgentWallet: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return setAgentWallet(client, {
				...parameters,
				address
			});
		},
		unsetAgentWallet: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return unsetAgentWallet(client, {
				...parameters,
				address
			});
		},
		setMetadata: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return setMetadata(client, {
				...parameters,
				address
			});
		},
		setAgentURI: async (parameters) => {
			const address = await resolveIdentityRegistry(client, parameters.address ?? config.address);
			return setAgentURI(client, {
				...parameters,
				address
			});
		}
	});
}
//#endregion
//#region src/decorators/precompiles.ts
function pclReadActions(config = {}) {
	return (client) => ({
		addressList: Object.assign((parameters) => addressList(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => addressList.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		addressLists: Object.assign((parameters) => addressLists(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => addressLists.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		addressListMembers: Object.assign((parameters) => addressListMembers(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => addressListMembers.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		isAddressListed: Object.assign((parameters) => isAddressListed(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => isAddressListed.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		getParams: Object.assign((parameters) => getParams(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => getParams.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		policyAdmin: Object.assign((parameters) => policyAdmin(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => policyAdmin.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		pclProxy: Object.assign((parameters) => pclProxy(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => pclProxy.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		policyTemplate: Object.assign((parameters) => policyTemplate(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => policyTemplate.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		globalPolicies: Object.assign((parameters) => globalPolicies(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => globalPolicies.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		globalPeriodicList: Object.assign((parameters) => globalPeriodicList(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => globalPeriodicList.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		globalPeriodicVolume: Object.assign((parameters) => globalPeriodicVolume(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => globalPeriodicVolume.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		contractPolicies: Object.assign((parameters) => contractPolicies(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => contractPolicies.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		contractPeriodicList: Object.assign((parameters) => contractPeriodicList(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => contractPeriodicList.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		contractPeriodicVolume: Object.assign((parameters) => contractPeriodicVolume(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => contractPeriodicVolume.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) })
	});
}
function pclWriteActions(config = {}) {
	return (client) => ({
		createAddressList: Object.assign((parameters) => createAddressList(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), {
			call: (parameters) => createAddressList.call({
				...parameters,
				pclAddress: parameters?.pclAddress ?? config.pclAddress
			}),
			extractEvents: (logs, options = {}) => createAddressList.extractEvents(logs, { pclAddress: options.pclAddress ?? config.pclAddress }),
			extractEvent: (logs, options = {}) => createAddressList.extractEvent(logs, { pclAddress: options.pclAddress ?? config.pclAddress })
		}),
		updateAddressList: Object.assign((parameters) => updateAddressList(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => updateAddressList.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		changeAddressListAdmin: Object.assign((parameters) => changeAddressListAdmin(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => changeAddressListAdmin.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		setAddressListStatus: Object.assign((parameters) => setAddressListStatus(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => setAddressListStatus.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		changeContractPolicies: Object.assign((parameters) => changeContractPolicies(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => changeContractPolicies.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		setGlobalPolicies: Object.assign((parameters) => setGlobalPolicies(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => setGlobalPolicies.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		removeGlobalPolicies: Object.assign((parameters) => removeGlobalPolicies(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => removeGlobalPolicies.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		removeContractPolicies: Object.assign((parameters) => removeContractPolicies(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => removeContractPolicies.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		registerPolicyTemplate: Object.assign((parameters) => registerPolicyTemplate(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => registerPolicyTemplate.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) }),
		removePolicyTemplate: Object.assign((parameters) => removePolicyTemplate(client, {
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}), { call: (parameters) => removePolicyTemplate.call({
			...parameters,
			pclAddress: parameters?.pclAddress ?? config.pclAddress
		}) })
	});
}
function okrwReadActions(config = {}) {
	return (client) => ({ getParams: Object.assign((parameters) => getParams$1(client, {
		...parameters,
		address: parameters?.address ?? config.address
	}), { call: (parameters) => getParams$1.call({
		...parameters,
		address: parameters?.address ?? config.address
	}) }) });
}
function okrwWriteActions(config = {}) {
	return (client) => ({ mint: Object.assign((parameters) => mint(client, {
		...parameters,
		address: parameters?.address ?? config.address
	}), { call: (parameters) => mint.call({
		...parameters,
		address: parameters?.address ?? config.address
	}) }) });
}
function easReadActions(config = {}) {
	return (client) => ({ getParams: Object.assign((parameters) => getParams$2(client, {
		...parameters,
		address: parameters?.address ?? config.address
	}), { call: (parameters) => getParams$2.call({
		...parameters,
		address: parameters?.address ?? config.address
	}) }) });
}
function agentReadActions(config = {}) {
	return (client) => ({
		getParams: Object.assign((parameters) => getParams$3(client, {
			...parameters,
			address: parameters?.address ?? config.address
		}), { call: (parameters) => getParams$3.call({
			...parameters,
			address: parameters?.address ?? config.address
		}) }),
		getAgentIds: Object.assign((parameters) => getAgentIds(client, {
			...parameters,
			address: parameters?.address ?? config.address
		}), { call: (parameters) => getAgentIds.call({
			...parameters,
			address: parameters?.address ?? config.address
		}) })
	});
}
//#endregion
//#region src/decorators/reputation.ts
function reputationReadActions(config = {}) {
	return (client) => ({
		getClients: async (parameters) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return getClients(client, {
				...parameters,
				address
			});
		},
		getLastIndex: async (parameters) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return getLastIndex(client, {
				...parameters,
				address
			});
		},
		getResponseCount: async (parameters) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return getResponseCount(client, {
				...parameters,
				address
			});
		},
		readFeedback: async (parameters) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return readFeedback(client, {
				...parameters,
				address
			});
		},
		identityRegistry: async (parameters = {}) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return identityRegistry(client, {
				...parameters,
				address
			});
		},
		getVersion: async (parameters = {}) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return getVersion$1(client, {
				...parameters,
				address
			});
		}
	});
}
function reputationWriteActions(config = {}) {
	return (client) => ({
		appendResponse: async (parameters) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return appendResponse(client, {
				...parameters,
				address
			});
		},
		giveFeedback: async (parameters) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return giveFeedback(client, {
				...parameters,
				address
			});
		},
		revokeFeedback: async (parameters) => {
			const address = await resolveReputationRegistry(client, parameters.address ?? config.address);
			return revokeFeedback(client, {
				...parameters,
				address
			});
		}
	});
}
//#endregion
//#region src/decorators/maroo.ts
/**
* Read actions for Maroo precompiles and chain-resolved agent registries.
*
* @example
* ```ts
* const client = createPublicClient({ chain: marooTestnet, transport: http() })
*   .extend(marooPublicActions())
*
* const { policyAdmin, entrypoints } = await client.pcl.getParams()
* const { policies } = await client.pcl.globalPolicies()
* const [ids, page] = await client.agent.getAgentIds({ args: [wallet, pageRequest] })
* ```
*/
function marooPublicActions() {
	return (client) => ({
		pcl: {
			...pclReadActions()(client),
			simulatePclProxy: (parameters) => simulatePclProxy(client, parameters)
		},
		okrw: okrwReadActions()(client),
		eas: easReadActions()(client),
		agent: agentReadActions()(client),
		identity: identityReadActions()(client),
		reputation: reputationReadActions()(client)
	});
}
/**
* @example
* ```ts
* const client = createWalletClient({ chain: marooTestnet, account, transport: http() })
*   .extend(marooWalletActions())
*
* const hash = await client.pcl.deployPclProxy({
*   kind: pclProxyKinds.Transparent,
*   logic,
*   initialOwner: account.address,
*   initializer,
* })
* ```
*/
function marooWalletActions() {
	return (client) => ({
		pcl: {
			...pclWriteActions()(client),
			deployPclProxy: Object.assign((parameters) => deployPclProxy(client, parameters), {
				call: deployPclProxy.call,
				extractEvent: deployPclProxy.extractEvent,
				extractEvents: deployPclProxy.extractEvents
			})
		},
		okrw: okrwWriteActions()(client),
		identity: identityWriteActions()(client),
		reputation: reputationWriteActions()(client)
	});
}
//#endregion
//#region src/errors/sdk.ts
/**
* Errors this package raises on its own behalf (bad input, unsupported ABI
* shapes) — as opposed to viem decoded errors and `PclViolation`, which are decoded
* chain data rather than SDK faults.
*
* All of them extend viem's `BaseError`, so a host app can `.walk()` the cause
* chain and switch on `name` exactly as it does for viem's own errors, and they
* carry `shortMessage` / `metaMessages` in the standard shape.
*
* Two deliberate omissions, both traps for a third-party building on viem:
*
* - **No `docsPath`.** viem's default `getDocsUrl` resolves it against
*   `https://viem.sh`, so passing a docs path without an explicit `docsBaseUrl`
*   renders a link into *viem's* docs that does not exist.
* - **We never call `setErrorConfig`.** It is process-global: a library that
*   sets it would rewrite the docs URL and version footer of the host app's own
*   viem errors.
*/
/** Thrown by the policy codec on malformed input — bad selector, runaway nesting. */
var PolicyCodecError = class extends BaseError {
	constructor(shortMessage, metaMessages) {
		super(shortMessage, {
			name: "PolicyCodecError",
			metaMessages
		});
	}
};
//#endregion
//#region src/pcl/index.ts
var pcl_exports = /* @__PURE__ */ __exportAll({ AddressList: () => addressList_exports });
//#endregion
//#region src/codec/policy.ts
const forEachQuantifiers = forEachQuantifiers$1;
const forEachSubjects = forEachSubjects$1;
const isPolicyTemplateId = isPolicyTemplateId$1;
const logicalQuantifiers = logicalQuantifiers$1;
const policyCodecs = policyCodecs$1;
const policyTemplateIds = policyTemplateIds$1;
/**
* PCL policy codec.
*
* `PolicySet.policy` is an opaque `bytes` field whose layout is chosen by the
* sibling `templateId` string. Current layouts follow the chain's
* `_policies(...)` declaration; retired layouts remain for historical state.
*/
const nameOf = (e, v) => Object.keys(e).find((k) => e[k] === v);
const maxDepth = 8;
const isKnown = isPolicyTemplateId;
/**
* Recursively decode a `PolicySet` returned by `globalPolicies()` or
* `contractPolicies()` into a readable tree.
*
* Unrecognised template ids decode to `{ unknown: true, raw }` rather than
* throwing, so a chain upgrade that adds a policy type degrades a dApp's
* policy inspector instead of breaking it.
*/
function decodePolicySet(set, depth = 0) {
	if (depth > maxDepth) return {
		templateId: set.templateId,
		selector: set.selector,
		raw: set.policy,
		unknown: true,
		reason: "max-depth"
	};
	const { selector } = set;
	if (!isKnown(set.templateId)) return {
		templateId: set.templateId,
		selector,
		raw: set.policy,
		unknown: true,
		reason: "unknown-template"
	};
	try {
		switch (set.templateId) {
			case "ALLOW_LIST_POLICY":
			case "DENY_LIST_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs[set.templateId], set.policy);
				const target = nameOf(targets, p.target);
				if (!target) return {
					templateId: set.templateId,
					selector,
					raw: set.policy,
					unknown: true,
					reason: "malformed-payload"
				};
				return {
					templateId: set.templateId,
					selector,
					listId: p.listId,
					target
				};
			}
			case "EAS_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.EAS_POLICY, set.policy);
				return {
					templateId: "EAS_POLICY",
					selector,
					easContract: p.easContract,
					indexContract: p.indexContract,
					schemaUid: p.schemaUid
				};
			}
			case "DENYLIST_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.DENYLIST_POLICY, set.policy);
				return {
					templateId: "DENYLIST_POLICY",
					selector,
					addresses: p.addresses
				};
			}
			case "VOLUME_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.VOLUME_POLICY, set.policy);
				if (p.tokens.length !== p.limits.length) return {
					templateId: set.templateId,
					selector,
					raw: set.policy,
					unknown: true,
					reason: "malformed-payload"
				};
				return {
					templateId: "VOLUME_POLICY",
					selector,
					limits: p.tokens.map((token, i) => ({
						token,
						minLimit: p.limits[i].minLimit,
						maxLimit: p.limits[i].maxLimit
					}))
				};
			}
			case "PERIODIC_VOLUME_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.PERIODIC_VOLUME_POLICY, set.policy);
				if (p.tokens.length !== p.limits.length) return {
					templateId: set.templateId,
					selector,
					raw: set.policy,
					unknown: true,
					reason: "malformed-payload"
				};
				return {
					templateId: "PERIODIC_VOLUME_POLICY",
					selector,
					limits: p.tokens.map((token, i) => ({
						token,
						maxAmount: p.limits[i].maxAmount,
						resetPeriodSeconds: p.limits[i].resetPeriodSeconds
					}))
				};
			}
			case "OKRW_EAS_TRANSFER_LIMIT_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.OKRW_EAS_TRANSFER_LIMIT_POLICY, set.policy);
				return {
					templateId: "OKRW_EAS_TRANSFER_LIMIT_POLICY",
					selector,
					easContract: p.easContract,
					indexContract: p.indexContract,
					schemaUid: p.schemaUid,
					transferLimitAmount: p.transferLimitAmount
				};
			}
			case "OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY, set.policy);
				return {
					templateId: "OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY",
					selector,
					easContract: p.easContract,
					indexContract: p.indexContract,
					schemaUid: p.schemaUid,
					maxAmount: p.maxAmount,
					resetPeriodSeconds: p.resetPeriodSeconds
				};
			}
			case "AGENT_OKRW_TRANSFER_LIMIT_POLICY":
				decodeAbiParameters(policyCodecs.AGENT_OKRW_TRANSFER_LIMIT_POLICY, set.policy);
				return {
					templateId: "AGENT_OKRW_TRANSFER_LIMIT_POLICY",
					selector
				};
			case "LOGICAL_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.LOGICAL_POLICY, set.policy);
				const quantifier = nameOf(logicalQuantifiers, p.quantifier);
				if (!quantifier) return {
					templateId: set.templateId,
					selector,
					raw: set.policy,
					unknown: true,
					reason: "malformed-payload"
				};
				return {
					templateId: "LOGICAL_POLICY",
					selector,
					quantifier,
					children: p.children.map((c) => decodePolicySet(c, depth + 1))
				};
			}
			case "FOR_EACH_POLICY": {
				const [p] = decodeAbiParameters(policyCodecs.FOR_EACH_POLICY, set.policy);
				const quantifier = nameOf(forEachQuantifiers, p.quantifier);
				const subject = nameOf(forEachSubjects, p.subject);
				if (!quantifier || !subject) return {
					templateId: set.templateId,
					selector,
					raw: set.policy,
					unknown: true,
					reason: "malformed-payload"
				};
				return {
					templateId: "FOR_EACH_POLICY",
					selector,
					quantifier,
					subject,
					child: decodePolicySet(p.child, depth + 1)
				};
			}
			default: return {
				templateId: set.templateId,
				selector,
				raw: set.policy,
				unknown: true,
				reason: "malformed-payload"
			};
		}
	} catch {
		return {
			templateId: set.templateId,
			selector,
			raw: set.policy,
			unknown: true,
			reason: "malformed-payload"
		};
	}
}
/**
* ABI-encode a policy payload for its template.
*
* The `policy` argument is typed per `templateId` via {@link PolicyInput}, so
* the public signature is fully checked. The single internal cast is the
* unavoidable one: indexing `policyCodecs` by a generic `id` yields a union
* that `encodeAbiParameters` cannot unify positionally (viem does the same at
* this boundary).
*
* Admin-facing: only `policyAdmin` may set global policies, and only a
* contract's bound admin may change its contract policies.
*/
function encodePolicy(templateId, policy) {
	const codec = policyCodecs[templateId];
	return encodeAbiParameters(codec, [policy]);
}
/**
* Normalize a function selector for a `PolicySet`.
*
* The chain accepts either an empty value (wildcard, stored internally as
* `"__all__"`) or exactly 4 bytes, lowercased. Anything else is rejected with
* `InvalidSelector`.
*/
function normalizeSelector(selector) {
	if (!selector || selector === "0x") return "0x";
	if (!isHex(selector) || selector.length !== 10) throw new PolicyCodecError(`selector must be 4 bytes of hex (8 hex chars), got "${selector}"`);
	return `0x${selector.slice(2).toLowerCase()}`;
}
//#endregion
//#region src/policy.ts
const asCodecError = (operation) => {
	try {
		return operation();
	} catch (error) {
		if (error instanceof PolicyCodecError) throw error;
		if (error instanceof BaseError) throw new PolicyCodecError(error.shortMessage);
		if (error instanceof Error) throw new PolicyCodecError(error.message);
		throw new PolicyCodecError(String(error));
	}
};
const opaque = (value) => ({
	kind: "opaque",
	templateId: value.templateId,
	selector: value.selector,
	policy: value.raw,
	reason: value.reason
});
const fromDecoded = (decoded) => {
	if ("unknown" in decoded) return opaque(decoded);
	const { selector } = decoded;
	switch (decoded.templateId) {
		case "EAS_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: {
				easContract: getAddress(decoded.easContract),
				indexContract: getAddress(decoded.indexContract),
				schemaUid: decoded.schemaUid
			}
		};
		case "ALLOW_LIST_POLICY":
		case "DENY_LIST_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: {
				listId: decoded.listId,
				target: decoded.target
			}
		};
		case "DENYLIST_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: { addresses: decoded.addresses.map((address) => getAddress(address)) }
		};
		case "VOLUME_POLICY":
		case "PERIODIC_VOLUME_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: { limits: decoded.limits }
		};
		case "OKRW_EAS_TRANSFER_LIMIT_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: {
				easContract: getAddress(decoded.easContract),
				indexContract: getAddress(decoded.indexContract),
				schemaUid: decoded.schemaUid,
				transferLimitAmount: decoded.transferLimitAmount
			}
		};
		case "OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: {
				easContract: getAddress(decoded.easContract),
				indexContract: getAddress(decoded.indexContract),
				schemaUid: decoded.schemaUid,
				maxAmount: decoded.maxAmount,
				resetPeriodSeconds: decoded.resetPeriodSeconds
			}
		};
		case "AGENT_OKRW_TRANSFER_LIMIT_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: {}
		};
		case "LOGICAL_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: {
				quantifier: decoded.quantifier,
				children: decoded.children.map(fromDecoded)
			}
		};
		case "FOR_EACH_POLICY": return {
			kind: "decoded",
			templateId: decoded.templateId,
			selector,
			value: {
				quantifier: decoded.quantifier,
				subject: decoded.subject,
				child: fromDecoded(decoded.child)
			}
		};
	}
};
const encodeOpaque = (value) => {
	if (!isHex(value.policy) || value.policy.length % 2 !== 0) throw new PolicyCodecError("opaque policy must be complete hex bytes");
	return {
		templateId: value.templateId,
		selector: normalizeSelector(value.selector),
		policy: value.policy
	};
};
const maxStructuralDepth = 4;
const maxUint64 = 2n ** 64n - 1n;
const chainAddressAlias = /^(?:0X[0-9a-fA-F]{40}|[0-9a-fA-F]{40})$/;
const assertUint = (name, value, max) => {
	if (typeof value !== "bigint" || value < 0n || value > max) throw new PolicyCodecError(`${name} must be an unsigned integer no greater than ${max}`);
};
const assertSchemaUid = (schemaUid) => {
	if (!isHex(schemaUid) || size(schemaUid) !== 32) throw new PolicyCodecError("schemaUid must be exactly 32 bytes of hex");
};
const assertUniqueTokens = (what, tokens) => {
	if (tokens.length === 0) throw new PolicyCodecError(`${what} requires at least one token limit`);
	if (new Set(tokens).size !== tokens.length) throw new PolicyCodecError(`${what} has duplicate token entries`);
};
const periodicAssetIdentity = (token) => {
	if (!token.startsWith("0x")) {
		if (chainAddressAlias.test(token)) throw new PolicyCodecError(`periodicVolume ERC-20 address "${token}" must use a lowercase 0x prefix`);
		return token;
	}
	if (!isAddress(token, { strict: false })) throw new PolicyCodecError(`periodicVolume has invalid ERC-20 address "${token}"`);
	return token.toLowerCase();
};
const assertPeriodicTokens = (limits) => {
	if (limits.length === 0) throw new PolicyCodecError("periodicVolume requires at least one token limit");
	const seen = /* @__PURE__ */ new Set();
	for (const limit of limits) {
		const identity = periodicAssetIdentity(limit.token);
		if (seen.has(identity)) throw new PolicyCodecError(`periodicVolume has duplicate token entries for asset ${identity}`);
		seen.add(identity);
	}
};
const structuralHeight = (value) => {
	if (value.kind === "opaque") return 0;
	if (value.templateId === "LOGICAL_POLICY") return 1 + Math.max(0, ...value.value.children.map(structuralHeight));
	if (value.templateId === "FOR_EACH_POLICY") return 1 + structuralHeight(value.value.child);
	return 0;
};
const collectPeriodicInstances = (value, subjectAncestry = [], sourceLocation = []) => {
	if (value.kind === "opaque") return [];
	if (value.templateId === "LOGICAL_POLICY") return value.value.children.flatMap((child, index) => collectPeriodicInstances(child, subjectAncestry, [...sourceLocation, `${value.value.quantifier.toUpperCase()} child #${index + 1}`]));
	if (value.templateId === "FOR_EACH_POLICY") return collectPeriodicInstances(value.value.child, [...subjectAncestry, value.value.subject], [...sourceLocation, `FOR_EACH(${value.value.subject})`]);
	if (value.templateId !== "PERIODIC_VOLUME_POLICY") return [];
	return value.value.limits.map(({ token, resetPeriodSeconds, maxAmount }, index) => ({
		asset: periodicAssetIdentity(token),
		resetPeriodSeconds,
		subjectAncestry,
		maxAmount,
		sourceLocation: [...sourceLocation, `periodic limit #${index + 1}`]
	}));
};
const formatSourceLocation = (sourceLocation) => sourceLocation.join(" → ");
const sameSubjectAncestry = (left, right) => left.length === right.length && left.every((subject, index) => subject === right[index]);
const formatSubjectAncestry = (ancestry) => ancestry.length === 0 ? "direct" : ancestry.join(" → ");
const validatePeriodicComposition = (kind, children) => {
	const index = /* @__PURE__ */ new Map();
	const instances = children.flatMap((child, childIndex) => collectPeriodicInstances(child, [], [`${kind.toUpperCase()} child #${childIndex + 1}`]));
	for (const instance of instances) {
		let byPeriod = index.get(instance.asset);
		if (!byPeriod) {
			byPeriod = /* @__PURE__ */ new Map();
			index.set(instance.asset, byPeriod);
		}
		const state = byPeriod.get(instance.resetPeriodSeconds);
		if (!state) {
			byPeriod.set(instance.resetPeriodSeconds, {
				subjectAncestry: instance.subjectAncestry,
				sourceLocation: instance.sourceLocation,
				maxAmounts: new Map([[instance.maxAmount, instance.sourceLocation]])
			});
			continue;
		}
		if (!sameSubjectAncestry(state.subjectAncestry, instance.subjectAncestry)) throw new PolicyCodecError(`periodic counter ${instance.asset}/${instance.resetPeriodSeconds} is reused under different subject ancestry:\n- ${formatSourceLocation(state.sourceLocation)}: ${formatSubjectAncestry(state.subjectAncestry)}\n- ${formatSourceLocation(instance.sourceLocation)}: ` + formatSubjectAncestry(instance.subjectAncestry));
		const duplicateLocation = state.maxAmounts.get(instance.maxAmount);
		if (duplicateLocation) throw new PolicyCodecError(`periodic instance ${instance.asset}/${instance.resetPeriodSeconds} with maxAmount ${instance.maxAmount} is duplicated:\n- ${formatSourceLocation(duplicateLocation)}\n- ` + formatSourceLocation(instance.sourceLocation));
		state.maxAmounts.set(instance.maxAmount, instance.sourceLocation);
	}
};
const validateComposition = (kind, children) => {
	if (children.length === 0) throw new PolicyCodecError(`${kind} requires at least one child (chain: LogicalPolicyChildrenEmpty)`);
	for (const [index, child] of children.entries()) {
		if (normalizeSelector(child.selector) !== "0x") throw new PolicyCodecError(`${kind} child #${index} carries selector ${child.selector}; selectors belong on the top-level set (chain: ChildSelectorNotEmpty)`);
		if (1 + structuralHeight(child) > maxStructuralDepth) throw new PolicyCodecError(`${kind} would nest a structural policy at depth >= ${maxStructuralDepth} (chain: MaxDepthExceeded)`);
	}
	validatePeriodicComposition(kind, children);
};
const validateEncodable = (value) => {
	normalizeSelector(value.selector);
	switch (value.templateId) {
		case "EAS_POLICY":
			getAddress(value.value.easContract);
			getAddress(value.value.indexContract);
			assertSchemaUid(value.value.schemaUid);
			return;
		case "ALLOW_LIST_POLICY":
		case "DENY_LIST_POLICY":
			assertUint("address list ID", value.value.listId, maxUint64);
			if (!Object.hasOwn(targets, value.value.target)) throw new PolicyCodecError("address list target is invalid");
			return;
		case "DENYLIST_POLICY":
			for (const address of value.value.addresses) getAddress(address);
			return;
		case "VOLUME_POLICY":
			for (const limit of value.value.limits) {
				assertUint("volume minLimit", limit.minLimit, maxUint256);
				assertUint("volume maxLimit", limit.maxLimit, maxUint256);
			}
			return;
		case "PERIODIC_VOLUME_POLICY":
			for (const limit of value.value.limits) {
				assertUint("periodicVolume maxAmount", limit.maxAmount, maxUint256);
				assertUint("periodicVolume resetPeriodSeconds", limit.resetPeriodSeconds, maxUint64);
			}
			return;
		case "OKRW_EAS_TRANSFER_LIMIT_POLICY":
			getAddress(value.value.easContract);
			getAddress(value.value.indexContract);
			assertSchemaUid(value.value.schemaUid);
			assertUint("transferLimitAmount", value.value.transferLimitAmount, maxUint256);
			return;
		case "OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY":
			getAddress(value.value.easContract);
			getAddress(value.value.indexContract);
			assertSchemaUid(value.value.schemaUid);
			assertUint("maxAmount", value.value.maxAmount, maxUint256);
			assertUint("resetPeriodSeconds", value.value.resetPeriodSeconds, maxUint64);
			return;
		case "AGENT_OKRW_TRANSFER_LIMIT_POLICY": return;
		case "LOGICAL_POLICY":
			if (!Object.hasOwn(logicalQuantifiers, value.value.quantifier)) throw new PolicyCodecError(`logical quantifier is invalid: ${String(value.value.quantifier)}`);
			for (const child of value.value.children) if (child.kind === "decoded") validateEncodable(child);
			return;
		case "FOR_EACH_POLICY":
			if (!Object.hasOwn(forEachQuantifiers, value.value.quantifier)) throw new PolicyCodecError(`forEach quantifier is invalid: ${String(value.value.quantifier)}`);
			if (!Object.hasOwn(forEachSubjects, value.value.subject)) throw new PolicyCodecError(`forEach subject is invalid: ${String(value.value.subject)}`);
			if (value.value.child.kind === "decoded") validateEncodable(value.value.child);
	}
};
const encodeDecoded = (value) => {
	const selector = normalizeSelector(value.selector);
	switch (value.templateId) {
		case "EAS_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, value.value)
		};
		case "ALLOW_LIST_POLICY":
		case "DENY_LIST_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, {
				listId: value.value.listId,
				target: targets[value.value.target]
			})
		};
		case "DENYLIST_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, value.value)
		};
		case "VOLUME_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, {
				tokens: value.value.limits.map(({ token }) => token),
				limits: value.value.limits.map(({ minLimit, maxLimit }) => ({
					minLimit,
					maxLimit
				}))
			})
		};
		case "PERIODIC_VOLUME_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, {
				tokens: value.value.limits.map(({ token }) => token),
				limits: value.value.limits.map(({ maxAmount, resetPeriodSeconds }) => ({
					maxAmount,
					resetPeriodSeconds
				}))
			})
		};
		case "OKRW_EAS_TRANSFER_LIMIT_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, value.value)
		};
		case "OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, value.value)
		};
		case "AGENT_OKRW_TRANSFER_LIMIT_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, { reserved: 0n })
		};
		case "LOGICAL_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, {
				quantifier: logicalQuantifiers[value.value.quantifier],
				children: value.value.children.map(encodePolicySet)
			})
		};
		case "FOR_EACH_POLICY": return {
			templateId: value.templateId,
			selector,
			policy: encodePolicy(value.templateId, {
				quantifier: forEachQuantifiers[value.value.quantifier],
				subject: forEachSubjects[value.value.subject],
				child: encodePolicySet(value.value.child)
			})
		};
	}
};
const assertActiveTemplate = (id) => {
	if (!policyTemplateIds.some((active) => active === id)) throw new PolicyCodecError(`${id} is retired and no longer supported by the chain`);
};
const validateAuthoring = (value) => {
	if (value.kind === "opaque") throw new PolicyCodecError("strict authoring does not accept opaque policies");
	assertActiveTemplate(value.templateId);
	switch (value.templateId) {
		case "ALLOW_LIST_POLICY":
		case "DENY_LIST_POLICY":
			if (value.value.listId === 0n) throw new PolicyCodecError("address list ID must be greater than zero");
			if (value.value.target === "Unspecified") throw new PolicyCodecError("address list target must be From, To, or Both");
			return;
		case "VOLUME_POLICY":
			assertUniqueTokens("volume", value.value.limits.map(({ token }) => token));
			for (const limit of value.value.limits) if (limit.minLimit > limit.maxLimit) throw new PolicyCodecError(`volume minLimit must not exceed maxLimit for token ${limit.token}`);
			return;
		case "PERIODIC_VOLUME_POLICY":
			assertPeriodicTokens(value.value.limits);
			for (const limit of value.value.limits) if (limit.resetPeriodSeconds < 1n) throw new PolicyCodecError("periodicVolume resetPeriodSeconds must be >= 1");
			return;
		case "LOGICAL_POLICY":
			if (value.value.quantifier !== "And" && value.value.quantifier !== "Or") throw new PolicyCodecError(`logical quantifier must be And or Or, got ${String(value.value.quantifier)}`);
			for (const child of value.value.children) validateAuthoring(child);
			validateComposition(value.value.quantifier.toLowerCase(), value.value.children);
			return;
		case "FOR_EACH_POLICY":
			if (value.value.quantifier !== "Any" && value.value.quantifier !== "Every") throw new PolicyCodecError(`forEach quantifier must be Any or Every, got ${String(value.value.quantifier)}`);
			if (value.value.subject !== "AgentOwners") throw new PolicyCodecError(`forEach subject must be AgentOwners, got ${String(value.value.subject)}`);
			validateAuthoring(value.value.child);
			validateComposition("forEach", [value.value.child]);
			return;
		case "DENYLIST_POLICY":
		case "OKRW_EAS_TRANSFER_LIMIT_POLICY":
		case "OKRW_EAS_PERIODIC_VOLUME_LIMIT_POLICY":
		case "EAS_POLICY":
		case "AGENT_OKRW_TRANSFER_LIMIT_POLICY": return;
	}
};
function encodePolicySet(value, options) {
	return asCodecError(() => {
		if (value.kind === "opaque") {
			if (options?.strict) validateAuthoring(value);
			return encodeOpaque(value);
		}
		validateEncodable(value);
		if (options?.strict) validateAuthoring(value);
		return encodeDecoded(value);
	});
}
const materializeInput = (input) => {
	if (!isPolicyTemplateId(input.templateId)) throw new PolicyCodecError(`unsupported policy template ${String(input.templateId)}`);
	assertActiveTemplate(input.templateId);
	const selector = normalizeSelector(input.selector);
	switch (input.templateId) {
		case "EAS_POLICY": return {
			kind: "decoded",
			templateId: input.templateId,
			selector,
			value: {
				easContract: getAddress(input.value.easContract),
				indexContract: getAddress(input.value.indexContract),
				schemaUid: input.value.schemaUid
			}
		};
		case "ALLOW_LIST_POLICY":
		case "DENY_LIST_POLICY": return {
			kind: "decoded",
			templateId: input.templateId,
			selector,
			value: {
				listId: input.value.listId,
				target: input.value.target
			}
		};
		case "VOLUME_POLICY": return {
			kind: "decoded",
			templateId: input.templateId,
			selector,
			value: { limits: input.value.limits.map(({ token, minLimit, maxLimit }) => ({
				token,
				minLimit: minLimit ?? 0n,
				maxLimit: maxLimit ?? noMaxLimit
			})) }
		};
		case "PERIODIC_VOLUME_POLICY": return {
			kind: "decoded",
			templateId: input.templateId,
			selector,
			value: { limits: input.value.limits.map((limit) => ({ ...limit })) }
		};
		case "AGENT_OKRW_TRANSFER_LIMIT_POLICY": return {
			kind: "decoded",
			templateId: input.templateId,
			selector,
			value: {}
		};
		case "LOGICAL_POLICY":
			if (input.value.quantifier !== "And" && input.value.quantifier !== "Or") throw new PolicyCodecError(`logical quantifier must be And or Or, got ${String(input.value.quantifier)}`);
			return {
				kind: "decoded",
				templateId: input.templateId,
				selector,
				value: input.value
			};
		case "FOR_EACH_POLICY":
			if (input.value.quantifier !== "Any" && input.value.quantifier !== "Every") throw new PolicyCodecError(`forEach quantifier must be Any or Every, got ${String(input.value.quantifier)}`);
			if (input.value.subject !== "AgentOwners") throw new PolicyCodecError(`forEach subject must be AgentOwners, got ${String(input.value.subject)}`);
			return {
				kind: "decoded",
				templateId: input.templateId,
				selector,
				value: input.value
			};
	}
};
const decode = (raw) => {
	if (!isHex(raw.policy)) throw new PolicyCodecError("policy must be hex");
	return fromDecoded(decodePolicySet({
		...raw,
		selector: normalizeSelector(raw.selector)
	}));
};
function create(input) {
	return asCodecError(() => {
		const value = materializeInput(input);
		validateEncodable(value);
		validateAuthoring(value);
		return value;
	});
}
const PolicySet = {
	create,
	decode,
	encode: encodePolicySet
};
const rawPolicySet = (input) => PolicySet.encode(PolicySet.create(input));
/**
* Wire-ready policy authoring shortcuts.
*
* Each method is a convenience composition of `PolicySet.create` and
* `PolicySet.encode`. Use the `PolicySet` operations directly when a caller
* needs to inspect or edit the semantic tree before encoding it.
*/
const policy = {
	allowList(options) {
		return rawPolicySet({
			templateId: "ALLOW_LIST_POLICY",
			selector: options.selector,
			value: {
				listId: options.listId,
				target: options.target
			}
		});
	},
	denyList(options) {
		return rawPolicySet({
			templateId: "DENY_LIST_POLICY",
			selector: options.selector,
			value: {
				listId: options.listId,
				target: options.target
			}
		});
	},
	volume(options) {
		return rawPolicySet({
			templateId: "VOLUME_POLICY",
			selector: options.selector,
			value: { limits: options.limits }
		});
	},
	periodicVolume(options) {
		return rawPolicySet({
			templateId: "PERIODIC_VOLUME_POLICY",
			selector: options.selector,
			value: { limits: options.limits }
		});
	},
	eas(options) {
		return rawPolicySet({
			templateId: "EAS_POLICY",
			selector: options.selector,
			value: options
		});
	},
	agentOkrwTransferLimit(options = {}) {
		return rawPolicySet({
			templateId: "AGENT_OKRW_TRANSFER_LIMIT_POLICY",
			selector: options.selector,
			value: {}
		});
	},
	and(...args) {
		const { children, options } = splitStructuralArgs(args);
		return rawPolicySet({
			templateId: "LOGICAL_POLICY",
			selector: options?.selector,
			value: {
				quantifier: "And",
				children: children.map(PolicySet.decode)
			}
		});
	},
	or(...args) {
		const { children, options } = splitStructuralArgs(args);
		return rawPolicySet({
			templateId: "LOGICAL_POLICY",
			selector: options?.selector,
			value: {
				quantifier: "Or",
				children: children.map(PolicySet.decode)
			}
		});
	},
	forEach(options) {
		return rawPolicySet({
			templateId: "FOR_EACH_POLICY",
			selector: options.selector,
			value: {
				quantifier: options.quantifier,
				subject: options.subject,
				child: PolicySet.decode(options.child)
			}
		});
	}
};
const splitStructuralArgs = (args) => {
	if (Array.isArray(args[0])) return {
		children: args[0],
		options: args[1]
	};
	return {
		children: args,
		options: void 0
	};
};
//#endregion
//#region src/selectors/errors.ts
var errors_exports = /* @__PURE__ */ __exportAll({
	identify: () => identify,
	selector: () => selector
});
const identifications = errors.map((abiItem) => ({
	selector: toFunctionSelector(formatAbiItem(abiItem)),
	errorName: abiItem.name,
	abiItem
}));
const bySelector = new Map(identifications.map((item) => [item.selector, item]));
const byName = new Map(identifications.map((item) => [item.errorName, item.selector]));
/** Identify a selector (or complete revert bytes) without decoding its arguments. */
function identify(data) {
	if (!isHex(data, { strict: true }) || data.length < 10 || data.length % 2 !== 0) return null;
	const item = bySelector.get(data.slice(0, 10).toLowerCase());
	return item ? { ...item } : null;
}
/** Resolve a current precompile or Solidity error name to its four-byte selector. */
function selector(errorName) {
	const value = byName.get(errorName);
	if (!value) throw new TypeError(`Unknown precompile error name: ${String(errorName)}`);
	return value;
}
//#endregion
//#region src/selectors.ts
var selectors_exports = /* @__PURE__ */ __exportAll({
	agent: () => agent,
	eas: () => eas,
	errors: () => errors_exports,
	okrw: () => okrw,
	pcl: () => pcl,
	privacy: () => privacy
});
const agent = {
	getAgentIds: "0xcc3f0164",
	getParams: "0x5e615a6b"
};
const eas = { getParams: "0x5e615a6b" };
const okrw = {
	getParams: "0x5e615a6b",
	mint: "0x40c10f19"
};
const pcl = {
	_policies: "0x1e4ae7ff",
	addressList: "0x39d26bc5",
	addressListMembers: "0xcaa32da8",
	addressLists: "0xfe0910bd",
	changeAddressListAdmin: "0x163a1737",
	changeContractPolicies: "0x0c421978",
	contractPeriodicList: "0xc8d5a6c3",
	contractPeriodicVolume: "0x01f56956",
	contractPolicies: "0xd24d98d8",
	createAddressList: "0x22c481db",
	deployPclProxy: "0x7a409ccd",
	getParams: "0x5e615a6b",
	globalPeriodicList: "0x10fb33a0",
	globalPeriodicVolume: "0x36a00f37",
	globalPolicies: "0x9af4d161",
	isAddressListed: "0x25d50876",
	pclProxy: "0x777b5e8f",
	policyAdmin: "0x58e51896",
	policyTemplate: "0x9f35259d",
	postCall: "0xe4fd3acd",
	preCall: "0x43d1bbb2",
	registerPolicyTemplate: "0xb5b64af3",
	removeContractPolicies: "0x2e617f3c",
	removeGlobalPolicies: "0xd7efe972",
	removePolicyTemplate: "0xed452bb9",
	setAddressListStatus: "0x6cd02955",
	setGlobalPolicies: "0x6a35e3b0",
	updateAddressList: "0xf3f5ec5a"
};
const privacy = {
	assetByDenom: "0x9b02f026",
	assetByID: "0x67ad4f20",
	auditConfiguration: "0x468f6aa2",
	auditKey: "0xf6eec948",
	auditKeySchedule: "0x67a3d082",
	batchTransfer: "0x39be95b0",
	batchTransferWithAuthorization: "0xf87eff5b",
	checkNullifier: "0xa34f47d3",
	checkNullifiers: "0x7a26c4eb",
	circuitConfig: "0xb92a08b3",
	commitmentInfo: "0xfa3f7e8c",
	commitmentPathsAtRoot: "0x967897df",
	deposit: "0x27d9a888",
	disclosureConfig: "0xb9c517ca",
	merklePath: "0xa9ba770f",
	privacyScan: "0x07d17818",
	reserve: "0xae999ece",
	singleProofBatchTransfer: "0x501d794b",
	singleProofBatchTransferWithAuthorization: "0x679b6bbc",
	transfer: "0xa40767e4",
	transferWithAuthorization: "0x2d245e70",
	treeState: "0xb0cc6a60",
	withdraw: "0x89b35e86",
	withdrawWithAuthorization: "0x849c3c6b"
};
//#endregion
export { abis_exports as Abis, addresses_exports as Addresses, IdentityRegistryNotConfiguredError, pcl_exports as Pcl, PclProxyDeployedEventNotFoundError, PclViolation, PolicyCodecError, PolicySet, RegisteredEventNotFoundError, ReputationRegistryNotConfiguredError, selectors_exports as Selectors, agentReadActions, deployPclProxy, easReadActions, forEachQuantifiers, forEachSubjects, identityReadActions, identityRegistryAbi, identityWriteActions, isPclProxy, isPclProxyKind, isPolicyTemplateId, logicalQuantifiers, marooPublicActions, marooTestnet, marooWalletActions, noMaxLimit, okrwReadActions, okrwWriteActions, pclProxyKinds, pclReadActions, pclWriteActions, policy, policyTemplateIds, reputationReadActions, reputationRegistryAbi, reputationWriteActions, resolveIdentityRegistry, resolveReputationRegistry, selectorAll, simulatePclProxy };
