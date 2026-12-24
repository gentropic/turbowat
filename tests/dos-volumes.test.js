const test = require('node:test');
const assert = require('node:assert/strict');

// Synthetic cluster counts keep the planner tests independent of DOS and STAR93.
const {planVolumes} = require('../tools/dos-volumes.mjs');
function plan(front,back,link=2,separate=false) {
    const layout = (ids,index,last)=>({
        ids,index,last, size:1+ids.reduce((a,b)=>a+b,0)+(last ? link : 0)
    });
    const volumes = planVolumes(front,back,layout,disk=>disk.size<=10,separate);
    volumes.forEach(({index,last},i)=>{
        assert.equal(index,i);
        assert.equal(last,i===volumes.length-1);
    });
    return volumes.map(disk=>disk.ids);
}

test('exact fit stays on one volume, one more cluster splits at the frontend',()=>{
    assert.deepEqual(plan([4],[1,2]),[[4,1,2]]);
    assert.deepEqual(plan([5],[1,2]),[[5],[1,2]]);
});

test('both stages can span disks and leave a link-only final volume',()=>{
    assert.deepEqual(plan([6,3,4],[7,8]),[[6,3],[4],[7],[8],[]]);
});

test('the writable plan disk carries no sources even when the full kit fits',()=>{
    assert.deepEqual(plan([4],[1,2],2,true),[[4,1,2],[]]);
    assert.deepEqual(plan([6,3,4],[7,8],2,true),[[6,3],[4],[7],[8],[]]);
});

test('indivisible inputs identify the physical limit',()=>{
    assert.throws(()=>plan([10],[1]),/10\.TW exceeds/);
    assert.throws(()=>plan([1],[1],10),/Link tools exceed/);
});
