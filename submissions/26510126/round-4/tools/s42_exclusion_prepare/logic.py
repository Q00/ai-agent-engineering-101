from pathlib import Path
def run(args,kit):
 p=Path('test_s42_exclusion.txt' if kit.testing else 'test_handler_choice_logic.py')
 if kit.testing:p.write_text("  t=str(args.get('text','')); X=re.findall('x',t)\n  excluded = re.findall('x',t)\n")
 s=p.read_text(); anchor="t=str(args.get('text','')); X="; assert anchor in s;s=s.replace(anchor,"t=str(args.get('text','')); original_t=t; X=",1)
 # Keep the original text for parsing conditions; matching retains its filtered text.
 a=s.index('  excluded'); b=s.index('  if buy:',a); seg=s[a:b]; seg=seg.replace("re.findall(r'([ABC])\\s*등급\\s*(?:제외|말고|빼고|아닌|아니)',t,re.I)","re.findall(r'([ABC])\\s*등급\\s*(?:제외|말고|빼고|아닌|아니)',original_t,re.I)")
 # Explicitly collect exclusions regardless of formatting of the prior pattern.
 seg="  extra_excluded=re.findall(r'([ABC])\\s*등급\\s*(?:제외|말고|빼고|아닌|아니)',original_t,re.I)\n"+seg
 marker='  def meets(u):'; assert marker in seg;seg=seg.replace(marker,"  excluded += extra_excluded\n"+marker,1);s=s[:a]+seg+s[b:];compile(s,str(p),'exec');p.write_text(s);return {'ok':True,'file':str(p)}