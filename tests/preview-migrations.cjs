const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),zlib=require('node:zlib'),{spawnSync}=require('node:child_process')
const suite=JSON.parse(zlib.inflateSync(Buffer.from(fs.readFileSync(path.join(__dirname,'preview-migrations.b64'),'utf8'),'base64')).toString())
if(process.argv.length!==3)throw new Error('Supply the BloodLite executable to check')
const exe=fs.realpathSync(process.argv[2])
const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'bloodlite-check-'))
let histories=0,passed=0,total=0,cross=0,errors=0
for(const [i,[name,steps]] of suite.entries()){
 let ok=true
 const db=path.join(dir,"case"+i+".db")
 for(const [j,[sql,out,err,code,oracle,linux,flags,useInput]] of steps.entries()){
   const stdin=flags?useInput:sql.length>29000
   const hash=x=>crypto.createHash('sha256').update(x).digest('hex')
   const c=spawnSync(exe,[...(flags||[]),db,...(stdin?[]:[sql])],{windowsHide:true,timeout:60000,input:stdin?Buffer.from(flags?sql:sql+"\n"):undefined})
   if(c.error)throw c.error
   const h=fs.existsSync(db)?crypto.createHash('sha256').update(fs.readFileSync(db)).digest('hex'):null
   const streams=(flags?hash(c.stdout):c.stdout.toString('hex'))===out&&(flags?hash(c.stderr):c.stderr.toString('hex'))===err&&c.status===code
   if(!streams)errors++
   if(h===linux&&streams)cross++
   else console.log('divergent',name,j,c.status,c.stdout.length,c.stderr.toString().slice(0,62))
   total++
   if(h===oracle&&streams)passed++
   else ok=false
 }
 if(ok){histories++;if(fs.existsSync(db))fs.unlinkSync(db)}
}
const res={histories,passed,total,cross,errors}
console.log(res)
if(!fs.readdirSync(dir).length)fs.rmdirSync(dir)
else console.log('Inspect retained cases at',dir)
if(total!==1360||cross!==1360||histories!==272||passed!==1360||errors!==0)process.exit(1)
