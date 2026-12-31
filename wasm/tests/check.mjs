import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const {instance: {exports: m}} = await WebAssembly.instantiate(readFileSync('spike/zine.wasm'))
for (const [w,h] of [[1,1],[16,16],[513,255]]) {
    const ptr=m.alloc(w*h*12)
    const read=name=>readFileSync('wasm/target/checks/'+w+'/'+name)
    const data=()=>new Uint8Array(m.memory.buffer,ptr,w*h*12)
    function check(name,tolerance) {
        const expected=read(name), actual=data()
        let n=0, sum=0, max=0
        expected.forEach((v,i)=>{
            const diff=Math.abs(actual[i]-v)
            n+=diff>0
            max=Math.max(diff,max)
            sum+=diff
        })
        const mae=sum/expected.length
        console.log({w,name,n,max,mae})
        assert(mae<=tolerance)
    }
    data().set(read('ycc'))
    m.reduce(ptr,w,h)
    check('reduced',0.001)
    data().set(read('rgb'))
    m.ycbcr(ptr,w*h)
    check('ycc',0.01)
    data().set(read('reduced'))
    const jpeg=()=>assert(m.jpeg(ptr,w,h,w,h,1)>0)
    jpeg()
    const result=data().slice(0,w*h*4).filter((_,i)=>i%4!==3)
    data().set(result)
    check('jpeg',0.25)
    const pairs=stage=>{
        data().set(read('rgba'))
        m.pairs(ptr,w,h,w,h,42n,5,0,1,stage)
    }
    for(const [stage,name] of [[1,'samples'],[2,'variation']]){
        pairs(stage)
        const actual=new Float32Array(m.memory.buffer.slice(ptr,ptr+read(name).length))
        const expected=new Float32Array(Uint8Array.from(read(name)).buffer)
        const max=actual.reduce((acc,v,i)=>Math.max(acc,Math.abs(v-expected[i])),0)
        console.log({w,name,max})
        assert(max<0.001)
    }
    pairs(0)
    check('pairs',0.1)
    m.ycbcr(ptr,w*h)
    m.reduce(ptr,w,h)
    jpeg()
    check('result',0.25)
    m.release(ptr,w*h*12)
}
