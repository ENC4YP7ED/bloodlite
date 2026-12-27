// Compare the raw exported WebAssembly ABI with the same oracle as the native CLIs.
const fs=require("node:fs"), crypto=require("node:crypto");
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const mod=new WebAssembly.Module(fs.readFileSync(process.argv[2]||"core.wasm"));
if(WebAssembly.Module.imports(mod).length) throw Error("non-standalone engine");
function execute(step,image) {
  const x=new WebAssembly.Instance(mod).exports;
  x.__wasm_call_ctors?.();
  const sql=Buffer.from(step.sql,'utf8'), bytes=image||Buffer.alloc(0);
  const flags=step.flags, opts=['-list','-csv','-json','-quote','-tabs'];
  const mode=Math.max(0,opts.findIndex(v=>flags.includes(v)));
  const settings=[mode,+(flags.lastIndexOf('-header')>flags.lastIndexOf('-noheader')),step.stdin?0:flags.length+2,+flags.includes('-bail'),+flags.includes('-readonly')];
  const alloc=n=>x.blood_alloc(Math.max(n,1),16)>>>0;
  const max=8*1024*1024, source=alloc(sql.length),data=alloc(bytes.length),out=alloc(max),err=alloc(max),dest=alloc(max),st=alloc(64);
  const read=(p,n)=>Buffer.from(x.memory.buffer,p,n);
  read(st,64).fill(0);
  sql.copy(read(source,sql.length));bytes.copy(read(data,bytes.length));
  settings.forEach((v,i)=>read(st,64).writeBigInt64LE(BigInt(v),24+i*8));
  const info=alloc(8);
  read(info,8).fill(0);
  let code=Number(x.bl_run_batch_info(source,sql.length,data,bytes.length,out,max,err,max,dest,max,st,0n,
    0,0,0,0,0,0,step.database===':memory:'?1n:0n,0,0,0,0,info));
  const opened=read(info,8).readBigInt64LE()!==0n;
  if(x.blood_last_trap_code?.()) throw Error("Blood trap");
  const count=i=>Number(read(st,64).readBigInt64LE(i*8));
  const next=count(2)?Buffer.from(read(dest,count(2))):image;
  return {code,opened,stdout:hash(read(out,count(0))),stderr:hash(read(err,count(1))),image:next};
}
const suite=JSON.parse(fs.readFileSync(process.argv[3]||"reference.json","utf8"));
let passed=0,steps=0;
for(const c of suite) {
  let ok=true, image=null;
  for(const s of c.steps) {
    steps++;
    const mem=s.database===':memory:';
    const actual=execute(s,mem?null:image);
    if(!mem) image=actual.image ?? (actual.opened ? Buffer.alloc(0) : image);
    actual.db=image===null?null:hash(image);
    for(const k of ['code','stdout','stderr','db']) {
      if(actual[k]!==s[k]) {console.log('FAIL',c.name,k);ok=false;}
    }
  }
  if(ok) passed++;
}
console.log(passed+'/'+suite.length+' cases across '+steps+' steps');
if(passed!==suite.length)process.exitCode=1;