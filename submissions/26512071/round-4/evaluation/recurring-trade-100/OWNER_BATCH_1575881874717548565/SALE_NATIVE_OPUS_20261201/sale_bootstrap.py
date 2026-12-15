"""Parent-only bootstrap composition. No standalone actor, business/source rewrite or price policy.
Install AFTER scope runtime checks/wrappers, before original SDK cmd_run.
cmd_run serves the unchanged HOLD factory first; only its later authenticated miniapp context can admit a phase.
"""
from pathlib import Path
from contextlib import contextmanager
import sale_service as ss

class Composition:
    def __init__(self,kit,miniapp,hold,root,state_dir,mode,authority_key,clock=None,shop='kimchyoungman'):
        self.kit,self.miniapp,self.hold=kit,miniapp,hold
        self.root,self.state_dir=Path(root).resolve(),Path(state_dir).resolve()
        self.mode,self.key,self.shop=mode,authority_key,shop
        self.clock=clock or ss.time.time
        if mode=='production' and (self.root!=ss.sn.ROOT.resolve() or self.state_dir!=ss.STATE_DIR.resolve()):
            raise ss.sn.Refuse('production_root_or_shared_state_override')
        if mode not in ('production','fixture') or (mode=='fixture' and self.root==ss.sn.ROOT.resolve()):
            raise ss.sn.Refuse('fixture_root_forbidden')
        if not isinstance(authority_key,bytes) or len(authority_key)<32:
            raise ss.sn.Refuse('parent_authority_key_missing')
        self.runtime=None;self.surface=None;self.ref={};self.problems=['late_context_not_created']

    def __enter__(self):
        h,k=self.hold,self.kit
        if not h.bootstrap_intact(self.root):raise ss.sn.Refuse('real_hold_install_required')
        record=h._INSTALL
        self.sdk_box=record['refs']['__init__'][0]
        self.sdk_signer=record['refs']['do'][0]
        if self.sdk_box not in k.Toolbox.__mro__ or self.sdk_signer not in k.Signer.__mro__:
            raise ss.sn.Refuse('final_sdk_mro_mismatch')
        self.signer_alias,self.serve,self.factory=k.Signer,k.serve,self.miniapp.app
        self.app_pointer=k.agent_app
        k.serve=self._serve
        self.miniapp.app=self._miniapp
        return self

    def _serve(self,app,port,*args,**kwargs):
        code=getattr(app,'__code__',None)
        from_hold=(code is not None and Path(code.co_filename).resolve()==Path(self.hold.__file__).resolve()
                   and getattr(app,'original_app',None) is not None)
        if from_hold:
            if self.surface is not None:raise ss.sn.Refuse('duplicate_public_surface')
            self.surface=app
            async def late(scope,receive,send):
                rt=self.runtime
                target=ss.wrap_created_app(app,rt) if rt is not None else app
                return await target(scope,receive,send)
            return self.serve(late,port,*args,**kwargs)
        return self.serve(app,port,*args,**kwargs)

    def _miniapp(self,root,mind,box,*args,**kwargs):
        if Path(root).resolve()!=self.root or self.surface is None or self.runtime is not None:
            raise ss.sn.Refuse('bootstrap_context_mismatch')
        if self.sdk_box not in type(box).__mro__ or not self.hold.install_ready(self.root):
            raise ss.sn.Refuse('bootstrap_box_not_installed_sdk')
        signer=box.ctx.get('signer')
        if self.hold.resolve_sdk_signer(signer) is not self.sdk_signer:
            raise ss.sn.Refuse('bootstrap_signer_not_final_instance')
        # ScopeSigner.__new__ may return another reviewed SDK-derived class. Adapt
        # that ACTUAL instance after construction; never replace the pinned SDK do,
        # re-run its constructor, or reset financial/capability state.
        if signer.caps or any(hasattr(signer,n)for n in ('_lock','_scopes','obligations','refusals','open_scope','close_scope','_refuse')):
            raise ss.sn.Refuse('existing_signer_state_requires_review')
        original_type=type(signer)
        instance_grant=signer.__dict__.get('grant')
        if instance_grant is not None:
            # The real scope gate attaches a per-instance grant closure. Preserve
            # that exact delegate and its restrictions inside the sale guard,
            # rather than bypassing it or letting it shadow permit attachment.
            class PreservingGrant(original_type):
                def grant(self,*args,**kwargs):return instance_grant(*args,**kwargs)
            original_type=PreservingGrant
        guarded=ss.service_signer_class(original_type,self.sdk_signer,self.ref)
        signer.__class__=guarded
        import threading
        signer._lock,signer._scopes,signer.obligations,signer.refusals=threading.Lock(),{},[],[]
        if instance_grant is not None:del signer.__dict__['grant']
        self.runtime=ss.SaleRuntime(box,self.sdk_box,self.root,self.state_dir,self.mode,
          clock=self.clock,shop=self.shop,authority_key=self.key,hold_ext=self.hold)
        self.ref['rt']=self.runtime
        # Natural-language turns use the agent's OWN official operating model (mind.model; llm.base='market').
        self.runtime.model=getattr(mind,'model',None)
        self.problems=self.runtime.load()  # Missing/invalid authority stays HOLD; no flag manufactures acceptance.
        return self.factory(root,mind,box,*args,**kwargs)

    def __exit__(self,*exc):
        if self.runtime is not None:self.runtime.close('bootstrap_exit')
        self.kit.Signer,self.kit.serve,self.miniapp.app=self.signer_alias,self.serve,self.factory
        if self.kit.agent_app is not self.app_pointer:raise ss.sn.Refuse('pinned_factory_changed')

