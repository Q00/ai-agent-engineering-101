//#region .generated/abi/precompiles/agent/IAgent.d.ts
declare const iAgentAbi: readonly [{
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "reason";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "ABISetupFailed";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "expected";
    readonly internalType: "uint256";
    readonly type: "uint256";
  }, {
    readonly name: "actual";
    readonly internalType: "uint256";
    readonly type: "uint256";
  }];
  readonly name: "ChainIdMismatch";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "eventKind";
    readonly internalType: "string";
    readonly type: "string";
  }, {
    readonly name: "reason";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "EventEmitFailed";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "FeeCapTooHigh";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "FloorDataGasTooLow";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "GasLimitExceeded";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "GasPriceTooLow";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "InsufficientFee";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "IntrinsicGasTooLow";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "bad";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "InvalidAddress";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "amount";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "InvalidAmount";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "height";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "InvalidHeight";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "expected";
    readonly internalType: "uint256";
    readonly type: "uint256";
  }, {
    readonly name: "got";
    readonly internalType: "uint256";
    readonly type: "uint256";
  }];
  readonly name: "InvalidNumberOfArgs";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "method";
    readonly internalType: "string";
    readonly type: "string";
  }, {
    readonly name: "index";
    readonly internalType: "uint256";
    readonly type: "uint256";
  }, {
    readonly name: "value";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "InvalidPageRequest";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "pubkey";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "InvalidPubkey";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "got";
    readonly internalType: "uint256";
    readonly type: "uint256";
  }, {
    readonly name: "expected";
    readonly internalType: "uint256";
    readonly type: "uint256";
  }];
  readonly name: "InvalidPubkeySize";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "InvalidSender";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "msgMethod";
    readonly internalType: "string";
    readonly type: "string";
  }, {
    readonly name: "reason";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "MsgServerFailed";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "NonceGap";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "NonceTooLow";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "queryMethod";
    readonly internalType: "string";
    readonly type: "string";
  }, {
    readonly name: "reason";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "QueryFailed";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "msgSender";
    readonly internalType: "address";
    readonly type: "address";
  }, {
    readonly name: "requester";
    readonly internalType: "address";
    readonly type: "address";
  }];
  readonly name: "RequesterIsNotMsgSender";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "SDKInsufficientFunds";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "SDKInvalidAddress";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "SDKInvalidCoins";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "SDKInvalidRequest";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "SDKInvalidType";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "SDKNotFound";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "SDKUnauthorized";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "TipAboveFeeCap";
}, {
  readonly type: "error";
  readonly inputs: readonly [];
  readonly name: "TipTooHigh";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "methodName";
    readonly internalType: "string";
    readonly type: "string";
  }];
  readonly name: "UnknownMethod";
}, {
  readonly type: "error";
  readonly inputs: readonly [{
    readonly name: "codespace";
    readonly internalType: "string";
    readonly type: "string";
  }, {
    readonly name: "code";
    readonly internalType: "uint32";
    readonly type: "uint32";
  }];
  readonly name: "UnmappedCosmosError";
}, {
  readonly type: "function";
  readonly inputs: readonly [{
    readonly name: "wallet";
    readonly internalType: "address";
    readonly type: "address";
  }, {
    readonly name: "pageRequest";
    readonly internalType: "struct PageRequest";
    readonly type: "tuple";
    readonly components: readonly [{
      readonly name: "key";
      readonly internalType: "bytes";
      readonly type: "bytes";
    }, {
      readonly name: "offset";
      readonly internalType: "uint64";
      readonly type: "uint64";
    }, {
      readonly name: "limit";
      readonly internalType: "uint64";
      readonly type: "uint64";
    }, {
      readonly name: "countTotal";
      readonly internalType: "bool";
      readonly type: "bool";
    }, {
      readonly name: "reverse";
      readonly internalType: "bool";
      readonly type: "bool";
    }];
  }];
  readonly name: "getAgentIds";
  readonly outputs: readonly [{
    readonly name: "agentIds";
    readonly internalType: "uint256[]";
    readonly type: "uint256[]";
  }, {
    readonly name: "pageResponse";
    readonly internalType: "struct PageResponse";
    readonly type: "tuple";
    readonly components: readonly [{
      readonly name: "nextKey";
      readonly internalType: "bytes";
      readonly type: "bytes";
    }, {
      readonly name: "total";
      readonly internalType: "uint64";
      readonly type: "uint64";
    }];
  }];
  readonly stateMutability: "view";
}, {
  readonly type: "function";
  readonly inputs: readonly [];
  readonly name: "getParams";
  readonly outputs: readonly [{
    readonly name: "";
    readonly internalType: "struct IAgent.Params";
    readonly type: "tuple";
    readonly components: readonly [{
      readonly name: "identityRegistry";
      readonly internalType: "address";
      readonly type: "address";
    }, {
      readonly name: "reputationRegistry";
      readonly internalType: "address";
      readonly type: "address";
    }];
  }];
  readonly stateMutability: "view";
}];
declare const iAgentAddress: "0x100000000000000000000000000000000000000A";
declare const iAgentConfig: {
  readonly address: "0x100000000000000000000000000000000000000A";
  readonly abi: readonly [{
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "reason";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "ABISetupFailed";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "expected";
      readonly internalType: "uint256";
      readonly type: "uint256";
    }, {
      readonly name: "actual";
      readonly internalType: "uint256";
      readonly type: "uint256";
    }];
    readonly name: "ChainIdMismatch";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "eventKind";
      readonly internalType: "string";
      readonly type: "string";
    }, {
      readonly name: "reason";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "EventEmitFailed";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "FeeCapTooHigh";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "FloorDataGasTooLow";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "GasLimitExceeded";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "GasPriceTooLow";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "InsufficientFee";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "IntrinsicGasTooLow";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "bad";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "InvalidAddress";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "amount";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "InvalidAmount";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "height";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "InvalidHeight";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "expected";
      readonly internalType: "uint256";
      readonly type: "uint256";
    }, {
      readonly name: "got";
      readonly internalType: "uint256";
      readonly type: "uint256";
    }];
    readonly name: "InvalidNumberOfArgs";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "method";
      readonly internalType: "string";
      readonly type: "string";
    }, {
      readonly name: "index";
      readonly internalType: "uint256";
      readonly type: "uint256";
    }, {
      readonly name: "value";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "InvalidPageRequest";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "pubkey";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "InvalidPubkey";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "got";
      readonly internalType: "uint256";
      readonly type: "uint256";
    }, {
      readonly name: "expected";
      readonly internalType: "uint256";
      readonly type: "uint256";
    }];
    readonly name: "InvalidPubkeySize";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "InvalidSender";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "msgMethod";
      readonly internalType: "string";
      readonly type: "string";
    }, {
      readonly name: "reason";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "MsgServerFailed";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "NonceGap";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "NonceTooLow";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "queryMethod";
      readonly internalType: "string";
      readonly type: "string";
    }, {
      readonly name: "reason";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "QueryFailed";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "msgSender";
      readonly internalType: "address";
      readonly type: "address";
    }, {
      readonly name: "requester";
      readonly internalType: "address";
      readonly type: "address";
    }];
    readonly name: "RequesterIsNotMsgSender";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "SDKInsufficientFunds";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "SDKInvalidAddress";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "SDKInvalidCoins";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "SDKInvalidRequest";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "SDKInvalidType";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "SDKNotFound";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "SDKUnauthorized";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "TipAboveFeeCap";
  }, {
    readonly type: "error";
    readonly inputs: readonly [];
    readonly name: "TipTooHigh";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "methodName";
      readonly internalType: "string";
      readonly type: "string";
    }];
    readonly name: "UnknownMethod";
  }, {
    readonly type: "error";
    readonly inputs: readonly [{
      readonly name: "codespace";
      readonly internalType: "string";
      readonly type: "string";
    }, {
      readonly name: "code";
      readonly internalType: "uint32";
      readonly type: "uint32";
    }];
    readonly name: "UnmappedCosmosError";
  }, {
    readonly type: "function";
    readonly inputs: readonly [{
      readonly name: "wallet";
      readonly internalType: "address";
      readonly type: "address";
    }, {
      readonly name: "pageRequest";
      readonly internalType: "struct PageRequest";
      readonly type: "tuple";
      readonly components: readonly [{
        readonly name: "key";
        readonly internalType: "bytes";
        readonly type: "bytes";
      }, {
        readonly name: "offset";
        readonly internalType: "uint64";
        readonly type: "uint64";
      }, {
        readonly name: "limit";
        readonly internalType: "uint64";
        readonly type: "uint64";
      }, {
        readonly name: "countTotal";
        readonly internalType: "bool";
        readonly type: "bool";
      }, {
        readonly name: "reverse";
        readonly internalType: "bool";
        readonly type: "bool";
      }];
    }];
    readonly name: "getAgentIds";
    readonly outputs: readonly [{
      readonly name: "agentIds";
      readonly internalType: "uint256[]";
      readonly type: "uint256[]";
    }, {
      readonly name: "pageResponse";
      readonly internalType: "struct PageResponse";
      readonly type: "tuple";
      readonly components: readonly [{
        readonly name: "nextKey";
        readonly internalType: "bytes";
        readonly type: "bytes";
      }, {
        readonly name: "total";
        readonly internalType: "uint64";
        readonly type: "uint64";
      }];
    }];
    readonly stateMutability: "view";
  }, {
    readonly type: "function";
    readonly inputs: readonly [];
    readonly name: "getParams";
    readonly outputs: readonly [{
      readonly name: "";
      readonly internalType: "struct IAgent.Params";
      readonly type: "tuple";
      readonly components: readonly [{
        readonly name: "identityRegistry";
        readonly internalType: "address";
        readonly type: "address";
      }, {
        readonly name: "reputationRegistry";
        readonly internalType: "address";
        readonly type: "address";
      }];
    }];
    readonly stateMutability: "view";
  }];
};
//#endregion
export { iAgentAbi, iAgentAddress, iAgentConfig };