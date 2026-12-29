// Independent browser/Node reader. Keep timestamps exact through the entire parse.
const encode=s=>new TextEncoder().encode(s)
const sorted=o=>JSON.stringify(o,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)
  ?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)+"\n"
async function sha(bytes){
  const h=await crypto.subtle.digest("SHA-256",bytes)
  return Array.from(new Uint8Array(h),b=>b.toString(16).padStart(2,"0")).join("")
}
function insist(ok,message){if(!ok)throw Error(message)}
async function parseHistory(bytes,pin,mode="file"){
  insist(bytes.length<=262144,"超过 256 KiB / size limit")
  insist(bytes.every(b=>b<128),"仅限 ASCII / encoding")
  const text=new TextDecoder().decode(bytes)
  const lines=text.split("\n")
  insist(lines.shift()==="RN1-HISTORY" && lines.pop()==="","头部错误或文件截断 / incomplete")
  const seal=lines.pop()
  insist(lines.length>=1&&lines.length<=2048,"行数越界 / record count")
  const body=await sha(encode(lines.join("\n")+"\n"))
  insist(seal==="END "+body,"封档摘要不符 / seal")
  const file=await sha(bytes)
  insist(mode==="file"||mode==="body","digest type")
  if(mode==="file")insist(file===pin,"整档摘要不符 / file digest")
  else insist(body===pin,"数据行摘要不符 / body digest")
  const rows=[],seq=[0,0,0],last=[-1n,-1n,-1n]
  let frontier=0n,outside_budget=0
  for(const line of lines){
    const check=(ok,msg)=>insist(ok,"行 "+(rows.length+2)+" · "+msg)
    check(line.length<128 && !line.includes("\r"),"行格式错误 / record")
    const parts=/^RN1 lab ([12]) ([1-9]\d*) (0|[1-9]\d*) (0|[1-9]\d*) (0|-?[1-9]\d*)$/.exec(line)
    check(parts,"来源、种类或数字格式 / source or type")
    const kind=Number(parts[1]),temp=kind===1
    const [s,t,v,x]=parts.slice(2).map(BigInt)
    check(s===BigInt(++seq[kind]),"序列缺失或重复 / sequence")
    check(t>last[kind] && v>=t && v>=frontier && v<2n**63n,"时钟矛盾 / clock")
    check(x>=(temp?-273150n:0n)&&x<=100000n,"数值越界 / range")
    last[kind]=t;frontier=v
    const late=v-t>=8000000n,abs=x<0n?-x:x
    if(late)outside_budget++
    rows.push({line:rows.length+2,kind,field:temp?"temperature":"humidity",seq:Number(s),
      capture_ns:String(t),source_visible_ns:String(v),age_ns:String(v-t),outside_budget:late,
      raw_value:Number(x),raw_unit:temp?"mC":"m%RH",unit:temp?"Cel":"%RH",
      value:(x<0n?"-":"")+String(abs/1000n)+"."+String(abs%1000n).padStart(3,"0"),
      received_ns:null,predictor_available_ns:null,processed_ns:null})
  }
  return {schema:"kinet.rn1-history/1",profile:"sdk-observation-v1-preview.1",source:"lab",
    clock:"sim_ns",file_sha256:file,body_sha256:body,exclusive_budget_ns:"8000000",
    outside_budget,delivery_unknown:rows.length,causal_features:0,rows}
}
// NODE ONLY
import {openSync,fstatSync,readSync,closeSync} from "node:fs"
import {webcrypto} from "node:crypto"
if(!globalThis.crypto)globalThis.crypto=webcrypto
function bounded(path,limit){
  const fd=openSync(path,"r")
  try{
    const s=fstatSync(fd)
    insist(s.isFile()&&s.size<=limit,"size")
    const b=Buffer.alloc(s.size)
    insist(readSync(fd,b)===s.size,"short read")
    return b
  }finally{closeSync(fd)}
}
try{
  const [file,pin,report,mode]=process.argv.slice(2)
  const result=await parseHistory(bounded(file,262144),pin,mode)
  insist(bounded(report,1048576).equals(Buffer.from(sorted(result))),"report mismatch")
  console.log("RN1 verified",result.rows.length,result.body_sha256)
}catch(err){console.error("RN1 refused",err.code||err.message);process.exitCode=1}
