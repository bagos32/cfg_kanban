const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const numbers=require('../public/js/number_input.js');
test('plain scans replace and +scans add, including a blank base',()=>{
 assert.equal(numbers.apply('77','100'),'100');assert.equal(numbers.apply('100','+5'),'105');assert.equal(numbers.apply('','+5'),'5');assert.equal(numbers.apply('105','0'),'0');assert.equal(numbers.apply('105','+0'),'105');
});
test('decimal arithmetic and long serial numbers retain exact digits',()=>{
 assert.equal(numbers.apply('0.1','+0.2'),'0.3');assert.equal(numbers.apply('999999999999999999999999','+1'),'1000000000000000000000000');
 assert.equal(numbers.apply('99.99','+.01'),'100');assert.equal(numbers.apply('00100','+5'),'00105');assert.equal(numbers.apply('00.9','+0.2'),'01.1');
});
test('numeric parser never evaluates expressions, scientific notation, negatives or identities',()=>{
 for(const text of ['NaN','Infinity','1e3','-1','+','++5','5+5','1,000','CFG:SELECT:1','STOCK-100','<script>','1.2.3'])assert.equal(numbers.parse(text),null,text);
 for(const base of ['LOT-100','Infinity','+5'])assert.throws(()=>numbers.apply(base,'+1'),/non-numeric/);
 assert.throws(()=>numbers.apply('1','++1'),/plain non-negative/);
});
test('blank/zero and precision limits preserve the boundary contract',()=>{
 assert.equal(numbers.parse(' 0 ').text,'0');assert.equal(numbers.apply('', '.25'),'0.25');
 assert.equal(numbers.apply('', '0'.repeat(139)+'1'),'0'.repeat(139)+'1');
 assert.throws(()=>numbers.apply('9'.repeat(140),'+1'),/too long/);assert.equal(numbers.parse('1'.repeat(141)),null);
});
test('shared helper installs no global scanner interception or network actions',()=>{
 const window={addEventListener(){throw Error('Unexpected listener');},fetch(){throw Error('Unexpected network');}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../public/js/number_input.js'),'utf8'),{window});
 assert.equal(window.CFGNumberInput.apply('100','+5'),'105');
});
