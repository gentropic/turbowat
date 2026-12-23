// Use the existing address bridge to exercise the proposed area32 layout.
// The two record descriptions stand in for compiler-generated tuples.
const {build,compile,read} = require('../../compiler');
const {link} = require('../../compiler/link');

const vector = {name:'geometry.Vector',fields:[['x','i32'],['y','i32']]};
const polygon = {name:'geometry.Polygon',fields:[
    ['vertices',{count:16,element:vector}],['count','i32']
]};
const args = {name:'geometry.ProbeArgs',fields:[
    ['scene',{count:100,element:polygon}],['delta','i32']
]};
const result = {name:'geometry.ProbeResult',fields:[['x','i32'],['y','i32']]};
const probe = {params:[args],result};

function units(modules=build()) {
    const unit = name=>compile(read('../examples/abi/'+name+'.tw'),modules);
    return {
        main:{wasm:unit('main'),imports:{geometry:{probe:structuredClone(probe)}}},
        geometry:{wasm:unit('probe'),scratch:[0,13212],exports:{probe:structuredClone(probe)}}
    };
}

if (require.main===module) {
    const {main} = link(units());
    const status = main.run(5);
    const data = new DataView(main.memory.buffer);
    console.log({status,x:data.getInt32(16,true),y:data.getInt32(20,true),
        originalX:data.getInt32(516,true)});
}
module.exports = {units};
