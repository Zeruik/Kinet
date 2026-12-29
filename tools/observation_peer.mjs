import {recalculate,canonical} from "../kinet/web/observation-core.js"
import fs from "node:fs"
import path from "node:path"
import assert from "node:assert/strict"
const read=name=>fs.readFileSync(path.join(process.argv[2],name))
const raw=read("input/observations.csv")
const config=JSON.parse(read("input/mapping.json"))
for(const dir of ["review","expected"]){
  const map=dir==="review"?config:JSON.parse(read("expected/mapping.json"))
  const {rows,result}=await recalculate(raw,map)
  assert.equal(rows,read(dir+"/features.jsonl").toString())
  assert.equal(canonical(result),read(dir+"/quality.json").toString())
}
const project=async bytes=>(await recalculate(bytes,config)).rows
const base=await project(raw)
assert.equal(await project(read("unknown.csv")),base)
const early=rows=>rows.trim().split("\n").filter(line=>JSON.parse(line).decision_ms<2650)
const changed=await project(read("future.csv"))
assert.notEqual(changed,base)
assert.deepEqual(early(changed),early(base))
for(const [t,state] of [[2119,"not_ready"],[2649,"late_confirmation"],[2650,"ok"]]){
  const {result}=await recalculate(raw,{...config,decisions_ms:[t]})
  assert.equal(result.groups[0].decisions[0].sources.humidity.state,state)
}
console.log("Independent receiver matched both reports, boundary and future controls")