@contextmanager
def after_scope(scope_launch,builder):
    """Chain the actual install_hook(after=args_callback), not an invented callback(kit) ABI."""
    original=scope_launch.install_hook
    def install(kit,gate,marker,acceptance,after=None):
        cmd=kit.cmd_run
        def ready(args):
            with builder(kit,args):
                return (after or cmd)(args)
        return original(kit,gate,marker,acceptance,after=ready)
    scope_launch.install_hook=install
    try:yield
    finally:scope_launch.install_hook=original


def start_parent(args,activation,key):
    """Parent CLI -> unchanged HOLD/decision/scope launch, with the tested final-scope seam.
    No actor is stopped, tunnel changed, approval minted, or financial state repaired here.
    Parent must first install/review the candidate HMC and independently replace the owned old actor.
    """
    import sys,socket
    if Path(args.state_dir).resolve()!=ss.STATE_DIR.resolve():
        return 4,['production_shared_state_override']
    import hold_maintenance as hold
    required=('bootstrap_intact','register_phase','original_sdk_do','resolve_sdk_signer')
    if any(not callable(getattr(hold,n,None))for n in required):
        return 4,['root_hold_phase_api_not_deployed']
    files={name:getattr(args,name,None)for name in ('maintenance_approval','route_approval','scope_approval')}
    missing=[name+'_absent'for name,path in files.items()if not path or not Path(path).is_file()]
    if missing:return 4,missing
    bound=activation.get('bind') if isinstance(activation,dict) else None
    if not isinstance(bound,dict):return 4,['authority_bind']
    expected=dict(bound,root=str(ss.sn.ROOT.resolve()),source_closure=ss.source_closure_sha())
    # Wallet/URL/market are still checked against the constructed SDK context by
    # SaleRuntime.load; this early check validates MAC + immutable code/root only.
    issues=ss.validate_activation(activation,'production',ss.time.time())+ss.verify_authority(activation,key,expected)
    if issues:return 4,issues
    if activation.get('bind',{}).get('root')!=str(ss.sn.ROOT.resolve()):
        return 4,['activation_root_mismatch']
    # The original SDK waits for ANY listener; never mistake the old actor's card
    # for a successful new bind or launch an overlapping actor on those fixed ports.
    for port in (18840,18940):
        with socket.socket()as probe:
            probe.settimeout(.25)
            if probe.connect_ex(('127.0.0.1',port))==0:
                return 4,['existing_actor_listener_requires_parent_replacement']
    import parentbootstrap_helper as parent,decision_transport_launch as transport
    issues=transport.route_problems(Path(files['route_approval']))
    if issues:return 4,issues
    result=parent.bootstrap_hold(ss.sn.ROOT,Path(files['maintenance_approval']))
    if result.get('installed')is not True:return 4,['hold_bootstrap_rejected']
    stage=ss.HERE.parent.parent/'SCOPE_EXPANSION_1575830041672032368'
    sys.path.insert(0,str(stage))
    import scope_launch_candidate as scope,miniapp
    def builder(kit,command_args):
        if Path(command_args.dir).resolve()!=ss.sn.ROOT.resolve() or not command_args.app:
            raise ss.sn.Refuse('parent_command_root_or_miniapp_mismatch')
        return Composition(kit,miniapp,hold,ss.sn.ROOT,ss.STATE_DIR,'production',key)
    ss.STATE_DIR.mkdir(parents=True,exist_ok=True)
    ss._wj(ss.STATE_DIR/'SALE_SERVICE_ACTIVATION.json',activation)
    with after_scope(scope,builder):
        transport.run(Path(files['route_approval']),Path(files['scope_approval']))
    return 0,[]

