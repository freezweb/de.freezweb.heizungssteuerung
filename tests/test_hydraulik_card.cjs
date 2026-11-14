const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
let Card;
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../homeassistant/www/heizung-hydraulik-card.js'),'utf8'), {
  HTMLElement:class {}, customElements:{get:()=>false,define:(_name,cls)=>{Card=cls;}}
});
const b={entity:'sensor.test',prefix:'VL ',unit:' C'};
assert.equal(Card.value(b,{'sensor.test':{state:'42.55'}}),'VL 42,5 C');
assert.equal(Card.value(b,{'sensor.test':{state:'0'}}),'VL 0,0 C');
for(const state of ['unavailable','unknown','','NaN','Infinity']) {
  assert.equal(Card.value(b,{'sensor.test':{state}}),'VL --');
}
assert.equal(Card.value(b,{}),'VL --');
assert.equal(Card.value(b,{'sensor.test':{state:'42'}},false),'VL --');
assert.equal(Card.value({...b,kind:'text'},{'sensor.test':{state:'Abtauung'}}),'VL Abtauung');
for(const state of ['on','off']) assert.equal(Card.value({...b,kind:'state'},{'sensor.test':{state}}),state);
assert.equal(Card.value({...b,kind:'state'},{'sensor.test':{state:'0'}}),'unknown');
assert.equal(Card.value({...b,kind:'state'},{'sensor.test':{state:'on'}},false),'unknown');
assert.equal(Card.value({...b,labels:{off:'OK'}},{'sensor.test':{state:'off'}}),'VL OK');
assert.equal(Card.value({...b,labels:{off:'OK'}},{'sensor.test':{state:'unavailable'}}),'VL --');
console.log('16 rendering assertions passed; unknown/disconnected never becomes zero or ON');
